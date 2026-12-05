import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import descriptions, load  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import build_engine

dec, desc = load(), descriptions()
inside = {tuple(o) for i, r in desc.items() if dec[i]["decisao"] != "fora" for o in r["offers"]}
with build_engine(settings).connect() as c:
    rows = c.execute(text("""select compra_key, numero_item, sequencial_resultado, is_valid, is_winner, ordem_classificacao_srp,
        situacao_compra_item_resultado_nome from itens_resultados where is_valid""")).all()
tally, order, sit = Counter(), Counter(), Counter()
per_item = Counter()
for k, n, s, valid, winner, ordem, situacao in rows:
    if (k, n, s) in inside:
        tally[("vencedor" if winner else "valido, nao e o primeiro")] += 1
        order[ordem] += 1
        sit[situacao] += 1
        per_item[(k, n)] += 1
print("precos avaliados dentro (antes do filtro de preco):", sum(tally.values()), dict(tally))
print("ordem de classificacao:", order.most_common(6))
print("situacao do resultado:", sit.most_common(6))
print("itens com mais de um preco no pacote:", sum(1 for v in per_item.values() if v > 1), "de", len(per_item), "| distribuicao:", Counter(per_item.values()).most_common(6))
