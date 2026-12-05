"""Etapa 1, `capas`: atas e contratos do PNCP (`pipeline.Collector`).

Na fase 1 a etapa so RETOMA a varredura que ficou incompleta. Comecar uma varredura
nova e o que a fase 2 define (baixar so o que e novo): ate la, uma varredura nova se
comeca pelos comandos antigos `atas` e `contratos`.
"""

from __future__ import annotations

from datetime import date

from ..db import load_done_days
from ..pipeline import Collector
from ..publish_rules import CAPAS
from .base import Budget, Scope, Stage, StageResult

DATASETS = ("atas", "contratos")


class CapasStage(Stage):
    name = CAPAS

    def _missing(self) -> tuple[Collector, date | None, dict[str, int]]:
        collector = Collector(self.config, self.console)
        reference = collector.pending_reference(list(DATASETS))
        missing: dict[str, int] = {}
        if reference is not None:
            with collector.session_factory() as session:
                for dataset in DATASETS:
                    done = load_done_days(session, dataset, reference)
                    missing[dataset] = len(set(collector.days_for(dataset, reference)) - done)
        return collector, reference, missing

    def pending(self, scope: Scope) -> int:
        """Dias que faltam na varredura incompleta mais recente (0 se nao ha nenhuma)."""
        return sum(self._missing()[2].values())

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        collector, reference, missing = self._missing()
        result = StageResult()
        if reference is None:
            return result
        # atas antes de contratos: o dedup dos contratos depende das atas gravadas
        for dataset, collect in (("atas", collector.collect_atas), ("contratos", collector.collect_contratos)):
            if missing.get(dataset):
                stats = collect(reference)
                result.details[dataset] = stats.as_dict() if hasattr(stats, "as_dict") else {}
        still = sum(self._missing()[2].values())
        result.processed = sum(missing.values()) - still
        result.failed = still
        result.details["reference"] = reference.isoformat()
        return result
