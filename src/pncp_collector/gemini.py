"""Cliente do Gemini para ler um PDF e devolver JSON (fase 6).

POST https://generativelanguage.googleapis.com/v1beta/interactions
    {"model": ..., "store": false,
     "input": [{"type": "document", "data": <base64>, "mime_type": "application/pdf"},
               {"type": "text", "text": <instrucao>}],
     "response_format": {"type": "text", "mime_type": "application/json", "schema": {...}},
     "generation_config": {"thinking_level": "minimal", "max_output_tokens": ...}}
->  {"status": ..., "steps": [... {"content": [{"type": "text", "text": ...}]}],
     "usage": {"total_input_tokens", "total_output_tokens", "total_thought_tokens"}}

O formato do pedido vem da documentacao oficial lida em 2026-11-19
(aistudio.google.com/docs/document-processing, /structured-output, /thinking). O
formato da RESPOSTA nao esta inteiro la: por isso a leitura e tolerante e a resposta
inteira vai em `raw`. Exercitado contra a API real em 2026-11-21 (avulsa e lote).
Tudo que fala com o Gemini fica neste arquivo. O modo de lote, que cobra metade, usa
a API `generateContent` (metodos `batch_*` mais abaixo).

Cada pagina do PDF custa um numero fixo de tokens (~560 na resolucao padrao dos
Gemini 3 e 4, 258 nos 2.5); o texto embutido nao e cobrado a parte.

Thread-safe: `httpx.Client` pode ser compartilhado entre as threads.
"""

from __future__ import annotations

import base64
import json
import logging
import random
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

INTERACTIONS_PATH = "/v1beta/interactions"
API_REVISION = "2026-05-20"
RETRY_STATUSES = {408, 409, 425, 429, 500, 502, 503, 504, 524, 529}
# Limite de arquivo do Gemini e 50 MB; o envio aqui e inline (base64 no corpo, +33%).
# Acima disto o caminho e a Files API, que este cliente ainda nao usa.
MAX_INLINE_BYTES = 18 * 1024 * 1024


class GeminiError(RuntimeError):
    """Falha definitiva numa chamada (apos as tentativas)."""

    def __init__(self, status_code: int | None, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class GeminiResult:
    text: str
    model: str
    status: str | None
    input_tokens: int
    output_tokens: int
    thought_tokens: int
    raw: dict[str, Any]


def _output_text(data: dict[str, Any]) -> str:
    """Texto gerado: os blocos `text` dos passos do modelo, na ordem. Pensamento fica de fora."""
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    parts: list[str] = []
    for step in data.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") in ("thought", "user_input"):
            continue
        for block in step.get("content") or []:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                if block.get("type") in (None, "text"):
                    parts.append(block["text"])
    return "".join(parts)


def _int(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) else 0


@dataclass
class BatchState:
    name: str
    state: str
    done: bool
    responses_file: str | None
    error: str | None
    raw: dict[str, Any]

    @property
    def succeeded(self) -> bool:
        return self.done and self.error is None and self.responses_file is not None

    @property
    def input_file(self) -> str | None:
        """`files/...` do JSONL de pedidos que este lote le."""
        meta = self.raw.get("metadata") or {}
        return ((meta.get("inputConfig") or {}).get("fileName")) or None


def generate_result(data: dict[str, Any], model: str) -> GeminiResult:
    """Resposta no formato `generateContent` (usado pelo lote) -> GeminiResult.
    `status` leva o `finishReason` (STOP, MAX_TOKENS, RECITATION...)."""
    candidate = (data.get("candidates") or [{}])[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))
    usage = data.get("usageMetadata") or {}
    return GeminiResult(
        text=text,
        model=data.get("modelVersion") or model,
        status=candidate.get("finishReason"),
        input_tokens=_int(usage.get("promptTokenCount")),
        output_tokens=_int(usage.get("candidatesTokenCount")),
        thought_tokens=_int(usage.get("thoughtsTokenCount")),
        raw=data,
    )


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://generativelanguage.googleapis.com",
        model: str = "gemini-3.5-flash-lite",
        resolution: str | None = None,
        thinking_level: str | None = "minimal",
        max_output_tokens: int | None = 16000,
        timeout: float = 300.0,
        max_retries: int = 5,
        max_backoff: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise GeminiError(None, "PNCP_GEMINI_API_KEY nao configurada")
        self.model = model
        self.resolution = resolution
        self.thinking_level = thinking_level
        self.max_output_tokens = max_output_tokens
        self.max_retries = max_retries
        self.max_backoff = max_backoff
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
                "Api-Revision": API_REVISION,
            },
        )

    def __enter__(self) -> GeminiClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.close()

    def build_body(
        self, pdf: bytes | None, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None
    ) -> dict[str, Any]:
        """`pdf` None = pedido so de texto (o documento vai dentro de `prompt`)."""
        parts: list[dict[str, Any]] = []
        if pdf is not None:
            document: dict[str, Any] = {
                "type": "document",
                "data": base64.b64encode(pdf).decode("ascii"),
                "mime_type": "application/pdf",
            }
            if self.resolution:
                document["resolution"] = self.resolution
            parts.append(document)
        body: dict[str, Any] = {
            "model": self.model,
            "store": False,
            "input": [*parts, {"type": "text", "text": prompt}],
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
        }
        generation: dict[str, Any] = {}
        if self.thinking_level:
            generation["thinking_level"] = self.thinking_level
        cap = max_output_tokens or self.max_output_tokens
        if cap:
            generation["max_output_tokens"] = cap
        if generation:
            body["generation_config"] = generation
        return body

    def read_pdf(
        self, pdf: bytes, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None
    ) -> GeminiResult:
        if len(pdf) > MAX_INLINE_BYTES:
            raise GeminiError(None, f"arquivo de {len(pdf)} bytes passa do limite do envio inline")
        return self._interact(self.build_body(pdf, prompt, schema, max_output_tokens))

    def read_text(self, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None) -> GeminiResult:
        """O mesmo de `read_pdf` sem anexo: o documento vai como texto dentro do pedido."""
        return self._interact(self.build_body(None, prompt, schema, max_output_tokens))

    def _interact(self, body: dict[str, Any]) -> GeminiResult:
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self._client.post(INTERACTIONS_PATH, json=body)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise GeminiError(None, f"{type(exc).__name__}: {exc}") from exc
                self._sleep(attempt)
                continue
            if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                self._sleep(attempt)
                continue
            if response.status_code >= 400:
                raise GeminiError(response.status_code, response.text[:500])
            try:
                data = response.json()
            except ValueError as exc:
                raise GeminiError(response.status_code, "resposta nao e JSON") from exc
            usage = data.get("usage") or {}
            return GeminiResult(
                text=_output_text(data),
                model=data.get("model") or self.model,
                status=data.get("status"),
                input_tokens=_int(usage.get("total_input_tokens")),
                output_tokens=_int(usage.get("total_output_tokens")),
                thought_tokens=_int(usage.get("total_thought_tokens")),
                raw=data,
            )

    # --- modo de lote (metade do preco) ------------------------------------------
    #
    # O lote so existe na API `generateContent`, com outro formato de pedido e de
    # resposta. Fluxo: um JSONL com uma linha {"key", "request"} por arquivo -> upload
    # pela Files API -> `batchGenerateContent` -> consulta do lote ate terminar ->
    # download do JSONL de respostas. Conferido contra a API real em 2026-11-21: mesmos
    # tokens e mesmos itens da chamada avulsa.

    def batch_request(
        self, pdf: bytes, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None
    ) -> dict[str, Any]:
        """Pedido de um arquivo, no formato `generateContent` (uma linha do JSONL)."""
        inline: dict[str, Any] = {
            "inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf).decode("ascii")}
        }
        if self.resolution:
            inline["mediaResolution"] = {"level": f"MEDIA_RESOLUTION_{self.resolution.upper()}"}
        generation: dict[str, Any] = {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        }
        cap = max_output_tokens or self.max_output_tokens
        if cap:
            generation["maxOutputTokens"] = cap
        if self.thinking_level:
            generation["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        return {"contents": [{"parts": [inline, {"text": prompt}]}], "generationConfig": generation}

    def embed_texts(self, texts: Sequence[str], model: str, dims: int) -> tuple[list[list[float]], int]:
        """Vetores de ate 100 textos numa chamada (limite da API). Devolve (vetores, tokens)."""
        body = {
            "requests": [
                {"model": f"models/{model}", "content": {"parts": [{"text": t}]}, "output_dimensionality": dims}
                for t in texts
            ]
        }
        data = self._send("POST", f"/v1beta/models/{model}:batchEmbedContents", json=body).json()
        vectors = [e.get("values") or [] for e in data.get("embeddings") or []]
        if len(vectors) != len(texts) or any(len(v) != dims for v in vectors):
            raise GeminiError(None, f"vetores devolvidos: {len(vectors)} de {len(texts)}")
        return vectors, _int((data.get("usageMetadata") or {}).get("promptTokenCount"))

    def batch_text_request(
        self, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None
    ) -> dict[str, Any]:
        """Pedido so de texto (sem PDF) para o lote, no formato `generateContent`."""
        generation: dict[str, Any] = {"responseMimeType": "application/json", "responseJsonSchema": schema}
        cap = max_output_tokens or self.max_output_tokens
        if cap:
            generation["maxOutputTokens"] = cap
        if self.thinking_level:
            generation["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        return {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": generation}

    def _send(self, method: str, url: str, *, retry: bool = True, **kwargs: Any) -> httpx.Response:
        tries = self.max_retries if retry else 1
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self._client.request(method, url, **kwargs)
            except httpx.TransportError as exc:
                if attempt >= tries:
                    raise GeminiError(None, f"{type(exc).__name__}: {exc}") from exc
                self._sleep(attempt)
                continue
            if response.status_code in RETRY_STATUSES and attempt < tries:
                self._sleep(attempt)
                continue
            if response.status_code >= 400:
                raise GeminiError(response.status_code, response.text[:500])
            return response

    def batch_file_request(
        self, file_uri: str, prompt: str, schema: dict[str, Any], max_output_tokens: int | None = None
    ) -> dict[str, Any]:
        """Pedido de um PDF que ja esta na Files API (`upload_file`), no formato
        `generateContent`: e o caminho do arquivo que nao cabe no envio inline."""
        request = self.batch_text_request(prompt, schema, max_output_tokens)
        reference: dict[str, Any] = {"file_data": {"mime_type": "application/pdf", "file_uri": file_uri}}
        if self.resolution:
            reference["mediaResolution"] = {"level": f"MEDIA_RESOLUTION_{self.resolution.upper()}"}
        request["contents"][0]["parts"].insert(0, reference)
        return request

    def generate(self, request: dict[str, Any]) -> GeminiResult:
        """Um pedido no formato do lote (`batch_request` e afins), respondido na hora e a
        preco cheio. Serve para conferir um formato de pedido antes de montar um lote."""
        data = self._send("POST", f"/v1beta/models/{self.model}:generateContent", json=request).json()
        return generate_result(data, self.model)

    def upload_file(self, data: bytes, mime_type: str, display_name: str) -> tuple[str, str]:
        """Sobe um arquivo pela Files API. Devolve (`files/...`, URI para `file_data`).
        O Google guarda o arquivo por 48 horas; o limite de um PDF e 50 MB."""
        return self._upload(data, display_name, mime_type)

    def upload_jsonl(self, path: Path, display_name: str) -> str:
        """Sobe o JSONL de pedidos pela Files API (upload retomavel). Devolve `files/...`.

        Se o envio cai no meio, a sessao de upload do Google morre junto ("Upload has
        already been terminated"): a nova tentativa abre outra sessao, do comeco."""
        return self._upload(path.read_bytes(), display_name, "application/jsonl")[0]

    def _upload(self, data: bytes, display_name: str, mime_type: str) -> tuple[str, str]:
        attempt = 0
        while True:
            attempt += 1
            try:
                return self._upload_once(data, display_name, mime_type)
            except GeminiError as exc:
                if attempt >= self.max_retries or exc.status_code in (401, 403, 429):
                    raise
                self._sleep(attempt)

    def _upload_once(self, data: bytes, display_name: str, mime_type: str = "application/jsonl") -> tuple[str, str]:
        size = len(data)
        start = self._send(
            "POST",
            "/upload/v1beta/files",
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": mime_type,
            },
            json={"file": {"display_name": display_name}},
        )
        upload_url = start.headers.get("x-goog-upload-url")
        if not upload_url:
            raise GeminiError(start.status_code, "upload sem x-goog-upload-url")
        done = self._send(
            "POST",
            upload_url,
            retry=False,  # repetir na mesma sessao nao funciona; quem repete e upload_jsonl
            headers={
                "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize",
                "Content-Length": str(size),
                "Content-Type": mime_type,
            },
            content=data,
        )
        uploaded = done.json().get("file") or {}
        name = uploaded.get("name")
        if not name:
            raise GeminiError(done.status_code, f"upload sem nome de arquivo: {done.text[:300]}")
        return name, uploaded.get("uri") or f"{str(self._client.base_url).rstrip('/')}/v1beta/{name}"

    def create_batch(self, file_name: str, display_name: str) -> str:
        """Cria o lote a partir do JSONL enviado. Devolve `batches/...`. NAO e idempotente."""
        response = self._send(
            "POST",
            f"/v1beta/models/{self.model}:batchGenerateContent",
            json={"batch": {"display_name": display_name, "input_config": {"file_name": file_name}}},
        )
        name = response.json().get("name")
        if not name:
            raise GeminiError(response.status_code, f"lote sem nome: {response.text[:300]}")
        return name

    def list_files(self) -> Iterator[dict[str, Any]]:
        """Arquivos guardados na Files API do projeto (o limite e de 20 GB)."""
        token: str | None = None
        while True:
            params: dict[str, Any] = {"pageSize": 100}
            if token:
                params["pageToken"] = token
            data = self._send("GET", "/v1beta/files", params=params).json()
            yield from data.get("files") or []
            token = data.get("nextPageToken")
            if not token:
                return

    def delete_file(self, name: str) -> None:
        self._send("DELETE", f"/v1beta/{name}")

    def get_batch(self, name: str) -> BatchState:
        data = self._send("GET", f"/v1beta/{name}").json()
        meta = data.get("metadata") or {}
        result = data.get("response") or {}
        return BatchState(
            name=name,
            state=str(meta.get("state") or data.get("state") or ""),
            done=bool(data.get("done")),
            responses_file=result.get("responsesFile") or (result.get("output") or {}).get("responsesFile"),
            error=json.dumps(data["error"], ensure_ascii=False)[:500] if data.get("error") else None,
            raw=data,
        )

    def batch_results(self, responses_file: str) -> Iterator[tuple[str, GeminiResult | None, str | None]]:
        """Linhas do JSONL de respostas: (key, resultado, erro). Um dos dois vem None."""
        response = self._send("GET", f"/download/v1beta/{responses_file}:download", params={"alt": "media"})
        for line in response.text.splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            key = str(record.get("key") or (record.get("metadata") or {}).get("key") or "")
            answer = record.get("response")
            if not isinstance(answer, dict):
                yield key, None, json.dumps(record.get("error") or record, ensure_ascii=False)[:500]
                continue
            yield key, generate_result(answer, self.model), None

    def _sleep(self, attempt: int) -> None:
        delay = min(self.max_backoff, 2.0**attempt) * (0.5 + random.random() / 2)
        logger.warning("gemini: tentativa %s falhou; nova em %.1fs", attempt, delay)
        time.sleep(delay)
