"""Fase 8: ligacoes com `price_check = virgula_deslocada` (PDF = PNCP / 100 ou / 1000) e
quantas deixam o preco de fora (sem outra ligacao que publique). So leitura.

    uv run python avulsos/fase8/virgula.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    with v as (
      select distinct compra_key, numero_item, sequencial_resultado, method
      from item_matches where price_check = 'virgula_deslocada'
    )
    select v.method, count(*) as ligacoes,
           count(*) filter (where s.status = 'retido') as retidos,
           count(*) filter (where s.status = 'publicado') as publicados,
           count(*) filter (where s.status is null) as fora_do_escopo
    from v
    left join price_status s using (compra_key, numero_item, sequencial_resultado)
    group by v.method order by 2 desc
    """
)

with build_engine(settings).connect() as conn:
    rows = conn.execute(SQL).all()
for r in rows:
    print(f"{r[0]:32} ligacoes {r[1]:5}  retidos {r[2]:5}  publicados {r[3]:5}  sem status {r[4]:5}")
print("total:", sum(r[1] for r in rows), "retidos:", sum(r[2] for r in rows))
