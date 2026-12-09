"""Fase 8, correcao 2: as ligacoes com `price_check = virgula_deslocada` foram gravadas
antes de `match_rules.grade` passar a aceitar a virgula com fornecedor+numero e preco
estimado. Apagar o `price_check` delas faz a etapa `casar` refazer essas compras uma vez
(regra "ligacao sem conferencia de preco", `stage_db.match_pending_compras`). Sem custo.

    uv run python avulsos/fase8/refaz_virgula.py           # so conta
    uv run python avulsos/fase8/refaz_virgula.py --gravar
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).begin() as conn:
    rows = conn.execute(text(
        "select compra_key, count(*) from item_matches where price_check = 'virgula_deslocada' group by 1")).all()
    print(f"compras: {len(rows)}, ligacoes: {sum(n for _, n in rows)}")
    if "--gravar" in sys.argv:
        done = conn.execute(text(
            "update item_matches set price_check = null where price_check = 'virgula_deslocada'")).rowcount
        print("ligacoes reabertas:", done)
