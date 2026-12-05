"""TEMPORARIO, junto com `catalog_openrouter.py`: cliente do OpenRouter para vetores e
para respostas em JSON (API compativel com a da OpenAI).

A triagem e a rotulagem usam outro endpoint do mesmo provedor, o de decisoes
(`decisions.py`), que nao e temporario. O custo vem na propria resposta (`usage.cost`),
entao nao ha tabela de precos aqui.
"""

from __future__ import annotations

import logging
import random
import threading
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

RETRY_STATUSES = {408, 409, 425, 429, 500, 502, 503, 504, 524, 529}


class OpenRouterError(RuntimeError):
    def __init__(self, status_code: int | None, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ChatResult:
    text: str
    model: str | None
    status: str | None  # finish_reason: stop, length...
    input_tokens: int
    output_tokens: int  # inclui os de raciocinio
    cost_usd: float
    raw: dict[str, Any]


class OpenRouterClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://openrouter.ai",
        timeout: float = 120.0,
        max_retries: int = 5,
        max_backoff: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise OpenRouterError(None, "PNCP_OPENROUTER_API_KEY nao definida")
        self.max_retries = max_retries
        self.max_backoff = max_backoff
        self._stop = threading.Event()
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Title": "pncp-collector catalogo",
            },
        )

    def __enter__(self) -> OpenRouterClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def stop(self) -> None:
        self._stop.set()

    def close(self) -> None:
        self._stop.set()
        self._client.close()

    def embed_texts(
        self, texts: Sequence[str], model: str, dimensions: int | None = None
    ) -> tuple[list[list[float]], int, float]:
        """Vetores dos textos, na ordem. Devolve (vetores, tokens, custo em US$)."""
        body: dict[str, Any] = {"model": model, "input": list(texts)}
        if dimensions:
            body["dimensions"] = dimensions
        data = self._post("/api/v1/embeddings", body)
        rows = sorted(data.get("data") or [], key=lambda row: row.get("index", 0))
        vectors = [row.get("embedding") or [] for row in rows]
        if len(vectors) != len(texts) or not all(vectors):
            raise OpenRouterError(None, f"vetores devolvidos: {len(vectors)} de {len(texts)}")
        usage = data.get("usage") or {}
        return vectors, int(usage.get("prompt_tokens") or 0), float(usage.get("cost") or 0.0)

    @staticmethod
    def chat_body(model: str, prompt: str, schema: dict[str, Any], max_tokens: int = 1000) -> dict[str, Any]:
        """Pedido de uma resposta em JSON no formato de `schema`. Raciocinio no minimo: a
        tarefa e escolher entre candidatos, e o raciocinio e cobrado como saida."""
        return {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "resposta", "strict": True, "schema": schema | {"additionalProperties": False}},
            },
            "reasoning": {"effort": "minimal"},
        }

    @staticmethod
    def parse_chat(data: dict[str, Any]) -> ChatResult:
        choice = (data.get("choices") or [{}])[0]
        usage = data.get("usage") or {}
        return ChatResult(
            text=str((choice.get("message") or {}).get("content") or ""),
            model=data.get("model"),
            status=choice.get("finish_reason"),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            cost_usd=float(usage.get("cost") or 0.0),
            raw=data,
        )

    def chat_json(self, model: str, prompt: str, schema: dict[str, Any], max_tokens: int = 1000) -> ChatResult:
        return self.parse_chat(self._post("/api/v1/chat/completions", self.chat_body(model, prompt, schema, max_tokens)))

    # --- lote (metade do preco, resposta em ate 24 h) -----------------------------
    #
    # POST /api/v1/batches com um modelo, um endpoint e a lista de pedidos; consulta por
    # GET /api/v1/batches/{id} ate o estado final; resultados em paginas. Cada resposta
    # tem o mesmo formato da chamada direta.

    def create_batch(self, model: str, requests: Sequence[tuple[str, dict[str, Any]]]) -> str:
        """Envia um lote de pedidos de chat: [(custom_id, corpo)]. Devolve o id do lote."""
        body = {  # `requests` tem de vir por ultimo: o OpenRouter le o corpo em fluxo
            "endpoint": "/v1/chat/completions",
            "model": model,
            "requests": [{"custom_id": custom_id, "body": request} for custom_id, request in requests],
        }
        batch_id = self._post("/api/v1/batches", body, ok=(200, 202)).get("id")
        if not batch_id:
            raise OpenRouterError(None, "lote sem id")
        return str(batch_id)

    def get_batch(self, batch_id: str) -> dict[str, Any]:
        """Estado do lote: status (validating, in_progress, completed, failed, expired,
        cancelled), usage e error. Logo depois do envio o lote ainda nao aparece (404, e
        tambem falta na listagem): conta como em andamento."""
        response = self._client.get(f"/api/v1/batches/{batch_id}")
        if response.status_code == 404:
            return {"id": batch_id, "status": "validating"}
        if response.status_code != 200:
            raise OpenRouterError(response.status_code, response.text[:300])
        data = response.json()
        data.pop("results", None)  # os resultados sao lidos em paginas, por `batch_results`
        return data

    def batch_results(self, batch_id: str) -> Iterator[dict[str, Any]]:
        """Linhas de resultado do lote: {custom_id, response: {status_code, body}, error}."""
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"limit": 500}
            if cursor:
                params["cursor"] = cursor
            response = self._client.get(f"/api/v1/batches/{batch_id}/results", params=params)
            if response.status_code != 200:
                raise OpenRouterError(response.status_code, response.text[:300])
            page = response.json()
            yield from page.get("data") or []
            cursor = page.get("next_cursor")
            if not page.get("has_more") or not cursor:
                return

    def delete_batch(self, batch_id: str) -> None:
        response = self._client.delete(f"/api/v1/batches/{batch_id}")
        if response.status_code >= 400:
            raise OpenRouterError(response.status_code, response.text[:300])

    def _post(self, path: str, body: dict[str, Any], ok: tuple[int, ...] = (200,)) -> dict[str, Any]:
        last: tuple[int | None, str] = (None, "sem tentativa")
        for attempt in range(self.max_retries):
            if self._stop.is_set():
                raise OpenRouterError(None, "interrompido")
            try:
                response = self._client.post(path, json=body)
            except httpx.TransportError as exc:
                last = (None, f"{type(exc).__name__}: {exc}")
                self._backoff(attempt, last[1])
                continue
            if response.status_code in ok:
                data = response.json()
                error = data.get("error") if isinstance(data, dict) else None
                if not error:
                    return data
                # o OpenRouter devolve 200 com `error` quando o provedor do modelo falha
                last = (int(error.get("code") or 0) or None, str(error.get("message"))[:300])
                if last[0] in RETRY_STATUSES or last[0] is None:
                    self._backoff(attempt, last[1])
                    continue
                raise OpenRouterError(*last)
            last = (response.status_code, response.text[:300])
            if response.status_code in RETRY_STATUSES:
                self._backoff(attempt, f"HTTP {last[0]}: {last[1]}")
                continue
            raise OpenRouterError(*last)  # 400/401/402/403: repetir nao ajuda
        raise OpenRouterError(last[0], f"esgotadas {self.max_retries} tentativas; ultima: {last[1]}")

    def _backoff(self, attempt: int, reason: str) -> None:
        wait = min(2**attempt + random.uniform(0, 1), self.max_backoff)
        logger.warning("openrouter: %s; nova tentativa em %.1fs", reason, wait)
        self._stop.wait(wait)
