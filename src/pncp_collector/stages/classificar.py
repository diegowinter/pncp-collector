"""Etapa 3, `classificar`: categoria, interesse e escopo (a natureza: compra, locacao,
servico, seguro, peca, usado) de cada item ainda sem previsao atual
(`item_classifier.ItemClassifier.predict`).

"Previsao atual" = feita com o modelo de categorias, o modelo de escopo e as regras de
texto em vigor (`ItemClassifier.prediction_id`). Atencao: quando qualquer um deles muda
(retreino, ou regra nova no arquivo de uma categoria ou em `_scope.toml`), TODO item fica
sem previsao atual e a etapa refaz o banco inteiro (cerca de 1 h em 2026-12-05, com 9,9
milhoes de itens). A etapa e retomavel: interrompida, continua de onde parou.
"""

from __future__ import annotations

from ..item_classifier import ItemClassifier
from ..publish_rules import CLASSIFICAR
from .base import Budget, Scope, Stage, StageResult


class ClassificarStage(Stage):
    name = CLASSIFICAR

    def _classifier(self) -> ItemClassifier:
        return ItemClassifier(self.config, self.console, repository_factory=self.context.repository_factory)

    def _model_id(self) -> str | None:
        """O identificador da previsao atual, lido dos metadados (sem carregar modelo)."""
        return self._classifier().prediction_id()

    def pending(self, scope: Scope) -> int:
        model_id = self._model_id()
        if model_id is None:
            return 0
        with self.repo() as repo:
            return repo.count_items_to_predict(model_id, refresh=False)

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        if self._model_id() is None:
            return StageResult(failed=1, details={"erro": "modelo nao encontrado em PNCP_MODELS_DIR; treine antes"})
        if not self.pending(scope):
            return StageResult()
        summary = self._classifier().predict()
        return StageResult(
            processed=summary.get("items", 0),
            details={k: summary.get(k) for k in ("model_id", "compras", "seconds", "by_rule", "scopes") if k in summary},
        )
