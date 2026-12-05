"""TEMPORARIO (2026-11-28): a fase 8 pelo OpenRouter, enquanto a conta do Gemini esta sem credito.

A versao de producao e `catalog.CatalogClassifier` (Gemini, em lote). Esta variante
reaproveita tudo dela (fila, candidatos, pedido, conferencia da resposta, tabelas) e troca
so por onde as chamadas passam: os vetores sao do mesmo gemini-embedding-2, pedido pelo
OpenRouter, e a escolha vem de um modelo do OpenRouter (que devolve o custo em cada
resposta). Duas formas de pedir a escolha: em lote, pela metade do preco e com resposta
em ate 24 h (`batch=True`, o mesmo fluxo de enviar e esperar da versao do Gemini), ou em
chamadas diretas e simultaneas.

Modelos escolhidos no piloto de 2026-11-28, em 300 descricoes. Vetores: bge-m3 e
qwen3-embedding-8b acharam bem menos classes certas que o gemini-embedding-2 ("veiculo
tipo sedan" trazia pecas de motor). Escolha: o gpt-6-luna concordou com o gpt-6.1-terra
em 85% das classes; o gpt-oss-120b, em 69%, e errava com confianca alta; o ling-3.0-flash
teve a resposta cortada em 3 de cada 4 pedidos.

Os vetores dos dois provedores nao se misturam: cada linha guarda o modelo do seu vetor
(`embedding_model`), e trocar de provedor recalcula. Quando a carga pelo Gemini voltar,
apagam-se este arquivo, `openrouter.py` e a acao `catalogo-openrouter` do script da fatia.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any

from .catalog import CatalogClassifier, CatalogStats, _result_detail, account, choice_fields
from .catalog_rules import CATALOG_SCHEMA
from .config import Settings
from .files import _no_nul
from .models import ExtractionStatus
from .openrouter import OpenRouterClient, OpenRouterError

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "google/gemini-embedding-2"
MODEL = "openai/gpt-6-luna"
CONCURRENCY = 16
OUTPUT_TOKENS = 1000  # tres campos curtos, com folga para modelo que raciocina
#: No lote o OpenRouter confere o saldo contra a estimativa, que conta este teto inteiro
#: como saida de cada pedido: teto alto faz o lote ser recusado por saldo.
BATCH_OUTPUT_TOKENS = 400
BATCH_FINAL = ("completed", "failed", "expired", "cancelled")


class OpenRouterCatalogClassifier(CatalogClassifier):
    embed_batch = 100

    def __init__(self, *args: Any, model: str = MODEL, batch: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._model = model
        self._batch = batch
        self._stats: CatalogStats | None = None

    @staticmethod
    def _default_client(config: Settings) -> OpenRouterClient:
        return OpenRouterClient(config.openrouter_api_key or "", base_url=config.openrouter_base_url)

    @property
    def embedding_model(self) -> str:
        return EMBEDDING_MODEL

    @property
    def model(self) -> str:
        return self._model

    def _embed_texts(self, client: Any, texts: Sequence[str]) -> tuple[list[list[float]], int, float]:
        return client.embed_texts(texts, self.embedding_model, self.config.catalog_embedding_dims)

    def _progress_detail(self) -> str:
        if self._batch:
            return super()._progress_detail()
        return _result_detail(self._stats) if self._stats else ""

    # --- escolha em lote: so o envio e a coleta mudam em relacao ao Gemini ---

    def _send(self, client: Any, repo: Any, batch: Sequence[tuple[Any, dict[str, Any], str]], stats: CatalogStats) -> None:
        requests = [
            (str(n), client.chat_body(self.model, prompt, CATALOG_SCHEMA, BATCH_OUTPUT_TOKENS))
            for n, (_, _, prompt) in enumerate(batch)
        ]
        name = client.create_batch(self.model, requests)
        repo.upsert_catalog_matches(
            [
                {
                    "descricao_norm": row[0],
                    "descricao": row[1],
                    "candidates": candidates | {"key": str(n)},
                    "status": ExtractionStatus.ENVIADO,
                    "error": None,
                    "attempts": row[4] + 1,
                    "batch_name": name,
                }
                for n, (row, candidates, _) in enumerate(batch)
            ]
        )
        repo.commit()
        stats.requests += len(batch)

    def _collect(self, client: Any, repo: Any, name: str, rows: dict[str, dict[str, Any]], stats: CatalogStats) -> None:
        state = client.get_batch(name)
        if state.get("status") not in BATCH_FINAL:
            return
        by_key = {row["candidates"]["key"]: (norm, row) for norm, row in rows.items()}
        class_names = repo.catalog_class_names()
        records: list[dict[str, Any]] = []
        missing = "sem resposta no lote"
        if state["status"] == "completed":
            for line in client.batch_results(name):
                found = by_key.pop(str(line.get("custom_id")), None)
                if found is None:
                    continue
                norm, row = found
                record: dict[str, Any] = {"descricao_norm": norm, "descricao": row["descricao"]}
                body = (line.get("response") or {}).get("body")
                if not isinstance(body, dict) or line.get("error"):
                    error = json.dumps(line.get("error") or line.get("response"), ensure_ascii=False)
                    records.append(record | {"status": ExtractionStatus.ERRO, "error": error[:500]})
                    continue
                records.append(self._result_fields(record, client.parse_chat(body), row["candidates"], class_names))
        else:
            missing = f"lote {state['status']}: {json.dumps(state.get('error'), ensure_ascii=False)}"[:500]
        records.extend(
            {"descricao_norm": norm, "descricao": row["descricao"], "status": ExtractionStatus.ERRO, "error": missing}
            for norm, row in by_key.values()
        )
        # Se as respostas do lote nao trazem o custo de cada pedido, rateia o do lote pelos tokens.
        total = float((state.get("usage") or {}).get("cost") or 0.0)
        if total and not any(r.get("cost_usd") for r in records):
            tokens = sum((r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in records) or 1
            for r in records:
                share = ((r.get("input_tokens") or 0) + (r.get("output_tokens") or 0)) / tokens
                r["cost_usd"] = Decimal(f"{total * share:.6f}") if "input_tokens" in r else None
        for record in records:
            account(record, stats)
        for start in range(0, len(records), 500):
            repo.upsert_catalog_matches(records[start : start + 500])
            repo.commit()
        try:
            client.delete_batch(name)
        except OpenRouterError as exc:
            logger.warning("nao apagou o lote %s: %s", name, exc)

    # --- escolha em chamadas diretas ---

    def _classify(
        self, client: Any, repo: Any, stats: CatalogStats, progress: Any, sleep: Callable[[float], None]
    ) -> None:
        if self._batch:
            super()._classify(client, repo, stats, progress, sleep)
            return
        self._stats = stats
        class_names = repo.catalog_class_names()
        try:
            for jobs in self._requests(repo, progress, "Classificacao no catalogo"):
                records = self._map(lambda job: self._ask(client, job, class_names), jobs, CONCURRENCY)
                stats.requests += len(records)
                for record in records:
                    account(record, stats)
                repo.upsert_catalog_matches(records)
                repo.commit()
        except KeyboardInterrupt:
            client.stop()
            raise

    def _ask(
        self, client: Any, job: tuple[Any, dict[str, Any], str], class_names: dict[tuple[str, int], str]
    ) -> dict[str, Any]:
        row, candidates, prompt = job
        record: dict[str, Any] = {
            "descricao_norm": row[0],
            "descricao": row[1],
            "candidates": candidates,
            "attempts": row[4] + 1,
        }
        try:
            result = client.chat_json(self.model, prompt, CATALOG_SCHEMA, OUTPUT_TOKENS)
        except OpenRouterError as exc:
            if exc.status_code in (401, 402, 403):  # chave ou credito: nao adianta seguir
                raise
            return record | {"status": ExtractionStatus.ERRO, "error": f"{type(exc).__name__}: {exc}"[:500]}
        return self._result_fields(record, result, candidates, class_names)

    @staticmethod
    def _result_fields(
        record: dict[str, Any], result: Any, candidates: dict[str, Any], class_names: dict[tuple[str, int], str]
    ) -> dict[str, Any]:
        record = record | {
            "model": result.model,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost_usd": Decimal(f"{result.cost_usd:.6f}") if result.cost_usd else None,
            "raw": _no_nul(result.raw),
        }
        try:
            return record | choice_fields(result.text, candidates, class_names)
        except ValueError as exc:
            return record | {"status": ExtractionStatus.ERRO, "error": f"{exc} [{result.status}]"[:500]}
