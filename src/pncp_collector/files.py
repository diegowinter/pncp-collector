"""Fase 6: baixar os arquivos das atas e contratos e extrair os itens com o LLM.

Dois passos independentes e retomaveis, cada um com seu comando:

    baixar-arquivos   baixa do PNCP os arquivos que `file_rules` manda ler e grava em
                      PNCP_FILES_DIR/<storage_key>; o banco guarda so a chave relativa
    extrair-itens     manda cada PDF baixado ao Gemini e grava a lista de itens em
                      `file_extractions`

As regras (quais arquivos, onde guardar, o que pedir) estao em file_rules; aqui so
se executa e se persiste. O desenho espelha item_labeling.py: mesma injecao de
repositorio e cliente, mesmo teto de gasto.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from rich.console import Console
from rich.table import Table

from .config import Settings, settings as default_settings
from .db import DetailRepository, FileRow, build_engine, build_session_factory, create_schema
from .file_rules import (
    EXTRACTION_PROMPT,
    EXTRACTION_SCHEMA,
    DownloadStats,
    ExtractionStats,
    detect_extension,
    extraction_cost_usd,
    output_cap,
    parse_extraction,
    storage_key,
)
from .gemini import MAX_INLINE_BYTES, GeminiClient, GeminiError, GeminiResult
from .models import DownloadStatus, ExtractionStatus
from .pipeline import make_progress

logger = logging.getLogger(__name__)

DOWNLOAD_DATASET = "arquivos_download"
EXTRACTION_DATASET = "arquivos_extracao"
BATCH_SIZE = 50
RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504}
DOWNLOAD_TRIES = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _chunks(items: Sequence[Any], size: int) -> Iterator[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _no_nul(value: Any) -> Any:
    """Tira o caractere NUL de tudo que vai para o banco: o modelo as vezes o devolve
    (PDF com texto sujo) e o Postgres recusa em TEXT e JSONB."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_no_nul(v) for v in value]
    if isinstance(value, dict):
        return {k: _no_nul(v) for k, v in value.items()}
    return value


def local_path(config: Settings, key: str) -> Path:
    """Caminho local de uma `storage_key`. Trocar por um bucket e trocar esta funcao."""
    return Path(config.files_dir).joinpath(*key.split("/"))


@dataclass
class Fetched:
    content: bytes
    content_type: str | None = None
    disposition: str | None = None


class FileFetcher:
    """GET do arquivo no PNCP, com poucas tentativas em erro passageiro."""

    def __init__(self, config: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(timeout=max(config.timeout, 120.0), transport=transport)

    def __enter__(self) -> FileFetcher:
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.close()

    def __call__(self, url: str) -> Fetched:
        for attempt in range(1, DOWNLOAD_TRIES + 1):
            try:
                response = self._client.get(url, follow_redirects=True)
            except httpx.TransportError:
                if attempt == DOWNLOAD_TRIES:
                    raise
                time.sleep(2.0 * attempt)
                continue
            if response.status_code in RETRY_STATUSES and attempt < DOWNLOAD_TRIES:
                time.sleep(2.0 * attempt)
                continue
            response.raise_for_status()
            if not response.content:
                raise ValueError("arquivo vazio")
            return Fetched(
                response.content,
                response.headers.get("content-type"),
                response.headers.get("content-disposition"),
            )
        raise RuntimeError("inalcancavel")


class _Stage:
    """O que os dois passos tem em comum: configuracao e repositorio injetavel."""

    def __init__(
        self,
        config: Settings | None = None,
        console: Console | None = None,
        repository_factory: Callable[[], AbstractContextManager[Any]] | None = None,
        client_factory: Callable[[Settings], Any] | None = None,
    ) -> None:
        self.config = config or default_settings
        self.console = console or Console()
        self.repository_factory = repository_factory or self._default_repository
        self.client_factory = client_factory or self._default_client
        self._session_factory = None

    @contextmanager
    def _default_repository(self) -> Iterator[DetailRepository]:
        if self._session_factory is None:
            engine = build_engine(self.config)
            create_schema(engine)
            self._session_factory = build_session_factory(engine)
        with self._session_factory() as session:
            yield DetailRepository(session)

    @staticmethod
    def _default_client(config: Settings) -> Any:
        raise NotImplementedError

    def _map(self, fn: Callable[[Any], Any], items: Sequence[Any], workers: int) -> list[Any]:
        if workers <= 1 or len(items) <= 1:
            return [fn(item) for item in items]
        pool = ThreadPoolExecutor(max_workers=workers)
        try:
            results = list(pool.map(fn, items))
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        pool.shutdown()
        return results


# --- download -------------------------------------------------------------------


class FileDownloader(_Stage):
    @staticmethod
    def _default_client(config: Settings) -> FileFetcher:
        return FileFetcher(config)

    def run(
        self,
        min_interest: float,
        tipo: str | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
    ) -> DownloadStats:
        stats = DownloadStats()
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(DOWNLOAD_DATASET)
            rows = repo.select_files_to_download(
                min_interest,
                tipo=tipo,
                max_attempts=self.config.download_max_attempts,
                limit=limit,
                refresh=refresh,
                sample=sample,
            )
            stats.selected = len(rows)
            if rows:
                with self.client_factory(self.config) as fetch:
                    self._download(fetch, repo, rows, stats)
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def _download(self, fetch: Any, repo: Any, rows: Sequence[FileRow], stats: DownloadStats) -> None:
        with make_progress(self.console) as progress:
            task = progress.add_task("Arquivos (download)", total=len(rows), detail="")
            for chunk in _chunks(rows, BATCH_SIZE):
                updates = self._map(
                    lambda r: self._fetch_one(fetch, r), chunk, self.config.detail_concurrency
                )
                for update in updates:
                    if update["download_status"] == DownloadStatus.OK:
                        stats.downloaded += 1
                        stats.bytes += update["size_bytes"]
                        ext = update["file_ext"]
                        stats.by_ext[ext] = stats.by_ext.get(ext, 0) + 1
                    else:
                        stats.errors += 1
                repo.update_files(updates)
                repo.commit()
                progress.update(
                    task,
                    advance=len(chunk),
                    detail=f"{stats.bytes / 1e9:.2f} GB  erros {stats.errors}",
                )

    def _fetch_one(self, fetch: Any, row: FileRow) -> dict[str, Any]:
        update: dict[str, Any] = {
            "documento_tipo": row.documento_tipo,
            "documento_id": row.documento_id,
            "sequencial_documento": row.sequencial_documento,
            "download_attempts": row.download_attempts + 1,
        }
        try:
            fetched: Fetched = fetch(row.url)
            ext = detect_extension(fetched.content[:16], fetched.content_type, fetched.disposition)
            key = storage_key(row.documento_tipo, row.documento_id, row.sequencial_documento, ext)
            path = local_path(self.config, key)
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(path.name + ".part")
            partial.write_bytes(fetched.content)
            os.replace(partial, path)  # nunca deixa arquivo pela metade com o nome final
        except Exception as exc:  # um arquivo ruim nao derruba a execucao
            return update | {
                "download_status": DownloadStatus.ERRO,
                "download_error": f"{type(exc).__name__}: {exc}"[:500],
            }
        return update | {
            "download_status": DownloadStatus.OK,
            "download_error": None,
            "downloaded_at": _now(),
            "storage_key": key,
            "file_ext": ext,
            "content_type": (fetched.content_type or "")[:160] or None,
            "size_bytes": len(fetched.content),
            "sha256": hashlib.sha256(fetched.content).hexdigest(),
        }


def render_download_summary(console: Console, stats: DownloadStats) -> None:
    table = Table(title="Resumo - download de arquivos")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    table.add_row("Arquivos selecionados", str(stats.selected))
    table.add_row("Baixados", str(stats.downloaded))
    table.add_row("Erros", str(stats.errors))
    table.add_row("Tamanho", f"{stats.bytes / 1e6:,.1f} MB")
    for ext, count in sorted(stats.by_ext.items(), key=lambda kv: -kv[1]):
        table.add_row(f"    .{ext}", str(count))
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)


# --- extracao -------------------------------------------------------------------


class CostCapReached(RuntimeError):
    pass


def batch_key(row: FileRow) -> str:
    """Identifica o arquivo dentro do lote (volta igual na resposta)."""
    return f"{row.documento_tipo}|{row.documento_id}|{row.sequencial_documento}"


@dataclass
class BatchSubmitStats:
    model: str = ""
    selected: int = 0
    sent: int = 0
    errors: int = 0
    bytes: int = 0
    batches: list[str] = field(default_factory=list)
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "batch_submit": True,
            "selected": self.selected,
            "sent": self.sent,
            "errors": self.errors,
            "bytes": self.bytes,
            "batches": self.batches,
            "seconds": round(self.seconds, 1),
        }


class ItemExtractor(_Stage):
    @staticmethod
    def _default_client(config: Settings) -> GeminiClient:
        return GeminiClient(
            config.gemini_api_key or "",
            base_url=config.gemini_base_url,
            model=config.gemini_model,
            resolution=config.gemini_resolution,
            thinking_level=config.gemini_thinking_level,
            max_output_tokens=config.gemini_max_output_tokens,
        )

    def run(
        self,
        tipo: str | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
    ) -> ExtractionStats:
        stats = ExtractionStats(model=self.config.gemini_model)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(EXTRACTION_DATASET)
            rows = repo.select_files_to_extract(
                tipo=tipo,
                max_attempts=self.config.extraction_max_attempts,
                limit=limit,
                refresh=refresh,
                sample=sample,
            )
            stats.selected = len(rows)
            if rows:
                with self.client_factory(self.config) as client:
                    try:
                        self._extract(client, repo, rows, stats)
                    except CostCapReached:
                        stats.cost_cap_reached = True
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def _extract(self, client: Any, repo: Any, rows: Sequence[FileRow], stats: ExtractionStats) -> None:
        cap = self.config.extraction_max_cost_usd
        size = max(1, self.config.extraction_concurrency)
        with make_progress(self.console) as progress:
            task = progress.add_task("Arquivos (itens)", total=len(rows), detail="")
            for chunk in _chunks(rows, size):
                # O teto e conferido entre lotes: passa dele por no maximo um lote.
                if cap is not None and stats.cost_usd >= cap:
                    raise CostCapReached
                records = self._map(lambda r: self._extract_one(client, r), chunk, size)
                for record in records:
                    self._account(record, stats)
                repo.upsert_file_extractions(records)
                repo.commit()
                progress.update(
                    task,
                    advance=len(chunk),
                    detail=f"itens {stats.items}  US$ {stats.cost_usd:.2f}  erros {stats.errors}",
                )

    def _base_record(self, row: FileRow) -> dict[str, Any]:
        return {
            "documento_tipo": row.documento_tipo,
            "documento_id": row.documento_id,
            "sequencial_documento": row.sequencial_documento,
            "attempts": row.extraction_attempts + 1,
            "model": self.config.gemini_model,
            "extracted_at": _now(),
        }

    @staticmethod
    def _error_fields(exc: Exception) -> dict[str, Any]:
        return {
            "status": ExtractionStatus.ERRO,
            "error": f"{type(exc).__name__}: {exc}"[:500],
            "items": None,
            "item_count": None,
            "supplier_ni": None,
        }

    def _with_result(self, record: dict[str, Any], result: GeminiResult, *, batch: bool = False) -> dict[str, Any]:
        """Resposta do modelo -> campos da linha. A chamada foi paga mesmo quando a
        resposta nao serve: tokens e custo entram nos dois casos."""
        try:
            extraction = parse_extraction(result.text)
        except ValueError as exc:
            record |= self._error_fields(exc)
            if result.status and result.status not in ("STOP", "completed"):
                record["error"] = f"{record['error']} [{result.status}]"[:500]
        else:
            record |= {
                "status": ExtractionStatus.OK,
                "error": None,
                "items": extraction.itens,
                "item_count": len(extraction.itens),
                "supplier_ni": extraction.fornecedor,
            }
        cost = extraction_cost_usd(
            self.config.gemini_model,
            result.input_tokens,
            result.output_tokens,
            result.thought_tokens,
            batch=batch,
        )
        record |= {
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "thought_tokens": result.thought_tokens,
            "cost_usd": None if cost is None else Decimal(f"{cost:.6f}"),
            "raw": result.raw,
        }
        return {key: _no_nul(value) for key, value in record.items()}

    def _extract_one(self, client: Any, row: FileRow) -> dict[str, Any]:
        record = self._base_record(row)
        try:
            pdf = local_path(self.config, row.storage_key or "").read_bytes()
            cap = output_cap(self.config.gemini_max_output_tokens, row.extraction_attempts)
            result = client.read_pdf(pdf, EXTRACTION_PROMPT, EXTRACTION_SCHEMA, cap)
        except (GeminiError, OSError) as exc:
            return record | self._error_fields(exc)
        return self._with_result(record, result)

    # --- modo de lote (metade do preco, resposta em ate 24 h) -----------------------

    def submit_batches(
        self,
        tipo: str | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
    ) -> BatchSubmitStats:
        """Envia os PDFs pendentes em lotes do Gemini e marca cada arquivo como `enviado`.
        Nao espera a resposta: quem grava os itens e `collect_batches`."""
        stats = BatchSubmitStats(model=self.config.gemini_model)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(EXTRACTION_DATASET)
            rows = repo.select_files_to_extract(
                tipo=tipo,
                max_attempts=self.config.extraction_max_attempts,
                limit=limit,
                refresh=refresh,
                sample=sample,
            )
            stats.selected = len(rows)
            if rows:
                with self.client_factory(self.config) as client:
                    for chunk in self._batch_chunks(rows):
                        self._submit_one(client, repo, chunk, stats)
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def _batch_chunks(self, rows: Sequence[FileRow]) -> Iterator[list[FileRow]]:
        """Fatias que respeitam o maximo de arquivos e de bytes por lote. O tamanho vem
        do disco: o JSONL de um lote nao pode passar de 2 GB."""
        chunk: list[FileRow] = []
        size = 0
        for row in rows:
            try:
                weight = local_path(self.config, row.storage_key or "").stat().st_size
            except OSError:
                weight = 0
            full = len(chunk) >= self.config.extraction_batch_max_files
            if chunk and (full or size + weight > self.config.extraction_batch_max_bytes):
                yield chunk
                chunk, size = [], 0
            chunk.append(row)
            size += weight
        if chunk:
            yield chunk

    def _submit_one(self, client: Any, repo: Any, rows: Sequence[FileRow], stats: BatchSubmitStats) -> None:
        folder = Path(self.config.files_dir) / "_lotes"
        folder.mkdir(parents=True, exist_ok=True)
        jsonl = folder / f"pedidos-{_now():%Y%m%dT%H%M%S%f}.jsonl"
        sent: list[FileRow] = []
        failed: list[dict[str, Any]] = []
        try:
            with jsonl.open("w", encoding="utf-8") as fh:
                for row in rows:
                    try:
                        pdf = local_path(self.config, row.storage_key or "").read_bytes()
                        if len(pdf) > MAX_INLINE_BYTES:
                            raise GeminiError(None, f"arquivo de {len(pdf)} bytes passa do limite do envio inline")
                    except (GeminiError, OSError) as exc:
                        failed.append(self._base_record(row) | self._error_fields(exc))
                        continue
                    cap = output_cap(self.config.gemini_max_output_tokens, row.extraction_attempts)
                    request = client.batch_request(pdf, EXTRACTION_PROMPT, EXTRACTION_SCHEMA, cap)
                    fh.write(json.dumps({"key": batch_key(row), "request": request}) + "\n")
                    sent.append(row)
                    stats.bytes += len(pdf)
            if sent:
                display = f"pncp-itens-{jsonl.stem}"
                name = client.create_batch(client.upload_jsonl(jsonl, display), display)
                stats.batches.append(name)
                stats.sent += len(sent)
                repo.upsert_file_extractions(
                    [
                        self._base_record(row)
                        | {"status": ExtractionStatus.ENVIADO, "error": None, "batch_name": name}
                        for row in sent
                    ]
                )
            if failed:
                stats.errors += len(failed)
                repo.upsert_file_extractions(failed)
            repo.commit()
        finally:
            jsonl.unlink(missing_ok=True)

    def collect_batches(self) -> ExtractionStats:
        """Consulta os lotes enviados; dos que terminaram, baixa as respostas e grava os
        itens. Lote ainda em processamento fica como esta: rode de novo mais tarde."""
        stats = ExtractionStats(model=self.config.gemini_model, batch=True)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(EXTRACTION_DATASET)
            pending = repo.pending_batches()
            if pending:
                with self.client_factory(self.config) as client:
                    for name, keys in pending.items():
                        self._collect_one(client, repo, name, keys, stats)
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def _collect_one(
        self, client: Any, repo: Any, name: str, keys: Sequence[tuple[str, str, int]], stats: ExtractionStats
    ) -> None:
        state = client.get_batch(name)
        if not state.done:
            stats.pending_batches += 1
            stats.pending_files += len(keys)
            return
        stats.selected += len(keys)
        waiting = {f"{tipo}|{doc}|{seq}": (tipo, doc, seq) for tipo, doc, seq in keys}
        records: list[dict[str, Any]] = []

        def base(key: tuple[str, str, int]) -> dict[str, Any]:
            return {
                "documento_tipo": key[0],
                "documento_id": key[1],
                "sequencial_documento": key[2],
                "extracted_at": _now(),
            }

        if state.succeeded:
            for text_key, result, error in client.batch_results(state.responses_file):
                key = waiting.pop(text_key, None)
                if key is None:  # resposta de arquivo que este lote nao espera mais
                    continue
                if result is None:
                    records.append(base(key) | self._error_fields(GeminiError(None, error or "sem resposta")))
                else:
                    records.append(self._with_result(base(key), result, batch=True))
            reason = "sem resposta no lote"
        else:
            reason = f"lote {state.state or 'sem estado'}: {state.error or 'sem resultado'}"
        records.extend(base(key) | self._error_fields(GeminiError(None, reason)) for key in waiting.values())
        for record in records:
            self._account(record, stats)
        for chunk in _chunks(records, BATCH_SIZE):
            repo.upsert_file_extractions(chunk)
        repo.commit()


    @staticmethod
    def _account(record: dict[str, Any], stats: ExtractionStats) -> None:
        if record["status"] == ExtractionStatus.OK:
            stats.extracted += 1
            stats.items += record["item_count"]
            if record["item_count"] == 0:
                stats.without_items += 1
        else:
            stats.errors += 1
        stats.input_tokens += record.get("input_tokens") or 0
        stats.output_tokens += record.get("output_tokens") or 0
        stats.thought_tokens += record.get("thought_tokens") or 0
        if "input_tokens" in record:
            if record.get("cost_usd") is None:
                stats.cost_known = False
            else:
                stats.cost_usd += float(record["cost_usd"])


def render_extraction_summary(console: Console, stats: ExtractionStats) -> None:
    title = "coleta de lotes" if stats.batch else "extracao de itens"
    table = Table(title=f"Resumo - {title} ({stats.model})")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    paid = stats.extracted + stats.errors
    if stats.batch:
        table.add_row("Lotes ainda processando", str(stats.pending_batches))
        table.add_row("    arquivos neles", str(stats.pending_files))
    table.add_row("Arquivos coletados" if stats.batch else "Arquivos selecionados", str(stats.selected))
    table.add_row("Extraidos", str(stats.extracted))
    table.add_row("    sem lista de itens", str(stats.without_items))
    table.add_row("Erros", str(stats.errors))
    table.add_row("Itens", str(stats.items))
    table.add_row("Tokens de entrada", f"{stats.input_tokens:,}")
    table.add_row("Tokens de saida", f"{stats.output_tokens:,}")
    table.add_row("Tokens de pensamento", f"{stats.thought_tokens:,}")
    if paid:
        table.add_row("    entrada por arquivo", f"{stats.input_tokens / paid:,.0f}")
        table.add_row("    saida + pensamento por arquivo", f"{(stats.output_tokens + stats.thought_tokens) / paid:,.0f}")
    if stats.cost_known:
        label = "Custo (preco de lote, 50%)" if stats.batch else "Custo"
        table.add_row(label, f"US$ {stats.cost_usd:.4f}")
        if paid:
            table.add_row("    por arquivo", f"US$ {stats.cost_usd / paid:.5f}")
    else:
        table.add_row("Custo", "desconhecido (modelo sem preco em file_rules)")
    if stats.cost_cap_reached:
        table.add_row("Teto de gasto", "atingido: execucao interrompida")
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)


def render_batch_submit_summary(console: Console, stats: BatchSubmitStats) -> None:
    table = Table(title=f"Resumo - envio em lote ({stats.model})")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    table.add_row("Arquivos selecionados", str(stats.selected))
    table.add_row("Enviados", str(stats.sent))
    table.add_row("Erros (nao enviados)", str(stats.errors))
    table.add_row("Tamanho enviado", f"{stats.bytes / 1e6:,.1f} MB")
    table.add_row("Lotes criados", str(len(stats.batches)))
    for name in stats.batches:
        table.add_row("", name)
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)
