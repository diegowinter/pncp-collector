"""Corta descricoes.json em lotes para os subagentes (ordem embaralhada fixa).
uso: lotes.py <grupo> <tamanho> [primeiro_lote ultimo_lote]   -> lote_<grupo>_NNN.txt"""
import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).parent
group, size = sys.argv[1], int(sys.argv[2])
rows = [r for r in json.loads((OUT / "descricoes.json").read_text(encoding="utf-8")) if r["group"] == group]
random.Random(7).shuffle(rows)
total = -(-len(rows) // size)
first, last = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 3 else (1, total)
for n in range(first, last + 1):
    chunk = rows[(n - 1) * size : n * size]
    lines = []
    for r in chunk:
        line = f"{r['id']} | un: {r['unit'] or '-'} | R$ {r['price']:.2f} | PNCP: {r['pncp'][:300]}"
        if r["pdf"]:
            line += f" | PDF: {r['pdf'][:350]}"
        lines.append(line)
    path = OUT / f"lote_{group}_{n:03d}.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path.name, len(chunk), "descricoes,", sum(map(len, lines)), "caracteres")
print("lotes no total:", total)
