"""Fase 8: detalhe do efeito_exclusoes. Para arma_nao_letal, a previsao atual das linhas
publicadas que divergem; para camera_corporal com cara de CFTV, a descricao do PNCP e a
previsao. So leitura.

    uv run python avulsos/fase8/efeito_exclusoes_2.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    print("arma_nao_letal publicadas por previsao atual:")
    for r in conn.execute(text(
            "select i.predicted_category, i.predicted_model, count(*), min(i.predicted_at)::text, max(i.predicted_at)::text "
            "from export_rows e join itens i using (compra_key, numero_item) "
            "where e.category = 'arma_nao_letal' group by 1, 2 order by 3 desc")).all():
        print("  ", r)
    print("\nexemplos divergentes:")
    for r in conn.execute(text(
            "select i.predicted_category, left(i.descricao, 100) "
            "from export_rows e join itens i using (compra_key, numero_item) "
            "where e.category = 'arma_nao_letal' and i.predicted_category is distinct from 'arma_nao_letal' limit 12")).all():
        print("  ", r)
    print("\ncamera_corporal publicadas: descricao do PNCP e previsao")
    for r in conn.execute(text(
            "select i.predicted_category, i.predicted_model, left(i.descricao, 110) "
            "from export_rows e join itens i using (compra_key, numero_item) "
            "where e.category = 'camera_corporal'")).all():
        print("  ", r)
