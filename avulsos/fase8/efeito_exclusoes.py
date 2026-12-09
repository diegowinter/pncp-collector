"""Fase 8, depois da rodada 8 (exclusoes novas): linhas publicadas por categoria e
quantas delas tem item cuja previsao atual ja nao e a categoria publicada (deveriam sair).
Tambem lista as linhas de camera_corporal com cara de CFTV. So leitura.

    uv run python avulsos/fase8/efeito_exclusoes.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

CFTV = r"\m(domo|dome|cftv|ptz|bullet|hdcvi|hdtvi|videomonitoramento)\M|seguran"

with build_engine(settings).connect() as conn:
    rows = conn.execute(text(
        "select e.category, count(*), "
        "count(*) filter (where i.predicted_category is distinct from e.category) "
        "from export_rows e left join itens i on i.compra_key = e.compra_key and i.numero_item = e.numero_item "
        "group by 1 order by 1")).all()
    print("categoria | publicadas | previsao atual diferente")
    for cat, total, diff in rows:
        print(f"{cat} | {total} | {diff}")
    print("\ncamera_corporal com cara de CFTV:")
    for r in conn.execute(text(
            "select compra_key, numero_item, left(descricao_especifica, 90) from export_rows "
            "where category = 'camera_corporal' and lower(descricao_especifica) ~ :p limit 20"), {"p": CFTV}).all():
        print("  ", r)
