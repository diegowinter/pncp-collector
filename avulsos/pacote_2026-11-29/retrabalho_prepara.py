"""Retrabalho (2026-11-29): volta aos subagentes o preco que
  a) perdeu a linha do PDF pela checagem de palavra em comum (bug do export: a linha
     confirmada pelo casamento foi descartada e o subagente so viu o texto do PNCP), ou
  b) ficou sem codigo ou com o codigo generico da classe (item "so NOME").
Cada unidade leva PNCP, linha do PDF e o objeto do documento. Preco sem arquivo para
linkar fica de fora (sai do pacote). Grava rw_unidades.json e os lotes rw_<grupo>_NNN.txt."""
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import descriptions, load  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.item_rules import normalize_descricao
from pncp_collector.plaseg_export import _best, clean_text, specific_description

OUT = Path(__file__).parent
SIZE = {"viatura": 250, "nao_letal": 150}
dec, desc = load(), descriptions()
offer_id = {tuple(o): i for i, r in desc.items() for o in r["offers"]}

factory = build_session_factory(build_engine(settings))
with factory() as session:
    inputs = DetailRepository(session).plaseg_export_inputs()
    q = lambda sql, **p: session.execute(text(sql), p).all()  # noqa: E731
    cover_link = {}
    for doc_id, url in q("select documento_id, url from arquivos where url is not null order by documento_id, is_target_type desc, sequencial_documento"):
        cover_link.setdefault(doc_id, url)
    objects = dict(q("select numero_controle_pncp, objeto_contrato from contratos where objeto_contrato is not null"))
    objects.update(q("select numero_controle_pncp_ata, objeto_contratacao from atas where objeto_contratacao is not null"))
    generic_codes = {r[0] for r in q("select codigo from catalog_items where tipo='material' and descricao like '%NOME:%' and length(descricao) - length(replace(descricao, ':', '')) = 1")}

documents = {(d[0], d[1]): d for d in inputs["documents"]}
matches: dict = {}
for m in inputs["matches"]:
    matches.setdefault(tuple(m[:3]), []).append(m)

units: dict[str, dict] = {}
why = Counter()
for offer in inputs["offers"]:
    old = offer_id.get(tuple(offer[:3]))
    if old is None or dec[old]["source"] == "regra":
        continue
    best = _best(matches.get(tuple(offer[:3]), []), documents)
    if best is None or not (best[7] or cover_link.get(best[4])):
        continue  # sem arquivo: sai do pacote
    d = dec[old]
    pdf = clean_text(best[6]) if best[6] else ""
    refused = bool(pdf) and specific_description(offer[3], best[6])[1]
    generic = d["decisao"] != "fora" and (not d["codigo"] or int(d["codigo"]) in generic_codes)
    if not (refused or generic):
        continue
    why["linha do PDF recusada" if refused else "codigo generico ou vazio"] += 1
    pncp = clean_text(offer[3])
    obj = clean_text(objects.get(best[4]))
    group = desc[old]["group"]
    key = "r" + hashlib.md5(f"{group}|{normalize_descricao(pncp)}|{normalize_descricao(pdf)}|{normalize_descricao(obj)}".encode()).hexdigest()[:11]
    unit = units.setdefault(key, {"id": key, "group": group, "pncp": pncp, "pdf": pdf if normalize_descricao(pdf) != normalize_descricao(pncp) else "",
                                  "obj": obj, "units": Counter(), "prices": [], "offers": [], "old": old, "refused": refused})
    unit["units"][(offer[4] or "-")[:20]] += 1
    unit["prices"].append(float(offer[7] or 0))
    unit["offers"].append(list(offer[:3]))

out = []
for u in units.values():
    u["unit"] = u.pop("units").most_common(1)[0][0]
    prices = sorted(u.pop("prices"))
    u["price"] = round(prices[len(prices) // 2], 2)
    out.append(u)
(OUT / "rw_unidades.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
print("precos por motivo:", dict(why))
print("unidades:", Counter(u["group"] for u in out), "| precos:", sum(len(u["offers"]) for u in out))
print("com linha do PDF:", sum(1 for u in out if u["pdf"]), "| com objeto:", sum(1 for u in out if u["obj"]))

for group, size in SIZE.items():
    items = sorted((u for u in out if u["group"] == group), key=lambda u: u["id"])
    random.Random(17).shuffle(items)
    for n in range(-(-len(items) // size)):
        lines = []
        for u in items[n * size : (n + 1) * size]:
            line = f"{u['id']} | un: {u['unit']} | R$ {u['price']:.2f} | PNCP: {u['pncp'][:300]}"
            if u["pdf"]:
                line += f" | PDF: {u['pdf'][:450]}"
            if u["obj"]:
                line += f" | OBJETO DO DOCUMENTO: {u['obj'][:260]}"
            lines.append(line)
        name = f"rw_{group}_{n + 1:03d}.txt"
        (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(name, len(lines), "linhas,", sum(map(len, lines)), "caracteres")
