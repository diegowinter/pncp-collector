"""Fase 8: situacao de precos dados (price_status e a decisao da descricao). So leitura.

    uv run python avulsos/fase8/olha_saidas.py "<compra_key>|<item>|<seq>" ...
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    for arg in sys.argv[1:]:
        ck, n, seq = arg.split("|")
        row = conn.execute(text(
            """select p.status, p.reason, p.detail, d.descricao_especifica, d.descricao, d.decided_by, d.item_code,
                      d.class_code, d.catalog_tipo, d.note, i.descricao
                 from price_status p left join description_decisions d on d.description_key = p.description_key
                 left join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
                where p.compra_key = :c and p.numero_item = :n and p.sequencial_resultado = :s"""),
            {"c": ck, "n": int(n), "s": int(seq)}).one()
        print(f"\n{arg}: {row[0]} {row[1]} | {str(row[2])[:200]}")
        print(f"  decisao: {row[5]} codigo {row[6]} classe {row[7]} {row[8]} nota {str(row[9])[:120]}")
        print(f"  especifica: {str(row[3])[:250]}")
        print(f"  PNCP: {str(row[10])[:250]}")
