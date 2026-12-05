"""Compara, por preco, a decisao antiga com a do retrabalho; valida ids e codigos."""
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import load  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import build_engine

random.seed(8)
OUT = Path(__file__).parent
units = {u["id"]: u for u in json.loads((OUT / "rw_unidades.json").read_text(encoding="utf-8"))}
lots = {}
for path in sorted(OUT.glob("rw_*_0*.txt")):
    lots[path.stem] = [line.split(" | ")[0] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
new = {}
for path in sorted(OUT.glob("decisoes_rw_*.csv")):
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    lot = path.stem.replace("decisoes_", "")
    got = [r["id"] for r in rows]
    print(lot, "ok" if got == lots[lot] else f"PROBLEMA: {len(set(lots[lot]) - set(got))} faltando, {len(set(got) - set(lots[lot]))} estranhos")
    for r in rows:
        new[r["id"]] = r
with build_engine(settings).connect() as c:
    items = {r[0]: r[1] for r in c.execute(text("select codigo, descricao from catalog_items where tipo='material'"))}
generic = lambda code: bool(code) and "NOME:" in items[int(code)] and items[int(code)].count(":") == 1
bad = [i for i, d in new.items() if d["decisao"] != "fora" and (not d["codigo"] or int(d["codigo"]) not in items)]
print("codigo vazio ou inexistente entre os que entram:", len(bad))
old = load()
change = Counter()
for uid, u in units.items():
    o, n = old[u["old"]], new.get(uid)
    if n is None:
        change["sem decisao nova"] += len(u["offers"])
        continue
    before = "fora" if o["decisao"] == "fora" else ("generico" if (not o["codigo"] or generic(o["codigo"])) else "especifico")
    after = "fora" if n["decisao"] == "fora" else ("generico" if generic(n["codigo"]) else "especifico")
    change[(before, after)] += len(u["offers"])
print("\nprecos, antes -> depois:")
for k, v in sorted(change.items(), key=lambda p: -p[1]):
    print(f"  {v:>5} {k}")
print("\nexemplos de generico -> especifico:")
sample = [(uid, u) for uid, u in units.items() if uid in new and new[uid]["decisao"] != "fora" and not generic(new[uid]["codigo"])
          and (not old[u["old"]]["codigo"] or generic(old[u["old"]]["codigo"]))]
for uid, u in random.sample(sample, 8):
    print(f"  PNCP {u['pncp'][:50]!r} | PDF {u['pdf'][:90]!r}\n     -> {new[uid]['codigo']} {items[int(new[uid]['codigo'])][:120]} [{new[uid]['confianca']}]")
print("\nexemplos de dentro -> fora:")
sample = [(uid, u) for uid, u in units.items() if uid in new and new[uid]["decisao"] == "fora" and old[u["old"]]["decisao"] != "fora"]
for uid, u in random.sample(sample, min(8, len(sample))):
    print(f"  [{new[uid]['tipo']}|{new[uid]['motivo']}] PNCP {u['pncp'][:50]!r} | PDF {u['pdf'][:100]!r}")
