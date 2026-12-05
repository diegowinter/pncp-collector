"""Passo 1: aplica o filtro por regra e corta o que sobra em lotes p1_<grupo>_NNN.txt.
O que o piloto ja decidiu (lote_*_001) nao volta para os lotes."""
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

OUT = Path(__file__).parent
SIZE = {"viatura": 300, "nao_letal": 150}
RENTAL = re.compile(r"\b(m[eê]s(es)?|mensal|mensalidade|km|quil[oô]metros?|di[aá]rias?|dias?|horas?|hr?s?)\b", re.I)
MIN_VEHICLE_PRICE = 5000.0

rows = json.loads((OUT / "descricoes.json").read_text(encoding="utf-8"))
pilot = set()
for path in OUT.glob("decisoes_*_001.csv"):
    pilot |= {r["id"] for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";")}

rule_out, left = [], {"viatura": [], "nao_letal": []}
why = Counter()
for r in rows:
    if r["id"] in pilot:
        continue
    reason = None
    if r["group"] == "viatura":
        if RENTAL.search(r["unit"] or ""):
            reason = ("locação ou serviço", f"unidade {r['unit']}")
        elif r["price"] < MIN_VEHICLE_PRICE:
            reason = ("não é compra de veículo", "preço abaixo de 5 mil")
    if reason:
        rule_out.append({"id": r["id"], "decisao": "fora", "codigo": "", "confianca": "", "tipo": reason[0], "motivo": reason[1]})
        why[reason[1] if "preço" in reason[1] else "unidade de locação"] += 1
    else:
        left[r["group"]].append(r)
with (OUT / "decisoes_regra.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=["id", "decisao", "codigo", "confianca", "tipo", "motivo"], delimiter=";")
    writer.writeheader()
    writer.writerows(rule_out)
print("piloto:", len(pilot), "| fora por regra:", len(rule_out), dict(why))

manifest = {}
for group, items in left.items():
    random.Random(11).shuffle(items)
    size = SIZE[group]
    for n in range(-(-len(items) // size)):
        chunk = items[n * size : (n + 1) * size]
        lines = []
        for r in chunk:
            pncp, pdf = r["pncp"], r["pdf"]
            head = f"{r['id']} | un: {r['unit'] or '-'} | R$ {r['price']:.2f}"
            if pdf and pdf.lower()[:60] == pncp.lower()[:60]:
                lines.append(f"{head} | PDF: {pdf[:450]}")
            elif pdf:
                lines.append(f"{head} | PNCP: {pncp[:250]} | PDF: {pdf[:350]}")
            else:
                lines.append(f"{head} | PNCP: {pncp[:450]}")
        name = f"p1_{group}_{n + 1:03d}"
        (OUT / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        manifest[name] = [r["id"] for r in chunk]
    print(group, len(items), "descricoes em", -(-len(items) // size), "lotes")
(OUT / "p1_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
