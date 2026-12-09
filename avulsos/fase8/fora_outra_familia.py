"""Fase 8, correcao 9: os precos dos pilotos retidos na etapa codificar por "classe do
catalogo de outra familia" (motivo `fora_escopo:servico` ou `:outro`), por categoria e
classe, com uma descricao de exemplo. So leitura.

    uv run python avulsos/fase8/fora_outra_familia.py servico_seguranca servico_selecao
"""
import sys
from collections import Counter, defaultdict

from rich.console import Console

from pncp_collector.stages import Scope, StageContext
from pncp_collector.stages.publicar import PublicarStage


def main():
    context = StageContext(console=Console(quiet=True))
    for name in sys.argv[1:]:
        with context.repository_factory() as repo:
            row = repo.category_row(name)
            keys = tuple(row.progress["piloto"]["compra_keys"])
            threshold = repo.interest_threshold(context.config.item_interest_threshold)
            outcomes = PublicarStage(context).outcomes(repo, Scope((name,), threshold, keys))
        held = [o for o in outcomes if o.stage == "codificar" and (o.reason or "").startswith("fora_escopo")]
        by_class = Counter()
        example = defaultdict(str)
        for o in held:
            note = (o.detail or "").split("|")[-1].strip()
            by_class[(o.reason, note[:70])] += 1
            example[(o.reason, note[:70])] = example[(o.reason, note[:70])] or " ".join((o.price.descricao or "").split())[:90]
        print(f"== {name}: {len(held)} retidos no codificar por escopo")
        for (reason, note), n in by_class.most_common(12):
            print(f"  {n:3} {reason} | {note} | ex: {example[(reason, note)]}")


if __name__ == "__main__":
    main()
