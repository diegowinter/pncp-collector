"""Etapa 2, `itens`: baixa os itens de toda compra que esta na fila.

E o passo B do `Detailer` para a base inteira (o que `scripts/baixar_itens.py` fazia, sem
a ordem pela triagem de capa: o item decide, nao a capa). A gravacao e a do `detalhar`:
tabela `itens` e `items_status`, `total_itens`, `results_status` em `compras`.

Quem esta na fila (`items_status` pendente, ou erro ate o maximo de tentativas): a compra
nova, criada pela etapa `capas`, e a compra que a etapa `capas` devolveu porque uma capa
dela entrou ou mudou (fase 2). Nessa segunda, o item que chega diferente do gravado reabre
o que depende dele (`collect_rules.item_changes`): descricao nova pede previsao nova; item
alterado no PNCP pede o resultado de novo.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..collect_rules import item_changes
from ..db import _compra_row
from ..detail import Detailer, _chunks
from ..detail_rules import DetailStats
from ..models import ItemsStatus
from ..pipeline import BATCH_SIZE, make_progress
from ..publish_rules import ITENS
from .base import Budget, Scope, Stage, StageResult


class ItensStage(Stage):
    name = ITENS

    def pending(self, scope: Scope) -> int:
        with self.repo() as repo:
            return len(repo.compras_without_items(self.config.detail_max_attempts, count_only=True))

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        stats = DetailStats()
        reopened = {"repredict": 0, "refetch_results": 0}
        detailer = Detailer(self.config, self.console, repository_factory=self.context.repository_factory)
        with self.repo() as repo:
            compras = [_compra_row(c) for c in repo.compras_without_items(self.config.detail_max_attempts)]
            if not compras:
                return StageResult()
            with detailer.client_factory(self.config) as client, make_progress(self.console) as progress:
                task = progress.add_task("Itens (compras)", total=len(compras), detail="")
                for chunk in _chunks(compras, BATCH_SIZE):
                    outcomes = detailer._map(lambda c: detailer._fetch_itens(client, c), chunk)
                    self._persist(detailer, repo, outcomes, stats, reopened)
                    progress.update(
                        task, advance=len(chunk), detail=f"itens {stats.items_stored} erros {sum(stats.errors.values())}"
                    )
        return StageResult(
            processed=stats.compras_fetched,
            failed=sum(stats.errors.values()),
            details={
                "items_stored": stats.items_stored,
                "items_to_repredict": reopened["repredict"],
                "items_to_refetch_results": reopened["refetch_results"],
                "calls": dict(stats.calls),
                "errors": dict(stats.errors),
            },
        )

    def _persist(
        self, detailer: Detailer, repo: Any, outcomes: Sequence[Any], stats: DetailStats, reopened: dict[str, int]
    ) -> None:
        """Grava o lote; se o banco recusar, desfaz e grava compra a compra, marcando a que
        falhou como `erro` com uma mensagem curta (o SQLAlchemy despeja todos os
        parametros na excecao: so a primeira linha vai para `items_error`)."""
        try:
            self._store(detailer, repo, outcomes, stats, reopened)
            return
        except Exception as exc:  # noqa: BLE001 - qualquer falha de banco cai aqui
            repo.session.rollback()
            self.console.print(f"[yellow]Lote recusado pelo banco ({_short(exc)}); regravando compra a compra.[/yellow]")
        for out in outcomes:
            try:
                self._store(detailer, repo, [out], stats, reopened)
            except Exception as exc:  # noqa: BLE001
                repo.session.rollback()
                repo.update_compra(
                    out.compra.compra_key,
                    items_status=ItemsStatus.ERRO,
                    items_error=f"gravacao: {_short(exc)}",
                    items_attempts=out.compra.items_attempts + 1,
                )
                repo.commit()
                stats.errors["gravacao"] += 1

    @staticmethod
    def _store(detailer: Detailer, repo: Any, outcomes: Sequence[Any], stats: DetailStats, reopened: dict[str, int]) -> None:
        """Reabre o que mudou e grava os itens, na mesma transacao (o `_persist_compras`
        fecha com commit). O upsert dos itens nao toca na previsao nem na data em que o
        resultado foi buscado, entao a reabertura feita antes continua valendo."""
        fetched = [out for out in outcomes if not out.error and out.itens]
        stored = repo.stored_items([out.compra.compra_key for out in fetched])
        counts = {"repredict": 0, "refetch_results": 0}
        for out in fetched:
            known = stored.get(out.compra.compra_key)
            if not known:
                continue
            changes = item_changes(known, out.itens)
            repo.reopen_items(out.compra.compra_key, changes.repredict, changes.refetch_results)
            counts["repredict"] += len(changes.repredict)
            counts["refetch_results"] += len(changes.refetch_results)
        detailer._persist_compras(repo, outcomes, stats)
        for name, value in counts.items():
            reopened[name] += value


def _short(exc: Exception) -> str:
    first = str(exc).splitlines()[0] if str(exc) else ""
    return f"{type(exc).__name__}: {first[:300]}"
