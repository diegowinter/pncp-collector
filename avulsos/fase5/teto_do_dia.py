"""Muda o teto de gasto do dia (settings.budget_usd_day), a pedido do Diego.

    uv run python avulsos/fase5/teto_do_dia.py 6
"""
import sys

from sqlalchemy import text

from pncp_collector.config import Settings
from pncp_collector.db import build_engine

with build_engine(Settings()).begin() as conn:
    conn.execute(text("update settings set value = :v where key = 'budget_usd_day'"), {"v": sys.argv[1]})
    print(conn.execute(text("select key, value from settings where key like 'budget%'")).all())
