"""Fase 3: despeja `scope_labels` com os campos do item em data/export/fase3/rotulos.jsonl,
para explorar regras sem ir ao banco a cada tentativa. So leitura do banco.

    uv run python avulsos/fase3/despeja_rotulos.py
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

OUT = Path("data/export/fase3/rotulos.jsonl")

QUERY = """
select l.compra_key, l.numero_item, l.category, l.label, l.split, l.source, l.note,
       i.descricao, i.unidade_medida, i.valor_unitario_estimado, i.material_ou_servico,
       i.quantidade, i.predicted_category, i.predicted_interest, c.objeto
  from scope_labels l
  join itens i on i.compra_key = l.compra_key and i.numero_item = l.numero_item
  join compras c on c.compra_key = l.compra_key
 order by 1, 2
"""
FIELDS = (
    "compra_key numero_item category label split source note descricao unidade estimado "
    "material_ou_servico quantidade predicted_category predicted_interest objeto"
).split()


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    engine = build_engine(settings)
    n = 0
    with engine.connect() as conn, OUT.open("w", encoding="utf-8") as out:
        for row in conn.execute(text(QUERY)):
            record = dict(zip(FIELDS, row))
            for key in ("estimado", "quantidade", "predicted_interest"):
                record[key] = float(record[key]) if record[key] is not None else None
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            n += 1
    print(f"{n} linhas em {OUT}")


if __name__ == "__main__":
    main()
