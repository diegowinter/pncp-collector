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
import math
import os
import tempfile
import time
from collections.abc import Callable, Collection, Iterator, Sequence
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

from . import extraction_rules
from .config import Settings, settings as default_settings
from .db import DetailRepository, FileRow, build_engine, build_session_factory, create_schema
from .file_rules import (
    BLOCK_OUTPUT_CAP,
    EXTRACTION_SCHEMA,
    KIND_PDF,
    KIND_TEXT,
    KIND_UNREADABLE,
    KIND_UPLOAD,
    MAX_UPLOAD_BYTES,
    MIN_TEXT_CHARS,
    UPLOAD,
    PROMPT_VERSION,
    DownloadStats,
    Extraction,
    ExtractionStats,
    Route,
    detect_extension,
    extraction_cost_usd,
    merge_extractions,
    output_cap,
    page_blocks,
    parse_extraction,
    part_key,
    part_prompt,
    split_part_key,
    storage_key,
    text_pages,
    text_prompt,
)
from .gemini import MAX_INLINE_BYTES, GeminiClient, GeminiError, GeminiResult
from .models import DownloadStatus, ExtractionStatus
from .pdf_tools import Poppler, PopplerMissing, Unreadable, as_pdf_or_text
from .pipeline import make_progress

logger = logging.getLogger(__name__)

DOWNLOAD_DATASET = "arquivos_download"
EXTRACTION_DATASET = "arquivos_extracao"
BATCH_SIZE = 50
REMOTE_PREFIX = "pncp-itens-"  # nome dos JSONL de pedidos na Files API do Gemini
PDF_PREFIX = "pncp-pdf-"  # nome dos PDFs grandes enviados pela Files API (caminho `pdf:arquivo`)
#: paginas separadas pesando isto vezes o arquivo: elas compartilham recursos, dividir nao serve
SHARED_PAGES_FACTOR = 4
RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504}
DOWNLOAD_TRIES = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _chunks(items: Sequence[Any], size: int) -> Iterator[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _money(value: float | None) -> Decimal | None:
    """Valor com 2 casas que cabe em NUMERIC(18,2); fora disso e lixo do modelo."""
    if value is None or not math.isfinite(value) or abs(value) >= 1e16:
        return None
    return Decimal(f"{value:.2f}")


def _no_nul(value: Any) -> Any:
    """Limpa o que o Postgres recusa em TEXT e JSONB: o caractere NUL (PDF com texto
    sujo) e numero nao finito (Infinity, NaN), que vira None."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, float) and not math.isfinite(value):
        return None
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
        compra_keys: Sequence[str] | None = None,
        only: Collection[tuple[str, str, int]] | None = None,
    ) -> DownloadStats:
        """`compra_keys` restringe o download a essas compras; sem ele, a base toda.
        `only` restringe a essas chaves de arquivo (a etapa `pdfs` tira o contrato de
        fornecedor que nao venceu nada)."""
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
                compra_keys=compra_keys,
            )
            if only is not None:
                wanted = set(only)
                rows = [row for row in rows if row.key in wanted]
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
    #: pedidos enviados (um arquivo em blocos gera varios)
    requests: int = 0
    #: arquivos por caminho (`Route.name`): pdf, pdf:5, texto...
    routes: dict[str, int] = field(default_factory=dict)
    #: registrados como ilegiveis, sem enviar nada
    unreadable: int = 0
    #: ficaram esperando porque o poppler nao foi encontrado
    without_poppler: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "batch_submit": True,
            "selected": self.selected,
            "sent": self.sent,
            "requests": self.requests,
            "routes": dict(self.routes),
            "unreadable": self.unreadable,
            "without_poppler": self.without_poppler,
            "errors": self.errors,
            "bytes": self.bytes,
            "batches": self.batches,
            "seconds": round(self.seconds, 1),
        }


@dataclass(frozen=True)
class Payload:
    """Um pedido ao Gemini: o arquivo inteiro ou um bloco de paginas, em PDF ou em texto."""

    kind: str
    data: bytes | str
    part: int = 1
    parts: int = 1
    pages: tuple[int, int] | None = None

    @property
    def prompt(self) -> str:
        if self.kind == KIND_TEXT:
            return text_prompt(str(self.data), self.part, self.parts)
        first, last = self.pages or (None, None)
        return part_prompt(self.part, self.parts, first, last)

    @property
    def size(self) -> int:
        return len(self.data)


#: o que o envio grava em `checks` e o conferidor preserva (o resto e do conferidor)
SENT_KEYS = ("prompt", "route", "route_tries", "chunks", "real_type", "unreadable", "reread_failed")


def sent_checks(row: FileRow, route: Route, parts: int = 1) -> dict[str, Any]:
    """`checks` de um arquivo no momento do envio. O arquivo ja lido que volta ao Gemini
    (`reread`) guarda a conferencia da leitura antiga ate a nova chegar."""
    prior = row.checks or {}
    tries = int(prior.get("route_tries") or 0) + 1 if prior.get("route") == route.name else 1
    sent = {"prompt": PROMPT_VERSION, "route": route.name, "route_tries": tries, "chunks": parts}
    if row.extraction_status == ExtractionStatus.OK:
        kept = {key: value for key, value in prior.items() if key != "reread"}
        return kept | {
            "route": route.name,
            "route_tries": tries,
            "rereading": prior.get("reread") or "pedido",
            "rereading_prompt": PROMPT_VERSION,
        }
    return sent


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
                records = [r for r in self._map(lambda r: self._extract_one(client, r), chunk, size) if r is not None]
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
            "empty_reason": None,
            "global_value": None,
        }

    def _with_results(
        self,
        record: dict[str, Any],
        answers: Sequence[tuple[GeminiResult | None, str | None] | None],
        *,
        batch: bool = False,
        prior: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Respostas do modelo (uma por bloco do arquivo, na ordem; None = o bloco nao
        voltou) -> campos da linha. So vira `ok` quando todos os blocos voltaram e servem:
        documento pela metade nao e gravado como se fosse inteiro. A chamada foi paga
        mesmo quando a resposta nao serve: tokens e custo entram nos dois casos.

        `prior` e o `checks` gravado no envio. Releitura (`rereading`) que falha nao
        apaga a leitura antiga: o arquivo volta a `ok` como estava."""
        prior = dict(prior or {})
        total = len(answers)
        problem: Exception | None = None
        extractions: list[Extraction] = []
        results: list[GeminiResult] = []
        for index, answer in enumerate(answers, start=1):
            label = f"parte {index}/{total}: " if total > 1 else ""
            result, error = answer if answer is not None else (None, "sem resposta no lote")
            if result is None:
                problem = problem or GeminiError(None, f"{label}{error or 'sem resposta'}")
                continue
            results.append(result)
            try:
                extractions.append(parse_extraction(result.text))
            except ValueError as exc:
                cut = f" [{result.status}]" if result.status and result.status not in ("STOP", "completed") else ""
                problem = problem or ValueError(f"{label}{exc}{cut}")
        rereading = prior.pop("rereading", None)
        sent_prompt = prior.pop("rereading_prompt", None)
        if problem is None:
            extraction = merge_extractions(extractions)
            checks = {key: prior[key] for key in ("prompt", "route", "route_tries") if key in prior}
            if rereading and sent_prompt:
                checks["prompt"] = sent_prompt
            checks["chunks"] = total
            if extraction.real_type:
                checks["real_type"] = extraction.real_type
            record |= {
                "status": ExtractionStatus.OK,
                "error": None,
                "items": extraction.itens,
                "item_count": len(extraction.itens),
                "supplier_ni": extraction.fornecedor,
                "empty_reason": extraction.empty_reason,
                "global_value": _money(extraction.global_value),
                "checks": checks,
            }
        elif rereading:
            record.pop("extracted_at", None)  # nada mudou na leitura: o casamento nao precisa rever
            record |= {
                "status": ExtractionStatus.OK,
                "error": None,
                "checks": prior | {"reread_failed": f"{type(problem).__name__}: {problem}"[:200]},
            }
        else:
            record |= self._error_fields(problem)
            if prior:
                record["checks"] = prior | {"chunks": total}
        if results:
            tokens = [sum(getattr(r, name) for r in results) for name in ("input_tokens", "output_tokens", "thought_tokens")]
            cost = extraction_cost_usd(self.config.gemini_model, *tokens, batch=batch)
            if not (rereading and problem is not None):
                record["raw"] = results[0].raw if total == 1 else {"parts": [r.raw for r in results]}
            record |= {
                "input_tokens": tokens[0],
                "output_tokens": tokens[1],
                "thought_tokens": tokens[2],
                "cost_usd": None if cost is None else Decimal(f"{cost:.6f}"),
            }
        return {key: _no_nul(value) for key, value in record.items()}

    # --- por onde o arquivo vai (fase 4 do plano) -----------------------------------

    @property
    def poppler(self) -> Poppler:
        if getattr(self, "_poppler", None) is None:
            self._poppler = Poppler(self.config.poppler_dir)
        return self._poppler

    def _route(self, row: FileRow) -> Route:
        return row.route(self.config.extraction_max_attempts) or Route(KIND_PDF)

    def _fit(self, path: Path, first: int, last: int, data: bytes) -> list[tuple[int, int, bytes]]:
        """Um bloco que cabe no envio inline; o que nao cabe e partido ao meio."""
        if len(data) <= MAX_INLINE_BYTES:
            return [(first, last, data)]
        if first == last:
            raise Unreadable("pagina_grande_demais")
        middle = (first + last) // 2
        halves = [(first, middle), (middle + 1, last)]
        out: list[tuple[int, int, bytes]] = []
        for (a, b), half in zip(halves, self.poppler.split(path, halves)):
            out.extend(self._fit(path, a, b, half))
        return out

    def _payloads(self, row: FileRow, route: Route) -> list[Payload]:
        """Os pedidos de um arquivo pelo caminho dado. `Unreadable` quando o arquivo nao
        tem conserto; `PopplerMissing` quando falta a ferramenta (nada e gravado)."""
        source = local_path(self.config, row.storage_key or "")
        content = source.read_bytes()
        pdf, text = as_pdf_or_text(row.file_ext or "pdf", content, self.poppler)
        with tempfile.TemporaryDirectory(prefix="pncp-envio-") as folder:
            path = source
            if pdf is not None and pdf is not content:  # veio de ZIP ou de base64
                path = Path(folder) / "documento.pdf"
                path.write_bytes(pdf)
            if pdf is not None and route.kind == KIND_TEXT:
                pdf, text = None, self.poppler.text(path)
            if text is not None:
                if len(text.strip()) < MIN_TEXT_CHARS:
                    raise Unreadable("sem_texto")
                pages = text_pages(text)
                size = len(pages) if route.block_pages in (None, UPLOAD) else route.block_pages
                groups = [pages[first - 1 : last] for first, last in page_blocks(len(pages), size)]
                return [Payload(KIND_TEXT, "\n".join(group), n, len(groups)) for n, group in enumerate(groups, start=1)]
            assert pdf is not None
            if route.block_pages is None:
                if len(pdf) > MAX_INLINE_BYTES:
                    raise GeminiError(None, f"arquivo de {len(pdf)} bytes passa do limite do envio inline")
                return [Payload(KIND_PDF, pdf)]
            if route.block_pages == UPLOAD:
                if len(pdf) > MAX_UPLOAD_BYTES:
                    raise Unreadable("grande_demais")
                return [Payload(KIND_UPLOAD, pdf)]
            pages = self.poppler.pages(path)
            if len(pdf) > 4 * 1024 * 1024 and pages > 1:
                # PDF em que cada pagina separada carrega o arquivo inteiro: os blocos
                # sairiam maiores que o original, e separar leva minutos
                probe = self.poppler.split(path, [(1, 1)])[0]
                if len(probe) * pages > SHARED_PAGES_FACTOR * len(pdf):
                    raise Unreadable("paginas_com_recurso_compartilhado")
            blocks = page_blocks(pages, route.block_pages)
            fitted: list[tuple[int, int, bytes]] = []
            for (first, last), data in zip(blocks, self.poppler.split(path, blocks)):
                fitted.extend(self._fit(path, first, last, data))
        return [
            Payload(KIND_PDF, data, n, len(fitted), (first, last))
            for n, (first, last, data) in enumerate(fitted, start=1)
        ]

    def _cap(self, row: FileRow, payload: Payload, route: Route) -> int | None:
        """Teto de saida do pedido. O caminho comum dobra a cada tentativa (`output_cap`);
        bloco e caminho de recuperacao tem teto fixo, para a tentativa anterior do
        arquivo nao inflar o prejuizo de um modelo que dispara a repetir texto."""
        if payload.parts > 1 or route.name != KIND_PDF:
            return BLOCK_OUTPUT_CAP
        return output_cap(self.config.gemini_max_output_tokens, row.extraction_attempts)

    def _unreadable(self, row: FileRow, route: Route, reason: str) -> dict[str, Any]:
        """Arquivo sem conserto: fica registrado como lido, sem itens, com o motivo."""
        return self._base_record(row) | {
            "status": ExtractionStatus.OK,
            "error": None,
            "items": [],
            "item_count": 0,
            "supplier_ni": None,
            "empty_reason": "ilegivel",
            "global_value": None,
            "checks": {"prompt": PROMPT_VERSION, "route": route.name, "unreadable": reason[:120]},
        }

    def _prepare(self, row: FileRow) -> tuple[Route, list[Payload] | None, dict[str, Any] | None]:
        """(caminho, pedidos, linha a gravar sem enviar). Um dos dois ultimos vem None;
        os dois None = falta o poppler, o arquivo espera."""
        route = self._route(row)
        if route.kind == KIND_UNREADABLE:
            return route, None, self._unreadable(row, route, route.reason or "formato")
        try:
            return route, self._payloads(row, route), None
        except PopplerMissing:
            return route, None, None
        except Unreadable as exc:
            return route, None, self._unreadable(row, route, str(exc))
        except (GeminiError, OSError) as exc:
            failed = self._base_record(row) | self._error_fields(exc) | {"checks": sent_checks(row, route)}
            if row.extraction_status == ExtractionStatus.OK:  # releitura que nem saiu: a leitura antiga fica
                return route, None, None
            return route, None, failed

    def _extract_one(self, client: Any, row: FileRow) -> dict[str, Any] | None:
        route, payloads, record = self._prepare(row)
        if payloads is None:
            return record
        if any(payload.kind == KIND_UPLOAD for payload in payloads):
            return None  # arquivo grande: so pelo modo de lote (Files API); fica esperando
        answers: list[tuple[GeminiResult | None, str | None]] = []
        for payload in payloads:
            try:
                cap = self._cap(row, payload, route)
                if payload.kind == KIND_TEXT:
                    answers.append((client.read_text(payload.prompt, EXTRACTION_SCHEMA, cap), None))
                else:
                    answers.append((client.read_pdf(payload.data, payload.prompt, EXTRACTION_SCHEMA, cap), None))
            except GeminiError as exc:
                answers.append((None, str(exc)))
        return self._with_results(self._base_record(row), answers, prior=sent_checks(row, route, len(payloads)))

    # --- modo de lote (metade do preco, resposta em ate 24 h) -----------------------

    def submit_batches(
        self,
        tipo: str | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
        rows: Sequence[FileRow] | None = None,
        on_batch: Callable[[Sequence[FileRow]], None] | None = None,
    ) -> BatchSubmitStats:
        """Envia os PDFs pendentes em lotes do Gemini e marca cada arquivo como `enviado`.
        Nao espera a resposta: quem grava os itens e `collect_batches`. `rows` troca a
        selecao do banco por estes arquivos (a etapa `pdfs` ja escolheu o que cabe no teto).
        `on_batch` e chamado com os arquivos de cada lote logo depois de enviado (a etapa
        grava o gasto lote a lote)."""
        stats = BatchSubmitStats(model=self.config.gemini_model)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(EXTRACTION_DATASET)
            if rows is None:
                rows = repo.select_files_to_extract(
                    tipo=tipo,
                    max_attempts=self.config.extraction_max_attempts,
                    limit=limit,
                    refresh=refresh,
                    sample=sample,
                )
            stats.selected = len(rows)
            if rows:
                chunks = list(self._batch_chunks(rows))
                with self.client_factory(self.config) as client, make_progress(self.console) as progress:
                    task = progress.add_task("Envio (arquivos)", total=len(rows), detail=f"lotes 0/{len(chunks)}")
                    self.clean_remote_files(client, repo)
                    for done, chunk in enumerate(chunks, start=1):
                        while True:
                            try:
                                self._submit_one(client, repo, chunk, stats)
                                if on_batch is not None:
                                    on_batch(chunk)
                                break
                            except GeminiError as exc:
                                if "file_storage_bytes" not in str(exc):
                                    raise
                            # 20 GB cheios no Google: so libera quando o --coletar grava um lote
                            if not self.clean_remote_files(client, repo):
                                progress.update(task, detail="armazenamento cheio; esperando o --coletar")
                                time.sleep(self.config.extraction_batch_poll_seconds)
                        progress.update(
                            task,
                            advance=len(chunk),
                            detail=f"lotes {done}/{len(chunks)}  {stats.bytes / 1e9:.1f} GB  erros {stats.errors}",
                        )
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def clean_remote_files(self, client: Any, repo: Any) -> int:
        """Apaga do Google os JSONL de pedidos de lotes ja coletados e devolve quantos
        apagou. O Google guarda cada um por 30 dias e so cabem 20 GB por projeto. Fica
        o que um lote pendente ainda le; na duvida sobre qual e, nao apaga nada."""
        in_use: set[str] = set()
        pending = repo.pending_batches()
        for name in pending:
            input_file = client.get_batch(name).input_file
            if not input_file:
                return 0
            in_use.add(input_file)
        deleted = 0
        for remote in list(client.list_files()):
            display = str(remote.get("displayName") or "")
            ours = display.startswith(REMOTE_PREFIX)
            # O PDF grande (caminho `pdf:arquivo`) e lido pelo lote que o cita: so sai
            # quando nao ha nenhum lote pendente. O Google o apaga sozinho em 48 horas.
            orphan_pdf = display.startswith(PDF_PREFIX) and not pending
            if (ours and remote.get("name") not in in_use) or orphan_pdf:
                client.delete_file(remote["name"])
                deleted += 1
        return deleted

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
        sent: list[tuple[FileRow, dict[str, Any]]] = []
        local: list[dict[str, Any]] = []  # gravados sem enviar: ilegivel, ou erro antes do envio
        try:
            with jsonl.open("w", encoding="utf-8") as fh:
                for row in rows:
                    route, payloads, record = self._prepare(row)
                    if payloads is None:
                        if record is None:
                            stats.without_poppler += 1
                        else:
                            local.append(record)
                            if record["status"] == ExtractionStatus.OK:
                                stats.unreadable += 1
                            else:
                                stats.errors += 1
                        continue
                    lines: list[str] = []
                    try:
                        for payload in payloads:
                            cap = self._cap(row, payload, route)
                            if payload.kind == KIND_TEXT:
                                request = client.batch_text_request(payload.prompt, EXTRACTION_SCHEMA, cap)
                            elif payload.kind == KIND_UPLOAD:
                                # grande demais para ir dentro do JSONL: sobe antes, o pedido cita o endereco
                                display = f"{PDF_PREFIX}{jsonl.stem}-{len(sent)}"
                                _, uri = client.upload_file(payload.data, "application/pdf", display)
                                request = client.batch_file_request(uri, payload.prompt, EXTRACTION_SCHEMA, cap)
                            else:
                                request = client.batch_request(payload.data, payload.prompt, EXTRACTION_SCHEMA, cap)
                            key = part_key(batch_key(row), payload.part, payload.parts)
                            lines.append(json.dumps({"key": key, "request": request}) + "\n")
                    except GeminiError as exc:  # o upload de um arquivo falhou: os outros seguem
                        local.append(self._base_record(row) | self._error_fields(exc) | {"checks": sent_checks(row, route)})
                        stats.errors += 1
                        continue
                    fh.writelines(lines)
                    stats.bytes += sum(payload.size for payload in payloads)
                    stats.requests += len(payloads)
                    sent.append((row, sent_checks(row, route, len(payloads))))
                    stats.routes[route.name] = stats.routes.get(route.name, 0) + 1
            if sent:
                display = f"{REMOTE_PREFIX}{jsonl.stem}"
                name = client.create_batch(client.upload_jsonl(jsonl, display), display)
                stats.batches.append(name)
                stats.sent += len(sent)
                repo.upsert_file_extractions(
                    [
                        self._base_record(row)
                        | {"status": ExtractionStatus.ENVIADO, "error": None, "batch_name": name, "checks": checks}
                        for row, checks in sent
                    ]
                )
            if local:
                repo.upsert_file_extractions(local)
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

    def watch_batches(self, sleep: Callable[[float], None] = time.sleep) -> ExtractionStats:
        """`collect_batches` em laco: pergunta pelos lotes a cada
        PNCP_EXTRACTION_BATCH_POLL_SECONDS ate todos voltarem, gravando cada um assim
        que termina. Pode ser interrompido (Ctrl+C) e chamado de novo: o que ja foi
        coletado esta gravado e os lotes seguem rodando no Google."""
        stats = ExtractionStats(model=self.config.gemini_model, batch=True)
        started = time.perf_counter()
        interval = self.config.extraction_batch_poll_seconds
        with self.repository_factory() as repo:
            run_id = repo.start_run(EXTRACTION_DATASET)
            pending = repo.pending_batches()
            total_batches = len(pending)
            collected: set[str] = set()
            try:
                if pending:
                    with self.client_factory(self.config) as client, make_progress(self.console) as progress:
                        task = progress.add_task(
                            "Lotes (arquivos)", total=sum(len(k) for k in pending.values()), detail=""
                        )
                        while pending:
                            stats.pending_batches = stats.pending_files = 0
                            for name, keys in pending.items():
                                before = stats.selected
                                self._collect_one(client, repo, name, keys, stats)
                                progress.update(task, advance=stats.selected - before)
                            collected.update(name for name in pending if name not in repo.pending_batches())
                            pending = repo.pending_batches()  # o --lote pode estar enviando mais
                            total_batches = len(collected) + len(pending)
                            cost = f"US$ {stats.cost_usd:.2f}" if stats.cost_known else "US$ ?"
                            progress.update(
                                task,
                                total=stats.selected + sum(len(k) for k in pending.values()),
                                detail=f"lotes {len(collected)}/{total_batches}  "
                                f"itens {stats.items}  {cost}  erros {stats.errors}",
                            )
                            if pending:
                                sleep(interval)
            finally:
                repo.rollback()  # transacao que falhou nao pode impedir o registro do fim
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

        prior = repo.extraction_checks(list(waiting.values()))
        reason = "sem resposta no lote"
        if state.succeeded:
            # Um arquivo em blocos volta em varias linhas (`chave#parte/partes`): junta-se
            # tudo antes de gravar, porque o documento so vale inteiro.
            answers: dict[tuple[str, str, int], dict[int, tuple[GeminiResult | None, str | None]]] = {}
            totals: dict[tuple[str, str, int], int] = {}
            for text_key, result, error in client.batch_results(state.responses_file):
                file_key, part, parts = split_part_key(text_key)
                key = waiting.get(file_key)
                if key is None:  # resposta de arquivo que este lote nao espera mais
                    continue
                answers.setdefault(key, {})[part] = (result, error)
                totals[key] = max(parts, totals.get(key, 1))
            for key, parts in answers.items():
                ordered = [parts.get(n) for n in range(1, totals[key] + 1)]
                records.append(self._with_results(base(key), ordered, batch=True, prior=prior.get(key)))
            missing = [key for key in waiting.values() if key not in answers]
        else:
            reason = f"lote {state.state or 'sem estado'}: {state.error or 'sem resultado'}"
            missing = list(waiting.values())
        records.extend(
            self._with_results(base(key), [(None, reason)], batch=True, prior=prior.get(key)) for key in missing
        )
        for chunk in _chunks(records, BATCH_SIZE):
            for record in self._save(repo, chunk):
                self._account(record, stats)
        if state.input_file:  # tudo gravado: o JSONL de pedidos so ocupa espaco no Google
            try:
                client.delete_file(state.input_file)
            except GeminiError as exc:
                logger.warning("nao apagou %s: %s", state.input_file, exc)

    def _save(self, repo: Any, records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Grava um bloco e devolve as linhas como ficaram no banco. Se o banco recusar
        o bloco, desfaz e grava linha a linha: so a linha ruim vira erro, e o resto do
        lote (e do acompanhamento) segue."""
        try:
            repo.upsert_file_extractions(records)
            repo.commit()
            return list(records)
        except Exception:
            repo.rollback()
            if len(records) == 1:
                raise
        saved: list[dict[str, Any]] = []
        for record in records:
            try:
                saved.extend(self._save(repo, [record]))
            except Exception as exc:
                logger.warning("extracao recusada pelo banco: %s", exc)
                failed = record | self._error_fields(exc) | {"raw": None}
                repo.upsert_file_extractions([failed])
                repo.commit()
                saved.append(failed)
        return saved


    @staticmethod
    def _account(record: dict[str, Any], stats: ExtractionStats) -> None:
        if record["status"] == ExtractionStatus.OK and "item_count" not in record:
            stats.errors += 1  # releitura que falhou: a leitura antiga ficou
        elif record["status"] == ExtractionStatus.OK:
            stats.extracted += 1
            stats.items += record["item_count"]
            if record["item_count"] == 0:
                stats.without_items += 1
                reason = record.get("empty_reason") or "sem motivo"
                stats.empty_reasons[reason] = stats.empty_reasons.get(reason, 0) + 1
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


# --- conferencia do que foi lido (fase 4 do plano) --------------------------------

CHECK_DATASET = "arquivos_conferencia"
CHECK_PAGE = 500


@dataclass
class CheckStats:
    checked: int = 0
    with_flags: int = 0
    lines_changed: int = 0
    reread: dict[str, int] = field(default_factory=dict)
    flags: dict[str, int] = field(default_factory=dict)
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "with_flags": self.with_flags,
            "lines_changed": self.lines_changed,
            "reread": dict(self.reread),
            "flags": dict(self.flags),
            "seconds": round(self.seconds, 1),
        }


def checked(
    documento_tipo: str,
    items: Sequence[dict[str, Any]] | None,
    supplier: Any,
    old: dict[str, Any] | None,
    cover_supplier: Any = None,
    cover_value: Any = None,
) -> tuple[dict[str, Any], bool]:
    """(`checks` novo, mudou o que o casamento pula) de uma extracao `ok`. Preserva o que
    o envio gravou (SENT_KEYS) e refaz o que e do conferidor. O documento lido com o
    pedido antigo e reprovado ganha `reread`, uma vez so."""
    old = old or {}
    items = items or []
    new = extraction_rules.document_checks(
        documento_tipo, items, supplier, cover_supplier=cover_supplier, cover_value=cover_value
    )
    kept = {key: old[key] for key in SENT_KEYS if key in old}
    merged = kept | new
    can_reread = int(kept.get("prompt") or 1) < PROMPT_VERSION and not kept.get("reread_failed") and not kept.get("unreadable")
    reason = extraction_rules.reread_reason(documento_tipo, items, new) if can_reread else None
    if reason:
        merged["reread"] = reason
    changed = extraction_rules.ignored_indexes(old.get("lines")) != extraction_rules.ignored_indexes(new["lines"])
    return merged, changed


class ExtractionChecker(_Stage):
    """Passa o conferidor (`extraction_rules`) em toda extracao `ok` ainda nao conferida
    por esta versao dele. Sem rede e sem custo; pode ser interrompido e rodado de novo."""

    def run(self) -> CheckStats:
        stats = CheckStats()
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(CHECK_DATASET)
            while True:
                rows = repo.extractions_to_check(extraction_rules.VERSION, CHECK_PAGE)
                if not rows:
                    break
                updates = []
                for tipo, doc_id, seq, items, supplier, old, cover_supplier, cover_value in rows:
                    checks, changed = checked(tipo, items, supplier, old, cover_supplier, cover_value)
                    updates.append(((tipo, doc_id, seq), checks, changed))
                    stats.checked += 1
                    stats.with_flags += bool(checks["lines"])
                    stats.lines_changed += changed
                    for flag, count in checks["flags"].items():
                        stats.flags[flag] = stats.flags.get(flag, 0) + count
                    if checks.get("reread"):
                        stats.reread[checks["reread"]] = stats.reread.get(checks["reread"], 0) + 1
                repo.save_checks(updates)
                repo.commit()
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats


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
    for reason, count in sorted(stats.empty_reasons.items(), key=lambda kv: -kv[1]):
        table.add_row(f"        {reason}", str(count))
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
