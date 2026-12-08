"""Fase 7: os precos do piloto de uma categoria que ficaram `sem_codigo`, com o detalhe e a
classe que a etapa do catalogo deu a descricao. So leitura.

    uv run python avulsos/fase7/sem_codigo.py drone_rpas
"""
import sys
from collections import Counter

from rich.console import Console

from pncp_collector.item_rules import normalize_descricao
from pncp_collector.stages import Scope, StageContext
from pncp_collector.stages.publicar import PublicarStage


def main():
    name = sys.argv[1]
    context = StageContext(console=Console(quiet=True))
    with context.repository_factory() as repo:
        row = repo.category_row(name)
        keys = tuple(row.progress["piloto"]["compra_keys"])
        threshold = repo.interest_threshold(context.config.item_interest_threshold)
        scope = Scope((name,), threshold, keys)
        outcomes = PublicarStage(context).outcomes(repo, scope)
        answers = repo.catalog_answers()
        names = repo.catalog_class_names()
    missing = [o for o in outcomes if o.reason == "sem_codigo"]
    print(f"{len(missing)} sem_codigo")
    print(Counter(o.detail for o in missing).most_common(5))
    classes = Counter()
    for o in missing:
        answer = answers.get(normalize_descricao(o.price.descricao or ""))
        key = (answer[0], answer[1]) if answer else None
        classes[(key, names.get(key, "") if key else "sem resposta")] += 1
    for (key, label), n in classes.most_common(15):
        print(f"  {n:4}  {key}  {label}")
    for o in missing[:12]:
        print("   -", " ".join((o.price.descricao or "").split())[:120])


if __name__ == "__main__":
    main()
