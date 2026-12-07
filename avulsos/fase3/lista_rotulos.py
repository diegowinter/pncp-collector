"""Fase 3: lista itens de TREINO de uma categoria por rotulo, para ler as descricoes.

    uv run python avulsos/fase3/lista_rotulos.py arma_nao_letal peca,outro_bem [regex na descricao]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from explora_regras import plain

ROWS = Path("data/export/fase3/rotulos.jsonl")


def main() -> None:
    category, labels = sys.argv[1], set(sys.argv[2].split(","))
    pattern = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 400
    seen: Counter = Counter()
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != "treino" or r["category"] != category or r["label"] not in labels:
            continue
        d = plain(r["descricao"])
        if pattern and not pattern.search(d):
            continue
        seen[(r["label"], d[:110], plain(r["unidade"])[:10], r["predicted_category"], (r["note"] or "")[:50])] += 1
    for (label, d, unit, predicted, note), n in sorted(seen.items())[:limit]:
        print(f"{label:10} x{n:<3} [{unit}] ({predicted}) {d} || {note}")
    print(f"{sum(seen.values())} itens, {len(seen)} descricoes distintas")


if __name__ == "__main__":
    main()
