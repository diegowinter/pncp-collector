"""Fase 8: precos retidos porque a linha do PDF cai na exclusao da categoria
(`publish_rules._pdf_line_excluded`). So leitura.

    uv run python avulsos/fase8/retidos_linha_excluida.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    rows = conn.execute(text(
        """select category, left(detail, 170) from price_status
            where detail like 'linha do PDF na exclus%' order by 1""")).all()
for cat, detail in rows:
    print(cat, "|", detail)
print(len(rows))
