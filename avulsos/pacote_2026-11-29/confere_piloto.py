import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

random.seed(5)
OUT = Path(__file__).parent
rows = {r["id"]: r for r in json.loads((OUT / "descricoes.json").read_text(encoding="utf-8"))}
with build_engine(settings).connect() as c:
    items = {r[0]: (r[1], r[2]) for r in c.execute(text("""select i.codigo, c.name, i.descricao from catalog_items i
        join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code where i.tipo='material'"""))}
flat = lambda s, n: " ".join((s or "").split())[:n]
for name in ("viatura_001", "nao_letal_001"):
    dec = list(csv.DictReader((OUT / f"decisoes_{name}.csv").open(encoding="utf-8-sig", newline=""), delimiter=";"))
    print(f"\n===== {name}: {len(dec)} linhas; ids conhecidos: {sum(1 for d in dec if d['id'] in rows)}")
    print("decisao:", Counter(d["decisao"] for d in dec), "| confianca:", Counter(d["confianca"] for d in dec))
    inside = [d for d in dec if d["decisao"] != "fora"]
    bad = [d for d in inside if d["codigo"] and int(d["codigo"]) not in items]
    print("codigos que nao existem no catalogo:", len(bad), [d["codigo"] for d in bad][:8])
    print("classes escolhidas:", Counter(items[int(d["codigo"])][0] for d in inside if d["codigo"] and int(d["codigo"]) in items).most_common(12))
    same = diff = none = 0
    for d in inside:
        old = rows[d["id"]]["item"]
        if not old:
            none += 1
        elif d["codigo"] and int(d["codigo"]) == old:
            same += 1
        else:
            diff += 1
    print(f"comparado com o item que o modelo anterior tinha escolhido: igual {same}, diferente {diff}, modelo anterior sem item {none}")
    print("tipos fora:", Counter(d["tipo"] for d in dec if d["decisao"] == "fora").most_common(14))
    if name.startswith("viatura"):
        suv = [d for d in inside if re.search("suv", d["tipo"], re.I)]
        four = [d for d in suv if d["codigo"] and re.search(r"4 ?X ?4", items[int(d["codigo"])][1])]
        print(f"SUVs: {len(suv)}; com codigo de item 4x4: {len(four)}")
        for d in random.sample(suv, min(7, len(suv))):
            r = rows[d["id"]]
            print(f"\n  [{d['tipo']} | {d['confianca']}] R$ {r['price']} | {flat(r['pdf'] or r['pncp'], 150)}\n     -> {d['codigo']} [{items[int(d['codigo'])][0]}] {flat(items[int(d['codigo'])][1], 190)}")
        for d in four[:4]:
            r = rows[d["id"]]
            print(f"\n  4x4? {flat(r['pdf'] or r['pncp'], 170)}\n     -> {flat(items[int(d['codigo'])][1], 170)}")
    print("\n  amostra de FORA:")
    for d in random.sample([d for d in dec if d["decisao"] == "fora"], 10):
        r = rows[d["id"]]
        print(f"   [{d['tipo']}] {r['unit']} R$ {r['price']} | {flat(r['pncp'], 100)} | {d['motivo']}")
    print("\n  amostra de DENTRO com confianca baixa:")
    for d in [d for d in inside if d["confianca"] == "baixa"][:6]:
        r = rows[d["id"]]
        print(f"   [{d['tipo']}] {r['unit']} R$ {r['price']} | {flat(r['pdf'] or r['pncp'], 100)} | {d['motivo']}")
