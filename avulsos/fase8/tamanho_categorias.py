"""Fase 8: tamanho de cada categoria (compras com preco valido no escopo e precos), para
estimar um piloto por categoria. So leitura.

    uv run python avulsos/fase8/tamanho_categorias.py
"""
from rich.console import Console

from pncp_collector.stages import Scope, StageContext


def main():
    context = StageContext(console=Console(quiet=True))
    with context.repository_factory() as repo:
        threshold = repo.interest_threshold(context.config.item_interest_threshold)
        rows = [(row.name, row.status) for row in repo.category_rows()]
    print(f"{'categoria':28} {'estado':10} {'compras':>8} {'precos':>8}")
    for name, status in rows:
        keys = context.targets.compra_keys(Scope((name,), threshold))
        context.targets.reset()
        prices = context.targets.prices(Scope((name,), threshold))
        context.targets.reset()
        print(f"{name:28} {status:10} {len(keys):8} {len(prices):8}", flush=True)


if __name__ == "__main__":
    main()
