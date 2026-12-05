"""Etapa 3, `classificar`: categoria e interesse de cada item ainda sem previsao do
modelo atual (`item_classifier.ItemClassifier.predict`).

Atencao: quando o identificador do modelo muda (retreino), TODO item fica sem previsao
do modelo atual e a etapa refaz o banco inteiro (cerca de 1 h, medido em 2026-12-05).
"""

from __future__ import annotations

import json

from ..item_classifier import ItemClassifier
from ..publish_rules import CLASSIFICAR
from .base import Budget, Scope, Stage, StageResult


class ClassificarStage(Stage):
    name = CLASSIFICAR

    def _classifier(self) -> ItemClassifier:
        return ItemClassifier(self.config, self.console, repository_factory=self.context.repository_factory)

    def _model_id(self) -> str | None:
        """O identificador do modelo salvo, lido do arquivo de metadados (sem carregar o modelo)."""
        classifier = self._classifier()
        if not classifier.model_path.exists() or not classifier.meta_path.exists():
            return None
        return json.loads(classifier.meta_path.read_text(encoding="utf-8")).get("model_id")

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
            details={k: summary.get(k) for k in ("model_id", "compras", "seconds", "by_rule") if k in summary},
        )
