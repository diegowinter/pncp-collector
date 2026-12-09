"""Fase 8: linhas do PDF antes (foto da releitura) e agora, de documentos dados. So leitura.

    uv run python avulsos/fase8/compara_linhas.py <documento_id> ...
"""
import json
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

snap = {d["key"][1]: d for d in json.loads(open("data/export/fase8/releitura/antes.json", encoding="utf-8").read())["docs"]}
with build_engine(settings).connect() as conn:
    for doc in sys.argv[1:]:
        now = conn.execute(text("select items, supplier_ni, checks->>'real_type' from file_extractions where documento_id = :d"), {"d": doc}).one()
        print(f"\n== {doc} (agora: tipo {now[2]}, fornecedor {now[1]})")
        for label, items in (("antes", snap[doc]["items"]), ("agora", now[0])):
            for it in (items or [])[:4]:
                print(f"  {label}: n={it.get('n')} vu={it.get('vu')} qtd={it.get('qtd')} | {str(it.get('desc'))[:160]}")
