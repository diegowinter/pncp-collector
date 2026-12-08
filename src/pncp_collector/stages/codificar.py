"""Etapa 7, `codificar`: a decisao de escopo e de codigo de cada descricao casada.

Na fase 1 nao ha decisao nova por modelo de linguagem. A etapa:

  1. deixa valer as decisoes do pacote de 2026-11-29 ja gravadas em
     `description_decisions` (carregadas de `package_reviews` por
     `avulsos/pacote_2026-11-29/carrega_decisoes.py`);
  2. para a descricao que o pacote nao cobre, grava a decisao da etapa automatica do
     catalogo (`publish_rules.automatic_decision`), com confianca `baixa`, sem custo
     quando a descricao ja esta em `item_catalog_matches`;
  3. a descricao que ainda nao passou pelo catalogo entra na fila dele
     (`catalog.CatalogClassifier`, pago, em lote), dentro do teto de gasto. A etapa nao
     espera o lote: a decisao e gravada na rodada em que a resposta ja voltou.

A fase 6 troca os passos 2 e 3 pela escolha de codigo de verdade.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .. import categories as category_files
from ..catalog import CatalogClassifier, CatalogStats, NearestItems
from ..item_rules import normalize_descricao
from ..match_rules import CASADO
from ..models import ItemCatalogMatch
from ..pipeline import make_progress
from ..publish import load_context
from ..publish_rules import CODIFICAR, Decision, automatic_decision, in_scope, resolve
from .base import STOPPED_BUDGET, Budget, Scope, Stage, StageResult

DEFAULT_DESCRIPTION_COST = 0.002  # dolares por descricao, sem historico


class CodificarStage(Stage):
    name = CODIFICAR
    paid = True

    def _plan(self, repo: Any, scope: Scope) -> tuple[list[Decision], dict[str, dict[str, Any]]]:
        """(decisoes da etapa automatica que ja da para gravar, descricoes que ainda
        precisam passar pelo catalogo: descricao normalizada -> linha da fila)."""
        prices = self.prices(scope)
        categories = category_files.load()
        ctx = load_context(repo, categories, prices, self.config, scope.min_interest)
        need: dict[str, tuple[Any, Any]] = {}
        for price in prices:
            if price.match_status != CASADO or not in_scope(price, ctx.scope_rules):
                continue
            found = resolve(price, ctx)
            if found.best is not None and found.decision is None:
                need.setdefault(found.keys.base, (price, found.keys))
        if not need:
            return [], {}
        answers = repo.catalog_answers()
        class_category = {(r["tipo"], r["class_code"]): r["category"] for r in category_files.catalog_class_rows()}
        open_classes = set()
        for price, _ in need.values():
            answer = answers.get(normalize_descricao(price.descricao or ""))
            if answer and answer[1] is not None and not answer[3]:
                open_classes.add((answer[0], answer[1]))
        nearest = NearestItems(repo.catalog_class_items(sorted(open_classes))) if open_classes else None
        decisions: list[Decision] = []
        to_classify: dict[str, dict[str, Any]] = {}
        for price, keys in need.values():
            norm = normalize_descricao(price.descricao or "")
            decision = automatic_decision(categories[price.category], keys, answers.get(norm), class_category, nearest, price.scope)
            if decision is not None:
                decisions.append(decision)
            elif norm:
                to_classify.setdefault(
                    norm, {"descricao_norm": norm, "descricao": price.descricao, "material_ou_servico": price.material_ou_servico}
                )
        return decisions, to_classify

    def pending(self, scope: Scope) -> int:
        """Decisoes a gravar, descricoes a mandar ao catalogo e respostas em lote enviado."""
        with self.repo() as repo:
            decisions, to_classify = self._plan(repo, scope)
            return len(decisions) + len(to_classify) + repo.count_waiting_catalog()

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        result = StageResult()
        with self.repo() as repo:
            decisions, to_classify = self._plan(repo, scope)
            result.processed += self._save(repo, decisions)
            waiting = repo.count_waiting_catalog()
            queued = repo.catalog_unanswered(to_classify)
            new = sorted((row for norm, row in to_classify.items() if norm not in queued), key=_stable)
            # na fila e nunca enviada (rodada que caiu entre a fila e o envio): vai de novo
            unsent = repo.catalog_unsent(to_classify)
            unit = repo.average_cost(ItemCatalogMatch, DEFAULT_DESCRIPTION_COST)
            affordable = budget.affordable(unit) if self.config.gemini_api_key else 0
            result.details["pending_before"] = {"decisions": len(decisions), "to_classify": len(to_classify), "waiting": waiting}
            if to_classify and affordable <= 0:
                result.stopped = STOPPED_BUDGET
                result.details["not_sent"] = {"descriptions": len(to_classify), "estimated_usd": round(len(to_classify) * unit, 2)}
            if waiting or (to_classify and affordable > 0):
                collected = self._catalog(repo, new[:affordable] if affordable > 0 else [], budget, unit, result, retry=bool(unsent) and affordable > 0)
                if affordable > 0 and len(new) > affordable:
                    result.stopped = STOPPED_BUDGET
                if collected:
                    self.context.targets.reset()
                    result.processed += self._save(repo, self._plan(repo, scope)[0])
            result.waiting = repo.count_waiting_catalog()
        return result

    @staticmethod
    def _save(repo: Any, decisions: list[Decision]) -> int:
        if decisions:
            repo.upsert_description_decisions([d.as_row() for d in decisions])
            repo.commit()
        return len(decisions)

    def _catalog(self, repo: Any, new: list[dict[str, Any]], budget: Budget, unit: float, result: StageResult, retry: bool = False) -> int:
        """Coleta o lote do catalogo que ja voltou e envia as descricoes novas. Devolve
        quantas respostas foram gravadas."""
        classifier = CatalogClassifier(self.config, self.console, repository_factory=self.context.repository_factory)
        classifier._limit = None
        stats = CatalogStats(model=classifier.model)
        with classifier.client_factory(self.config) as client, make_progress(self.console) as progress:
            for name, rows in repo.pending_catalog_batches().items():
                classifier._collect(client, repo, name, rows, stats)
            answered, actual = stats.answered, stats.cost_usd
            if new or retry:
                if new:
                    repo.seed_catalog_descriptions(new)
                    repo.commit()
                classifier._embed_classes(client, repo, stats, progress)
                self._embed_queue(classifier, client, repo, stats)
                classifier._submit(client, repo, stats, progress)
                cost = (stats.cost_usd - actual) + stats.requests * unit
                budget.spend(cost)
                result.cost_usd += cost
        repo.rollback()
        result.failed += stats.errors
        result.details["catalog"] = {"sent": stats.requests, "answered": answered, "actual_cost_usd": round(actual, 4)}
        return answered


    @staticmethod
    def _embed_queue(classifier: CatalogClassifier, client: Any, repo: Any, stats: CatalogStats) -> None:
        """Vetor so das descricoes da fila que ainda nao tem resposta. Nao usa
        `CatalogClassifier._embed_descriptions`, que refaz o vetor de TODA descricao cujo
        modelo de vetores tem outro nome (as respondidas pelo OpenRouter em 2026-11-28)."""
        missing = repo.catalog_queue_to_embed(classifier.embedding_model)
        for start in range(0, len(missing), classifier.embed_batch):
            chunk = missing[start : start + classifier.embed_batch]
            vectors = classifier._embed(client, [classifier.query_text(row[1]) for row in chunk], stats)
            repo.upsert_catalog_matches(
                [
                    {"descricao_norm": row[0], "descricao": row[1], "embedding": v, "embedding_model": classifier.embedding_model}
                    for row, v in zip(chunk, vectors)
                ]
            )
            repo.commit()
            stats.description_vectors += len(chunk)


def _stable(row: dict[str, Any]) -> str:
    return hashlib.md5(row["descricao_norm"].encode()).hexdigest()
