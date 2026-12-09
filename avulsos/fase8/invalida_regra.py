"""Fase 8: a exclusao por texto passou a valer tambem na regra das categorias pequenas
(`item_rules.rule_category`). A assinatura das regras nao muda (os arquivos de categoria
sao os mesmos), entao a etapa `classificar` nao refaria nada sozinha. So pode mudar item
que a regra pos numa categoria pequena: este script apaga `predicted_model` das compras
que tem item assim, e o proximo `atualizar` refaz a previsao delas (e o que vem depois).

    uv run python avulsos/fase8/invalida_regra.py          # so conta
    uv run python avulsos/fase8/invalida_regra.py --gravar
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.item_rules import RULED_CATEGORIES

cats = sorted(RULED_CATEGORIES)
print("categorias por regra:", cats)
with build_engine(settings).begin() as conn:
    compras = [r[0] for r in conn.execute(text(
        "select distinct compra_key from itens where predicted_category = any(:c)"), {"c": cats})]
    items = conn.execute(text("select count(*) from itens where compra_key = any(:k)"), {"k": compras}).scalar()
    print(f"compras: {len(compras)}, itens nelas: {items}")
    if "--gravar" in sys.argv:
        done = conn.execute(text(
            "update itens set predicted_model = null where compra_key = any(:k)"), {"k": compras}).rowcount
        print("itens com previsao apagada:", done)
