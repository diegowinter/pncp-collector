import csv
import json
import re
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

OUT = Path(__file__).parent
rows = {r["id"]: r for r in json.loads((OUT / "descricoes.json").read_text(encoding="utf-8"))}
with build_engine(settings).connect() as c:
    items = {r[0]: (r[1], r[2]) for r in c.execute(text("""select i.codigo, c.name, i.descricao from catalog_items i
        join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code where i.tipo='material'"""))}
flat = lambda s, n: " ".join((s or "").split())[:n]
dec = [d for d in csv.DictReader((OUT / "decisoes_viatura_001.csv").open(encoding="utf-8-sig", newline=""), delimiter=";") if d["decisao"] == "viatura"]
CHECK = {
    "hatch": (r"hatch", r"HATCH"),
    "sedan": (r"sedan|sedã", r"SEDAN|SEDÃ"),
    "suv": (r"suv", r"SUV|UTILIT.RIO ESPORTIVO"),
    "picape": (r"picape|pick", r"PICK"),
    "moto": (r"moto", r"MOTOCICLETA"),
}
for kind, (want, must) in CHECK.items():
    sel = [d for d in dec if re.search(want, d["tipo"], re.I)]
    ok = [d for d in sel if re.search(must, " ".join(items[int(d["codigo"])]))]
    four = [d for d in sel if re.search(r"4 ?X ?4", items[int(d["codigo"])][1])]
    said = [d for d in four if re.search(r"4 ?x ?4", rows[d["id"]]["pncp"] + rows[d["id"]]["pdf"], re.I)]
    print(f"{kind}: {len(sel)} | item do catalogo cita o tipo: {len(ok)} | item 4x4: {len(four)} (descricao tambem pede 4x4: {len(said)})")
    for d in [d for d in sel if d not in ok][:4]:
        r = rows[d["id"]]
        print(f"     ? [{d['tipo']}|{d['confianca']}] {flat(r['pdf'] or r['pncp'], 110)}\n       -> [{items[int(d['codigo'])][0]}] {flat(items[int(d['codigo'])][1], 150)}")
print(Counter(d["tipo"] for d in dec).most_common(25))
