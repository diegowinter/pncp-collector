"""Etapa 5, `pdfs`: baixa os arquivos das compras com preco-alvo de categoria ativa e
manda os PDFs ao Gemini, em lote (`files.FileDownloader`, `files.ItemExtractor`).

A etapa nunca fica esperando: coleta o lote que ja voltou, baixa o que falta, envia o
que cabe no teto de gasto e devolve a vez. O que foi enviado fica como `waiting` e e
coletado na rodada seguinte. O download nao custa nada; so o envio conta no teto, pelo
custo medio por arquivo ja pago (o custo real aparece quando o lote volta).
"""

from __future__ import annotations

from typing import Any

from ..files import FileDownloader, ItemExtractor
from ..models import FileExtraction
from ..publish_rules import PDFS
from .base import STOPPED_BUDGET, Budget, Scope, Stage, StageResult

DEFAULT_FILE_COST = 0.002  # dolares por arquivo, sem historico (medido: 0,0018)


class PdfsStage(Stage):
    name = PDFS
    paid = True

    def _counts(self, repo: Any, scope: Scope) -> dict[str, int]:
        keys = self.compra_keys(scope)
        return {
            "to_download": len(
                repo.select_files_to_download(
                    scope.min_interest, max_attempts=self.config.download_max_attempts, compra_keys=keys
                )
            ),
            "to_extract": len(repo.select_files_to_extract(max_attempts=self.config.extraction_max_attempts)),
            "waiting": sum(len(files) for files in repo.pending_batches().values()),
        }

    def pending(self, scope: Scope) -> int:
        """Arquivos a baixar, PDFs baixados sem extracao e arquivos em lote ja enviado."""
        with self.repo() as repo:
            return sum(self._counts(repo, scope).values())

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        result = StageResult()
        factory = self.context.repository_factory
        with self.repo() as repo:
            counts = self._counts(repo, scope)
        result.details["pending_before"] = counts
        if counts["waiting"]:
            stats = ItemExtractor(self.config, self.console, repository_factory=factory).collect_batches()
            result.processed += stats.extracted + stats.without_items
            result.failed += stats.errors
            result.details["collected"] = {"files": stats.selected, "items": stats.items, "actual_cost_usd": round(stats.cost_usd, 4)}
        if counts["to_download"]:
            stats = FileDownloader(self.config, self.console, repository_factory=factory).run(
                scope.min_interest, compra_keys=self.compra_keys(scope)
            )
            result.processed += stats.downloaded
            result.failed += stats.errors
            result.details["downloaded"] = {"files": stats.downloaded, "errors": stats.errors, "bytes": stats.bytes}
        with self.repo() as repo:
            to_extract = len(repo.select_files_to_extract(max_attempts=self.config.extraction_max_attempts))
            unit = repo.average_cost(FileExtraction, DEFAULT_FILE_COST)
        if to_extract:
            affordable = budget.affordable(unit)
            if affordable <= 0 or not self.config.gemini_api_key:
                result.stopped = STOPPED_BUDGET
                result.details["not_sent"] = {"files": to_extract, "estimated_usd": round(to_extract * unit, 2)}
            else:
                limit = min(to_extract, affordable)
                sent = ItemExtractor(self.config, self.console, repository_factory=factory).submit_batches(limit=limit)
                cost = sent.sent * unit
                budget.spend(cost)
                result.cost_usd += cost
                result.failed += sent.errors
                result.details["sent"] = {"files": sent.sent, "batches": len(sent.batches), "estimated_usd": round(cost, 4)}
                if limit < to_extract:
                    result.stopped = STOPPED_BUDGET
        with self.repo() as repo:
            result.waiting = sum(len(files) for files in repo.pending_batches().values())
        return result
