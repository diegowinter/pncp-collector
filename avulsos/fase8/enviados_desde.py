"""Fase 8, entrega 3: arquivos enviados ao Gemini (com lote) desde um horario, e os lotes
distintos. So leitura.

    uv run python avulsos/fase8/enviados_desde.py "2026-12-08 22:16"
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    select count(*), count(distinct batch_name)
    from file_extractions where batch_name is not null and status = 'enviado'
      and updated_at >= cast(:since as timestamptz)
    """
)
with build_engine(settings).connect() as conn:
    files, batches = conn.execute(SQL, {"since": sys.argv[1]}).one()
print(files, batches)
