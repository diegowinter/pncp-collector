"""Etapa 1, `capas`: atas e contratos do PNCP, so o que e novo (`pipeline.Collector`).

Desde a fase 2 do plano a etapa nao varre a janela inteira. Ela pergunta ao PNCP o que
foi incluido ou alterado em cada dia (busca por data de atualizacao) e busca os dias que
faltam, do ultimo dia ja buscado ate ontem, mais uma cauda curta de dias refeitos
(`settings.capas_rescan_days`). Regras em `collect_rules`.

Cada capa que chega e comparada com a gravada. A nova cria a compra (que entra na fila da
etapa `itens`); a alterada e regravada, tem a lista de arquivos pedida de novo e devolve a
compra para a fila de itens se ela tem item de interesse; a igual nao e tocada.

A varredura completa por vigencia (atas) e por publicacao (contratos) continua existindo
como manutencao, nos comandos `atas` e `contratos`; o `atualizar` nao a comeca nem a
retoma.
"""

from __future__ import annotations

from datetime import date

from ..collect_rules import DELTA_ATAS, DELTA_CONTRATOS
from ..pipeline import Collector
from ..publish_rules import CAPAS
from .base import Budget, Scope, Stage, StageResult

# atas antes de contratos: a marca "derivado de ata" do contrato depende das atas gravadas
DATASETS = (DELTA_ATAS, DELTA_CONTRATOS)


class CapasStage(Stage):
    name = CAPAS

    def _rescan_days(self) -> int:
        with self.repo() as repo:
            return repo.capas_rescan_days(self.config.capas_rescan_days)

    def _plan(self, collector: Collector, today: date, rescan_days: int) -> dict[str, int]:
        return {dataset: len(collector.delta_plan(dataset, today, rescan_days)) for dataset in DATASETS}

    def pending(self, scope: Scope) -> int:
        """Dias de atualizacao ainda por buscar, somando atas e contratos."""
        collector = Collector(self.config, self.console)
        return sum(self._plan(collector, date.today(), self._rescan_days()).values())

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        today = date.today()
        rescan_days = self._rescan_days()
        collector = Collector(self.config, self.console)
        before = self._plan(collector, today, rescan_days)
        result = StageResult(details={"reference": today.isoformat(), "rescan_days": rescan_days})
        calls = 0
        for dataset in DATASETS:
            if before[dataset]:
                stats = collector.collect_delta(
                    dataset, today, min_interest=scope.min_interest, rescan_days=rescan_days
                )
                result.details[dataset] = stats.as_dict()
                calls += stats.calls
        still = sum(self._plan(collector, today, rescan_days).values())
        result.processed = sum(before.values()) - still
        result.failed = still
        result.details["days_before"] = before
        result.details["calls"] = calls
        return result
