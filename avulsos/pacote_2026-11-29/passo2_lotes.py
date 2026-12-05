"""Passo 2: lotes p2_NNN.txt com as descricoes aprovadas no passo 1."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import descriptions, load  # noqa: E402

OUT = Path(__file__).parent
SIZE = 250
dec, desc = load(), descriptions()
rows = [(desc[i], d) for i, d in dec.items() if i in desc and d["decisao"] != "fora"]
rows.sort(key=lambda p: p[0]["id"])
random.Random(13).shuffle(rows)
manifest = {}
for n in range(-(-len(rows) // SIZE)):
    chunk = rows[n * SIZE : (n + 1) * SIZE]
    lines = []
    for r, d in chunk:
        line = f"{r['id']} | tipo: {d['tipo']} | PNCP: {r['pncp'][:600]}"
        if r["pdf"]:
            line += f" | PDF: {r['pdf'][:800]}"
        lines.append(line)
    name = f"p2_{n + 1:03d}"
    (OUT / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest[name] = [r["id"] for r, _ in chunk]
(OUT / "p2_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
print(len(rows), "descricoes aprovadas em", len(manifest), "lotes;", sum(len((OUT / f"{n}.txt").read_text(encoding="utf-8")) for n in manifest), "caracteres")
