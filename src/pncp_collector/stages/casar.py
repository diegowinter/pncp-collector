"""Etapa 6, `casar`: liga cada preco ao documento em que ele esta (`matching.ItemMatcher`,
so regras, e `matching.ModelMatcher`, modelo de texto em lote).

Regras: so nas compras do recorte que precisam, isto e, com preco valido ainda sem
situacao ou com extracao gravada depois da ultima rodada de casamento. A unidade de
trabalho das regras e a compra inteira (todo preco de item de interesse dela), como
sempre foi; quem filtra por item e a etapa `publicar`.

Modelo: coleta o lote que ja voltou e envia, dentro do teto de gasto, os precos que as
regras deixaram em aberto. Nunca fica esperando o lote.
"""

from __future__ import annotations

from typing import Any

from ..matching import ItemMatcher, ModelMatcher, ModelMatchStats
from ..models import ItemMatchRequest
from ..publish_rules import CASAR
from .base import STOPPED_BUDGET, Budget, Scope, Stage, StageResult

DEFAULT_REQUEST_COST = 0.01  # dolares por pedido (uma compra), sem historico


class CasarStage(Stage):
    name = CASAR
    paid = True

    def _state(self, repo: Any, scope: Scope) -> dict[str, Any]:
        keys = self.compra_keys(scope)
        return {
            "rules": repo.match_pending_compras(scope.min_interest, keys, repo.last_match_start(f"{self.name}")),
            "open": len(repo.open_match_offers(keys, self.config.extraction_max_attempts)),
            "waiting": repo.count_waiting_match_requests(),
        }

    def pending(self, scope: Scope) -> int:
        """Compras para as regras, compras com preco em aberto para o modelo e pedidos
        em lote ja enviado."""
        with self.repo() as repo:
            state = self._state(repo, scope)
        return len(state["rules"]) + state["open"] + state["waiting"]

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        result = StageResult()
        factory = self.context.repository_factory
        with self.repo() as repo:
            state = self._state(repo, scope)
        result.details["pending_before"] = {"rules": len(state["rules"]), "open": state["open"], "waiting": state["waiting"]}
        if state["rules"]:
            stats = ItemMatcher(self.config, self.console, repository_factory=factory).run(
                scope.min_interest, compra_keys=state["rules"]
            )
            result.processed += stats.compras
            result.details["rules"] = {"compras": stats.compras, "offers": stats.offers, "by_status": dict(stats.by_status)}
        self.context.targets.reset()
        self._model(scope, budget, result)
        return result

    def _model(self, scope: Scope, budget: Budget, result: StageResult) -> None:
        matcher = ModelMatcher(self.config, self.console, repository_factory=self.context.repository_factory)
        keys = self.compra_keys(scope)
        with self.repo() as repo:
            batches = repo.pending_match_batches()
            open_compras = len(repo.open_match_offers(keys, self.config.extraction_max_attempts))
            unit = repo.average_cost(ItemMatchRequest, DEFAULT_REQUEST_COST)
            affordable = budget.affordable(unit) if self.config.gemini_api_key else 0
            if open_compras and affordable <= 0:
                result.stopped = STOPPED_BUDGET
                result.details["not_sent"] = {"compras": open_compras, "estimated_usd": round(open_compras * unit, 2)}
            if batches or (open_compras and affordable > 0):
                stats = ModelMatchStats(model=self.config.gemini_model)
                with matcher.client_factory(self.config) as client:
                    for name, requests in batches.items():
                        matcher._collect(client, repo, scope.min_interest, name, requests, stats)
                    if open_compras and affordable > 0:
                        limit = min(open_compras, affordable)
                        matcher._submit(client, repo, scope.min_interest, keys, limit, stats)
                        cost = stats.requests * unit
                        budget.spend(cost)
                        result.cost_usd += cost
                        if limit < open_compras:
                            result.stopped = STOPPED_BUDGET
                repo.rollback()
                result.processed += stats.answered
                result.failed += stats.errors
                result.details["model"] = {
                    "sent": stats.requests,
                    "answered": stats.answered,
                    "confirmed": stats.confirmed,
                    "not_there": stats.not_there,
                    "actual_cost_usd": round(stats.cost_usd, 4),
                }
            result.waiting = repo.count_waiting_match_requests()
