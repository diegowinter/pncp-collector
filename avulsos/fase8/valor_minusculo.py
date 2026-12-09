"""Fase 8: itens extraidos com valor unitario positivo e minusculo (ex.: 1.498e-15 no lugar
de 149.800), defeito achado na amostra dos precos de fora (F017). So leitura.

    uv run python avulsos/fase8/valor_minusculo.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    select e.documento_tipo, e.documento_id, e.sequencial_documento, i.ord - 1 as idx,
           i.item->>'vu' as vu, i.item->>'vt' as vt, left(i.item->>'desc', 80) as descr
    from file_extractions e
    cross join lateral jsonb_array_elements(e.items) with ordinality as i(item, ord)
    where e.status = 'ok' and jsonb_typeof(i.item->'vu') = 'number'
      and (i.item->>'vu')::numeric > 0 and (i.item->>'vu')::numeric < 0.01
    """
)

with build_engine(settings).connect() as conn:
    rows = conn.execute(SQL).all()
print(len(rows), "itens com vu entre 0 e 0,01 em", len({r[:3] for r in rows}), "documentos")
for r in rows[:15]:
    print(" ", r[0], r[1], r[2], f"[{r[3]}]", "vu", r[4], "vt", r[5], "|", r[6])
