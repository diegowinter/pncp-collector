"""Etapa 8, `publicar`: decide o destino de cada preco-alvo e grava `price_status` (uma
linha por preco: etapa, situacao e motivo) e `export_rows` (a tabela de exportacao).

As regras estao em `publish_rules`. A gravacao e pela diferenca: so muda a linha cujo
conteudo mudou, e sai de `export_rows` a que deixou de valer. Sem custo.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from .. import categories as category_files
from ..models import PriceState
from ..publish import load_context
from ..publish_rules import PUBLICAR, Outcome, decide_all
from .base import Budget, Scope, Stage, StageResult


class PublicarStage(Stage):
    name = PUBLICAR

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._computed: tuple[Scope, list[Outcome]] | None = None

    def outcomes(self, repo: Any, scope: Scope) -> list[Outcome]:
        if self._computed is None or self._computed[0] != scope:
            prices = self.prices(scope)
            ctx = load_context(repo, category_files.load(), prices, self.config, scope.min_interest)
            self._computed = (scope, decide_all(prices, ctx))
        return self._computed[1]

    def _sync(self, repo: Any, outcomes: list[Outcome], dry_run: bool) -> dict[str, dict[str, int]]:
        return {
            "price_status": repo.sync_price_status([o.status_row() for o in outcomes], self.run_id, dry_run=dry_run),
            "export_rows": repo.sync_export_rows([o.row for o in outcomes if o.row is not None], self.run_id, dry_run=dry_run),
        }

    def pending(self, scope: Scope) -> int:
        """Linhas de `price_status` e de `export_rows` que mudariam agora."""
        with self.repo() as repo:
            report = self._sync(repo, self.outcomes(repo, scope), dry_run=True)
        return sum(sum(counts.values()) for counts in report.values())

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        with self.repo() as repo:
            outcomes = self.outcomes(repo, scope)
            report = self._sync(repo, outcomes, dry_run=False)
            repo.commit()
        self._computed = None
        by_status = Counter(o.status for o in outcomes)
        return StageResult(
            processed=sum(sum(counts.values()) for counts in report.values()),
            details=report
            | {
                "prices": len(outcomes),
                "by_status": dict(by_status),
                "published": by_status[PriceState.PUBLICADO],
                "by_reason": dict(Counter(o.reason for o in outcomes if o.reason)),
            },
        )
