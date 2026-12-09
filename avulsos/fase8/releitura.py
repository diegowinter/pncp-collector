"""Fase 8, entrega 9: as linhas do piloto que o Diego rele (em branco), para medir quanto o
subagente erra. Sorteio estavel (md5 do id), sempre as mesmas. So arquivos.

    uv run python avulsos/fase8/releitura.py drone_rpas 20
"""
import hashlib
import sys
from pathlib import Path

from pncp_collector.category_rules import PILOT_COLUMNS, read_csv, write_csv


def main():
    name, count = sys.argv[1], int(sys.argv[2])
    base = Path(f"data/export/categorias/{name}")
    lines = read_csv((base / "linhas_conferencia.csv").read_text(encoding="utf-8"))
    chosen = sorted(lines, key=lambda line: hashlib.md5(line["id"].encode()).hexdigest())[:count]
    chosen.sort(key=lambda line: line["id"])
    target = base / "releitura_diego.csv"
    target.write_text("﻿" + write_csv(chosen, PILOT_COLUMNS), encoding="utf-8")
    print(f"{len(chosen)} linhas -> {target}: {', '.join(line['id'] for line in chosen)}")


if __name__ == "__main__":
    main()
