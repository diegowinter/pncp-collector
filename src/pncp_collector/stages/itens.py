"""Etapa 2, `itens`: baixa os itens de toda compra que ainda nao os tem.

E o passo B do `Detailer` para a base inteira (o que `scripts/baixar_itens.py` fazia, sem
a ordem pela triagem de capa: o item decide, nao a capa). A gravacao e a do `detalhar`:
tabela `itens` e `items_status`, `total_itens`, `results_status` em `compras`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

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
        detailer = Detailer(self.config, self.console, repository_factory=self.context.repository_factory)
        with self.repo() as repo:
            compras = [_compra_row(c) for c in repo.compras_without_items(self.config.detail_max_attempts)]
            if not compras:
                return StageResult()
            with detailer.client_factory(self.config) as client, make_progress(self.console) as progress:
                task = progress.add_task("Itens (compras)", total=len(compras), detail="")
                for chunk in _chunks(compras, BATCH_SIZE):
                    outcomes = detailer._map(lambda c: detailer._fetch_itens(client, c), chunk)
                    self._persist(detailer, repo, outcomes, stats)
                    progress.update(
                        task, advance=len(chunk), detail=f"itens {stats.items_stored} erros {sum(stats.errors.values())}"
                    )
        return StageResult(
            processed=stats.compras_fetched,
            failed=sum(stats.errors.values()),
            details={"items_stored": stats.items_stored, "calls": dict(stats.calls), "errors": dict(stats.errors)},
        )

    def _persist(self, detailer: Detailer, repo: Any, outcomes: Sequence[Any], stats: DetailStats) -> None:
        """Grava o lote; se o banco recusar, desfaz e grava compra a compra, marcando a que
        falhou como `erro` com uma mensagem curta (o SQLAlchemy despeja todos os
        parametros na excecao: so a primeira linha vai para `items_error`)."""
        try:
            detailer._persist_compras(repo, outcomes, stats)
            return
        except Exception as exc:  # noqa: BLE001 - qualquer falha de banco cai aqui
            repo.session.rollback()
            self.console.print(f"[yellow]Lote recusado pelo banco ({_short(exc)}); regravando compra a compra.[/yellow]")
        for out in outcomes:
            try:
                detailer._persist_compras(repo, [out], stats)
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


def _short(exc: Exception) -> str:
    first = str(exc).splitlines()[0] if str(exc) else ""
    return f"{type(exc).__name__}: {first[:300]}"
