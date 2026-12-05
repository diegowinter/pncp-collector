"""Quantas descricoes perderam a linha do PDF pela checagem de palavra em comum, e como
ficaram no pacote. Tambem: quantas linhas sem arquivo, e o que os contratos/atas dizem no objeto."""
import json
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, "scripts")
from decisoes import descriptions, load  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.plaseg_export import _best, clean_text, specific_description

dec, desc = load(), descriptions()
offer_id = {tuple(o): i for i, r in desc.items() for o in r["offers"]}
factory = build_session_factory(build_engine(settings))
with factory() as session:
    inputs = DetailRepository(session).plaseg_export_inputs()
documents = {(d[0], d[1]): d for d in inputs["documents"]}
matches: dict = {}
for m in inputs["matches"]:
    matches.setdefault(tuple(m[:3]), []).append(m)

refused: dict[str, str] = {}
no_line = set()
for offer in inputs["offers"]:
    key = offer_id.get(tuple(offer[:3]))
    if key is None:
        continue
    best = _best(matches.get(tuple(offer[:3]), []), documents)
    if best is None:
        continue
    if not best[6]:
        no_line.add(key)
        continue
    _, was_refused = specific_description(offer[3], best[6])
    if was_refused:
        refused[key] = clean_text(best[6])
print("descricoes com linha do PDF recusada:", len(refused))
c = Counter((desc[i]["group"], dec[i]["decisao"], dec[i]["tipo"] if dec[i]["decisao"] == "fora" else dec[i]["confianca"]) for i in refused)
for k, v in c.most_common(20):
    print(f"  {v:>5} {k}")
print("  precos afetados:", sum(desc[i]["n"] for i in refused))
print("  dentro do pacote:", sum(1 for i in refused if dec[i]["decisao"] != "fora"),
      "| fora pelo subagente:", sum(1 for i in refused if dec[i]["decisao"] == "fora" and dec[i]["source"] != "regra"),
      "| fora pela regra (preco/unidade):", sum(1 for i in refused if dec[i]["source"] == "regra"))
json.dump(refused, open(Path(__file__).with_name("pdf_recusado.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("\nexemplos:")
for i in list(refused)[:6]:
    print(f"  [{dec[i]['decisao']}|{dec[i]['tipo']}] PNCP: {desc[i]['pncp'][:60]!r}\n      PDF: {refused[i][:150]!r}")
