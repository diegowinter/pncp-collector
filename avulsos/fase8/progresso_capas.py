"""Fase 8, entrega 3: o que a coleta de capas gravou por dia e pagina (para conferir a
retomada depois da interrupcao). So leitura.

    uv run python avulsos/fase8/progresso_capas.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    cols = [r[0] for r in conn.execute(text(
        "select column_name from information_schema.columns where table_name = 'collection_day_progress' order by ordinal_position"))]
    print("collection_day_progress:", cols)
    order = "updated_at" if "updated_at" in cols else cols[0]
    for row in conn.execute(text(f"select * from collection_day_progress order by {order} desc limit 8")):
        print(" ", dict(zip(cols, row)))
    cols = [r[0] for r in conn.execute(text(
        "select column_name from information_schema.columns where table_name = 'collection_days' order by ordinal_position"))]
    print("collection_days:", cols)
    order = "completed_at" if "completed_at" in cols else cols[0]
    for row in conn.execute(text(f"select * from collection_days order by {order} desc nulls last limit 8")):
        print(" ", dict(zip(cols, row)))
