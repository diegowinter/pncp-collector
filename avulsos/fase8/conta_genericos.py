"""Fase 8: linhas publicadas por categoria, com codigo generico e com codigo trocado pelo
conferidor. So leitura.

    uv run python avulsos/fase8/conta_genericos.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    for row in conn.execute(text(
        """select category, count(*), sum(case when warnings ? 'codigo_generico' then 1 else 0 end),
                  sum(case when codigo_atribuido_por = 'conferidor' then 1 else 0 end)
             from export_rows group by 1 order by 1""")):
        print(row)
    print("total", conn.execute(text("select count(*) from export_rows")).scalar())
