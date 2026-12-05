"""Etapa 4, `precos`: preco homologado dos itens de interesse e a lista de arquivos das
capas das compras em que algum deles fechou com preco valido (`detail.Detailer`, passos
C, A e D, nessa ordem; o passo B e a etapa `itens`).
"""

from __future__ import annotations

from ..detail import Detailer
from ..detail_rules import ATA, CONTRATO, revisit_statuses
from ..publish_rules import PRECOS
from .base import Budget, Scope, Stage, StageResult

STEPS = "CAD"


class PrecosStage(Stage):
    name = PRECOS

    def _counts(self, scope: Scope) -> dict[str, int]:
        with self.repo() as repo:
            items = repo.count_interest_results(scope.min_interest)["items_pending"]
            documents = sum(
                len(
                    repo.select_documents(
                        tipo,
                        revisit_statuses(),
                        max_attempts=self.config.detail_max_attempts,
                        cnpj=self.config.cnpj,
                        min_interest=scope.min_interest,
                    )
                )
                for tipo in (ATA, CONTRATO)
            )
        return {"items": items, "documents": documents}

    def pending(self, scope: Scope) -> int:
        """Itens de interesse sem resultado buscado mais capas sem a lista de arquivos."""
        return sum(self._counts(scope).values())

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        before = self._counts(scope)
        if not sum(before.values()):
            return StageResult()
        detailer = Detailer(self.config, self.console, repository_factory=self.context.repository_factory)
        stats = detailer.run(steps=STEPS, min_interest=scope.min_interest)
        return StageResult(
            processed=stats.calls.get("resultados", 0) + stats.documents_processed,
            failed=sum(stats.errors.values()),
            details={
                "pending_before": before,
                "results_stored": stats.results_stored,
                "files_stored": stats.files_stored,
                "documents_closed": stats.documents_closed,
                "calls": dict(stats.calls),
                "errors": dict(stats.errors),
            },
        )
