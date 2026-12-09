"""Fase 8, vestuario: quantas decisoes automaticas `fora` por "outra familia" estao em
classe que agora e da categoria. So leitura.

    uv run python avulsos/fase8/vestuario_conta.py
"""
from sqlalchemy import text

from pncp_collector import categories
from pncp_collector.config import settings
from pncp_collector.db import build_engine

listed = [r["class_code"] for r in categories.catalog_class_rows() if r["category"] == "vestuario_operacional"]
with build_engine(settings).connect() as conn:
    print(conn.execute(text(
        """select decided_by, count(*) from description_decisions
            where category = 'vestuario_operacional' and scope_final = 'fora'
              and note like 'classe do catalogo de outra familia%' and class_code = any(:c)
            group by 1"""), {"c": listed}).all())
