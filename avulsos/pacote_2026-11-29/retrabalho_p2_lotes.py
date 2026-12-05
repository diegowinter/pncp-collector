"""Lotes p2rw_NNN.txt: descricao enriquecida das unidades do retrabalho que entraram no pacote."""
import csv
import json
import random
from pathlib import Path

OUT = Path(__file__).parent
SIZE = 250
units = {u["id"]: u for u in json.loads((OUT / "rw_unidades.json").read_text(encoding="utf-8"))}
dec = {}
for path in sorted(OUT.glob("decisoes_rw_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        dec[r["id"]] = r
missing = set(units) - set(dec)
print("unidades sem decisao:", len(missing))
approved = sorted((u for i, u in units.items() if i in dec and dec[i]["decisao"] != "fora"), key=lambda u: u["id"])
random.Random(19).shuffle(approved)
manifest = {}
for n in range(-(-len(approved) // SIZE)):
    lines = []
    for u in approved[n * SIZE : (n + 1) * SIZE]:
        line = f"{u['id']} | tipo: {dec[u['id']]['tipo']} | PNCP: {u['pncp'][:600]}"
        if u["pdf"]:
            line += f" | PDF: {u['pdf'][:800]}"
        if u["obj"]:
            line += f" | OBJETO DO DOCUMENTO: {u['obj'][:300]}"
        lines.append(line)
    name = f"p2rw_{n + 1:03d}"
    (OUT / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest[name] = [u["id"] for u in approved[n * SIZE : (n + 1) * SIZE]]
(OUT / "p2rw_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
print(len(approved), "unidades aprovadas em", len(manifest), "lotes")
