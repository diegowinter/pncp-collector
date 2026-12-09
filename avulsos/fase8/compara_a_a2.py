"""Fase 8: os 48 PDFs curtos, auditoria A (05/12) contra A2 (agora, extracao refeita na
fase 4). So leitura.

    uv run python avulsos/fase8/compara_a_a2.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

KEYS = ("faltando", "inventados", "erros_valor", "erros_qtd")
SQL = text(
    """
    select a.row_id, a.details as a, b.details as b
    from audit_verdicts a
    join audit_verdicts b on b.audit = 'A2' and b.row_id = 'A2C-' || a.row_id
    where a.audit = 'A'
    order by a.row_id
    """
)


def counts(details):
    return {k: int(details.get(k) or 0) for k in KEYS}


with build_engine(settings).connect() as conn:
    rows = conn.execute(SQL).all()
before = after = 0
for row_id, a, b in rows:
    ca, cb = counts(a), counts(b)
    bad_a, bad_b = any(ca.values()), any(cb.values())
    before += bad_a
    after += bad_b
    if bad_a or bad_b:
        print(f"{row_id:6} antes {ca} depois {cb}")
print(f"{len(rows)} documentos: com erro de item antes {before}, depois {after}")
