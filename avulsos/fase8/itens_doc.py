"""Fase 8: itens lidos de documentos (file_extractions) de uma compra. So leitura.

    uv run python avulsos/fase8/itens_doc.py <compra_key> [<documento_id> ...]
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

key, docs = sys.argv[1], sys.argv[2:]
with build_engine(settings).connect() as conn:
    rows = conn.execute(text(
        "select documento_tipo, documento_id, status, supplier_ni, items from file_extractions "
        "where documento_id like :ata or documento_id in (select numero_controle_pncp from contratos where compra_key = :c)"),
        {"ata": key + "-%", "c": key}).all()
    print(f"{len(rows)} documentos")
    for tipo, doc, status, ni, items in rows:
        if docs and doc not in docs:
            continue
        print(f"-- {tipo} {doc} {status} forn={ni} itens={len(items or [])}")
        for i, it in enumerate((items or [])[:15]):
            print(f"   {i}: n={it.get('n')} q={it.get('q')} vu={it.get('vu')} vt={it.get('vt')} forn={it.get('forn')} | {str(it.get('d'))[:70]}")
