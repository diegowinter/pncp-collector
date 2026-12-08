"""Fase 5, entrega 8: precos-alvo que NAO estao casados e tem, em algum documento lido da
compra, uma linha com os tres sinais (fornecedor, preco e descricao parecida). So leitura.

    uv run python avulsos/fase5/tres_sinais.py [--lista N]
"""

from __future__ import annotations

import sys
from collections import Counter

from sqlalchemy import text

from pncp_collector import categories as category_files
from pncp_collector.config import Settings
from pncp_collector.db import build_engine, build_session_factory
from pncp_collector.match_rules import MIN_SIMILARITY, _unit_price, close, same_supplier, similarity
from pncp_collector.publish import load_targets
from pncp_collector.publish_rules import in_scope
from pncp_collector.stage_db import StageRepository


def main() -> None:
    show = int(sys.argv[sys.argv.index("--lista") + 1]) if "--lista" in sys.argv else 0
    session = build_session_factory(build_engine(Settings()))()
    repo = StageRepository(session)
    categories = category_files.load()
    rules = category_files.scope()
    limiar = float(session.execute(text("select value from settings where key = 'item_interest_threshold'")).scalar())
    targets = [p for p in load_targets(repo, categories, repo.active_categories(), limiar) if in_scope(p, rules)]
    open_prices = {p.key: p for p in targets if p.match_status != "casado"}
    keys = sorted({key[0] for key in open_prices})
    print(f"precos-alvo no escopo: {len(targets)}; nao casados: {len(open_prices)} em {len(keys)} compras")
    by_status: Counter = Counter()
    shown = 0
    for start in range(0, len(keys), 500):
        chunk = keys[start : start + 500]
        offers, documents = repo.match_inputs(limiar, chunk)
        for key in chunk:
            for offer in offers.get(key, []):
                price = open_prices.get(offer.key)
                if price is None:
                    continue
                found = None
                for doc in documents.get(key, []):
                    for index, item in enumerate(doc.items):
                        if index in doc.ignored:
                            continue
                        supplier = item.get("forn") or doc.supplier or doc.pncp_supplier
                        if (
                            same_supplier(offer.supplier, supplier)
                            and close(_unit_price(item), offer.unit_price)
                            and similarity(item.get("desc"), offer.description) >= MIN_SIMILARITY
                        ):
                            found = (doc, index, item)
                            break
                    if found:
                        break
                if found:
                    status = f"{price.match_status}/{price.match_reason or ''}"
                    by_status[status] += 1
                    if shown < show:
                        shown += 1
                        doc, index, item = found
                        print(f"{offer.key} {status} doc={doc.key} linha={index} n={item.get('n')} qtd={offer.quantity}/{item.get('qtd')} vu={offer.unit_price}")
                        print(f"    PNCP: {(offer.description or '')[:110]}\n    PDF:  {(item.get('desc') or '')[:110]}")
    print("com os tres sinais e nao casados:", sum(by_status.values()))
    for status, count in by_status.most_common():
        print(f"  {status:40} {count}")


if __name__ == "__main__":
    main()
