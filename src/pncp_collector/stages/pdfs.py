"""Etapa 5, `pdfs`: baixa os arquivos das compras com preco-alvo de categoria ativa,
manda ao Gemini, em lote, e confere o que voltou (`files.FileDownloader`,
`files.ItemExtractor`, `files.ExtractionChecker`).

A etapa nunca fica esperando: coleta o lote que ja voltou, baixa o que falta, confere por
codigo o que foi lido (sem custo), envia o que cabe no teto de gasto e devolve a vez. O
que foi enviado fica como `waiting` e e coletado na rodada seguinte.

Desde a fase 4 do plano:

- o contrato cujo fornecedor nao venceu nenhum item ativo da compra nao e baixado nem
  lido (`file_rules.skip_contract`);
- o arquivo que falhou segue por um caminho de recuperacao (`file_rules.next_route`):
  resposta cortada vai em blocos de paginas, bloqueio vai como texto, arquivo grande vai
  inteiro pela Files API, DOCX e ZIP sao abertos; o que nao tem conserto e registrado
  como ilegivel;
- o custo conta no envio, pelo custo medio por arquivo ja pago vezes o peso do caminho
  (`ROUTE_WEIGHT`): documento em blocos custa varias vezes o comum.
"""

from __future__ import annotations

from typing import Any

from .. import extraction_rules
from ..categories import scope as scope_rules
from ..db import FileRow
from ..file_rules import KIND_TEXT, KIND_UNREADABLE, UPLOAD, Route
from ..files import ExtractionChecker, FileDownloader, ItemExtractor
from ..models import FileExtraction
from ..publish_rules import PDFS, in_scope
from .base import STOPPED_BUDGET, Budget, Scope, Stage, StageResult

DEFAULT_FILE_COST = 0.002  # dolares por arquivo, sem historico (medido: 0,0018)
#: quantas vezes o custo medio de um arquivo cada caminho custa. Medido em 2026-12-07 nos
#: lotes de 05/12: a resposta cortada pagou de US$ 0,02 a 0,08 por tentativa (o comum paga
#: 0,002); o arquivo grande e so mais paginas.
ROUTE_WEIGHT = {"cortada": 15.0, "grande": 3.0, "comum": 1.0}


def route_weight(route: Route) -> float:
    if route.kind == KIND_UNREADABLE:
        return 0.0
    if route.block_pages is None or route.kind == KIND_TEXT:
        return ROUTE_WEIGHT["comum"]
    return ROUTE_WEIGHT["grande"] if route.block_pages == UPLOAD else ROUTE_WEIGHT["cortada"]


class PdfsStage(Stage):
    name = PDFS
    paid = True

    def _work(self, repo: Any, scope: Scope) -> tuple[set[tuple[str, str, int]], int]:
        """(chaves dos arquivos que a etapa baixa e le, quantos contratos foram pulados)."""
        rules = scope_rules()
        winners = repo.winners_by_compra({price.key for price in self.prices(scope) if in_scope(price, rules)})
        pairs, _, skipped = repo.files_to_work(scope.min_interest, self.compra_keys(scope), winners)
        return {row.key for _, row in pairs}, skipped

    def _to_download(self, repo: Any, scope: Scope, wanted: set[tuple[str, str, int]]) -> int:
        rows = repo.select_files_to_download(
            scope.min_interest, max_attempts=self.config.download_max_attempts, compra_keys=self.compra_keys(scope)
        )
        return sum(1 for row in rows if row.key in wanted)

    def _to_extract(self, repo: Any, wanted: set[tuple[str, str, int]]) -> list[tuple[FileRow, Route]]:
        rows = repo.select_files_to_extract(max_attempts=self.config.extraction_max_attempts, only=wanted)
        return [(row, row.route(self.config.extraction_max_attempts)) for row in rows]

    def pending(self, scope: Scope) -> int:
        """Arquivos a baixar, arquivos baixados com caminho ate o Gemini, arquivos em lote
        ja enviado e extracoes ainda nao conferidas."""
        with self.repo() as repo:
            wanted, _ = self._work(repo, scope)
            return (
                self._to_download(repo, scope, wanted)
                + len(self._to_extract(repo, wanted))
                + sum(len(files) for files in repo.pending_batches().values())
                + repo.count_extractions_to_check(extraction_rules.VERSION)
            )

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        result = StageResult()
        factory = self.context.repository_factory
        extractor = ItemExtractor(self.config, self.console, repository_factory=factory)
        with self.repo() as repo:
            wanted, skipped = self._work(repo, scope)
            waiting = sum(len(files) for files in repo.pending_batches().values())
            to_download = self._to_download(repo, scope, wanted)
        result.details["skipped_contracts"] = skipped
        if waiting:
            stats = extractor.collect_batches()
            result.processed += stats.extracted
            result.failed += stats.errors
            result.details["collected"] = {"files": stats.selected, "items": stats.items, "actual_cost_usd": round(stats.cost_usd, 4)}
        if to_download:
            stats = FileDownloader(self.config, self.console, repository_factory=factory).run(
                scope.min_interest, compra_keys=self.compra_keys(scope), only=wanted
            )
            result.processed += stats.downloaded
            result.failed += stats.errors
            result.details["downloaded"] = {"files": stats.downloaded, "errors": stats.errors, "bytes": stats.bytes}
        self._check(result, factory)
        self.send(result, wanted, budget)
        with self.repo() as repo:
            result.waiting = sum(len(files) for files in repo.pending_batches().values())
        return result

    def send(self, result: StageResult, wanted: set[tuple[str, str, int]], budget: Budget) -> None:
        """Envia ao Gemini, em lote, o que tem caminho e cabe no teto; registra o ilegivel."""
        factory = self.context.repository_factory
        extractor = ItemExtractor(self.config, self.console, repository_factory=factory)
        with self.repo() as repo:
            plan = self._to_extract(repo, wanted)
            unit = repo.average_cost(FileExtraction, DEFAULT_FILE_COST)
        if plan:
            # O que nao custa (registrar o ilegivel) vai sempre; o resto, ate onde o teto der.
            chosen: list[FileRow] = []
            cost = 0.0
            left = 0
            left_cost = 0.0
            can_pay = bool(self.config.gemini_api_key)
            for row, route in plan:
                price = unit * route_weight(route)
                if price == 0 or (can_pay and cost + price <= budget.remaining + 1e-9):
                    chosen.append(row)
                    cost += price
                else:
                    left += 1
                    left_cost += price
            if chosen:
                prices = {id(row): unit * route_weight(route) for row, route in plan}
                already = result.cost_usd
                accrued = [0.0]

                def note(batch: Sequence[Any]) -> None:
                    # fase 8: o gasto de cada lote vai para a rodada na hora, nao so no fim
                    accrued[0] += sum(prices.get(id(row), 0.0) for row in batch)
                    with self.repo() as repo:
                        repo.note_run_cost(self.run_id, already + accrued[0])

                sent = extractor.submit_batches(rows=chosen, on_batch=note)
                budget.spend(cost)
                result.cost_usd += cost
                result.failed += sent.errors
                result.processed += sent.unreadable
                result.details["sent"] = {
                    "files": sent.sent,
                    "requests": sent.requests,
                    "routes": sent.routes,
                    "unreadable": sent.unreadable,
                    "without_poppler": sent.without_poppler,
                    "batches": len(sent.batches),
                    "estimated_usd": round(cost, 4),
                }
                if sent.unreadable:
                    self._check(result, factory)  # o ilegivel registrado tambem e conferido
            if left:
                result.stopped = STOPPED_BUDGET
                result.details["not_sent"] = {"files": left, "estimated_usd": round(left_cost, 2)}

    def _check(self, result: StageResult, factory: Any) -> None:
        with self.repo() as repo:
            if not repo.count_extractions_to_check(extraction_rules.VERSION):
                return
        stats = ExtractionChecker(self.config, self.console, repository_factory=factory).run()
        result.processed += stats.checked
        previous = result.details.get("checked") or {}
        result.details["checked"] = {
            "files": stats.checked + previous.get("files", 0),
            "with_flags": stats.with_flags + previous.get("with_flags", 0),
            "lines_changed": stats.lines_changed + previous.get("lines_changed", 0),
            "reread": stats.reread or previous.get("reread", {}),
        }
