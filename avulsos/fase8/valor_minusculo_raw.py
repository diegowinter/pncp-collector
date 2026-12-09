"""Fase 8: o texto cru que o modelo devolveu para um item com vu minusculo. So leitura.

    uv run python avulsos/fase8/valor_minusculo_raw.py
"""
import json
import re

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    select e.documento_id, e.raw
    from file_extractions e
    where e.status = 'ok' and exists (
      select 1 from jsonb_array_elements(e.items) i
      where jsonb_typeof(i->'vu') = 'number' and (i->>'vu')::numeric > 0 and (i->>'vu')::numeric < 0.01)
    limit 4
    """
)

with build_engine(settings).connect() as conn:
    for doc, raw in conn.execute(SQL):
        blob = json.dumps(raw, ensure_ascii=False)
        found = re.findall(r'.{0,60}\\?"vu\\?"\s*:\s*[^,}]{0,40}', blob)
        print(doc, found[:3])
