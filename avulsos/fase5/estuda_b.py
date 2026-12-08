"""Fase 5: aplica a conferencia de preco as linhas da auditoria B (despejadas por
`despeja_b.py`) e cruza com o veredito. So leitura, sem banco.

    uv run python avulsos/fase5/estuda_b.py            # tabelas
    uv run python avulsos/fase5/estuda_b.py --lista X  # as linhas com price_check = X
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from pncp_collector.match_rules import item_number, similarity
from pncp_collector.price_rules import check_price

ROWS = [json.loads(line) for line in Path("data/export/fase5/b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]


def num(value):
    return None if value is None else float(value)


def checked(row):
    line = row["line"]
    return check_price(
        num(row["valor_unitario_homologado"]),
        num(row["quantidade_homologada"]),
        num(row["valor_total_homologado"]),
        line,
        row["flags"] or (),
        row["unidade_medida"],
        num(row["valor_unitario_estimado"]),
    )


def main() -> None:
    wanted = sys.argv[sys.argv.index("--lista") + 1] if "--lista" in sys.argv else None
    table: Counter = Counter()
    by_method: Counter = Counter()
    for row in ROWS:
        result = checked(row)
        table[(result.check, row["preco"])] += 1
        by_method[(row["stratum"], result.check, row["casamento"], row["preco"])] += 1
        if wanted and result.check == wanted:
            line = row["line"] or {}
            print(
                f"{row['row_id']} {row['stratum']} cas={row['casamento']} preco={row['preco']} q={result.quantity} "
                f"razao={result.ratio} | PNCP vu={row['valor_unitario_homologado']} qtd={row['quantidade_homologada']} "
                f"un={row['unidade_medida']} | PDF vu={line.get('vu')} qtd={line.get('qtd')} vt={line.get('vt')} un={line.get('un')} "
                f"n={line.get('n')}/{row['numero_item']} sim={similarity(line.get('desc'), row['descricao']):.2f} | {row['obs']}"
            )
            print(f"    PNCP: {(row['descricao'] or '')[:110]}\n    PDF:  {(line.get('desc') or '')[:110]}")
    if wanted:
        return
    print("price_check x veredito de preco")
    for (check, verdict), count in sorted(table.items()):
        print(f"  {check:22} {verdict:10} {count}")
    print("\nestrato, price_check, casamento, preco")
    for key, count in sorted(by_method.items()):
        print("  " + " | ".join(str(k) for k in key), count)
    _ = item_number


if __name__ == "__main__":
    main()
