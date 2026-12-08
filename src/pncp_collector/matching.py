"""Fase 7: casa cada preco homologado de interesse com o documento em que ele esta.

Esta etapa aplica so as regras de `match_rules` (sem modelo, sem custo) e grava o
resultado em `item_matches` e `item_match_status`. O que sobra como `grupo`, `fraco` ou
`pendente` e o insumo da etapa seguinte, com modelo. Pode ser reexecutada: regrava o
que as regras decidiram e nao toca no que outra etapa ja resolveu.
"""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from . import categories as category_files
from .file_rules import extraction_cost_usd, output_cap
from .files import REMOTE_PREFIX, ItemExtractor, _no_nul, _Stage
from .gemini import GeminiError, generate_result
from .match_prompt import MATCH_SCHEMA, NOT_THERE, SEM_PAR, STAGE_MODEL, MatchRequest, build_requests, parse_answer
from .match_rules import CASADO, FRACO, GRUPO, PENDENTE, STAGE_RULES, match_compra
from .models import MATCH_REQUEST_SKIPPED, ExtractionStatus
from .pipeline import make_progress

logger = logging.getLogger(__name__)

MATCH_DATASET = "casamento_itens"
COMPRAS_PER_BATCH = 500
MAX_REQUESTS_PER_BATCH = 2000
MAX_BATCH_CHARS = 150_000_000  # o JSONL de um lote nao pode passar de 2 GB; folga larga
STATUSES = (CASADO, GRUPO, FRACO, PENDENTE)


@dataclass
class MatchStats:
    compras: int = 0
    offers: int = 0
    documents: int = 0
    matches: int = 0
    by_status: Counter = field(default_factory=Counter)
    by_category: dict[str, Counter] = field(default_factory=dict)
    by_method: Counter = field(default_factory=Counter)
    by_reason: Counter = field(default_factory=Counter)
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": STAGE_RULES,
            "compras": self.compras,
            "offers": self.offers,
            "documents": self.documents,
            "matches": self.matches,
            "by_status": dict(self.by_status),
            "by_category": {k: dict(v) for k, v in self.by_category.items()},
            "by_method": dict(self.by_method),
            "by_reason": dict(self.by_reason),
            "seconds": round(self.seconds, 1),
        }


class ItemMatcher(_Stage):
    def run(self, min_interest: float, compra_keys: Sequence[str] | None = None) -> MatchStats:
        """Casa pelas regras as compras do recorte (`compra_keys` restringe a uma fatia)."""
        stats = MatchStats()
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(MATCH_DATASET)
            keys = repo.match_scope(min_interest, compra_keys)
            with make_progress(self.console) as progress:
                task = progress.add_task("Casamento (compras)", total=len(keys), detail="")
                for start in range(0, len(keys), COMPRAS_PER_BATCH):
                    chunk = keys[start : start + COMPRAS_PER_BATCH]
                    self._match_chunk(repo, min_interest, chunk, stats)
                    done = stats.by_status[CASADO]
                    progress.update(
                        task,
                        advance=len(chunk),
                        detail=f"ofertas {stats.offers}  casadas {done}  pendentes {stats.by_status[PENDENTE]}",
                    )
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    @staticmethod
    def _match_chunk(repo: Any, min_interest: float, keys: Sequence[str], stats: MatchStats) -> None:
        offers, documents = repo.match_inputs(min_interest, keys)
        totals = repo.compra_item_totals(keys)
        must_agree = category_files.must_agree()
        matches: list[dict[str, Any]] = []
        statuses: list[dict[str, Any]] = []
        for key in keys:
            compra_offers = offers.get(key, [])
            compra_docs = documents.get(key, [])
            result = match_compra(compra_offers, compra_docs, totals.get(key), must_agree)
            category = {o.key: o.category or "sem categoria" for o in compra_offers}
            stats.compras += 1
            stats.offers += len(compra_offers)
            stats.documents += len(compra_docs)
            stats.matches += len(result.matches)
            for match in result.matches:
                stats.by_method[match.method] += 1
                matches.append(_match_row(match, STAGE_RULES))
            for status in result.statuses:
                stats.by_status[status.status] += 1
                stats.by_category.setdefault(category[status.offer], Counter())[status.status] += 1
                if status.reason:
                    stats.by_reason[status.reason] += 1
                statuses.append(
                    {
                        "compra_key": status.offer[0],
                        "numero_item": status.offer[1],
                        "sequencial_resultado": status.offer[2],
                        "status": status.status,
                        "reason": status.reason,
                        "stage": STAGE_RULES,
                        "match_count": status.matches,
                    }
                )
        repo.replace_rule_matches(keys, matches, statuses)
        repo.commit()


def _share(part: int, total: int) -> str:
    return f"{part:,} ({100 * part / total:.1f}%)" if total else "0"


def render_match_summary(console: Console, stats: MatchStats) -> None:
    table = Table(title="Resumo - casamento item x documento (regras)")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    table.add_row("Compras", f"{stats.compras:,}")
    table.add_row("Documentos considerados", f"{stats.documents:,}")
    table.add_row("Precos homologados de interesse", f"{stats.offers:,}")
    for status in STATUSES:
        table.add_row(f"    {status}", _share(stats.by_status[status], stats.offers))
    for reason, count in stats.by_reason.most_common():
        table.add_row(f"        {reason}", f"{count:,}")
    table.add_row("Ligacoes gravadas", f"{stats.matches:,}")
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)

    by_category = Table(title="Por categoria prevista")
    by_category.add_column("Categoria")
    for status in STATUSES:
        by_category.add_column(status, justify="right")
    by_category.add_column("total", justify="right")
    for category, counts in sorted(stats.by_category.items(), key=lambda kv: -sum(kv[1].values())):
        total = sum(counts.values())
        by_category.add_row(category, *(_share(counts[s], total) for s in STATUSES), f"{total:,}")
    console.print(by_category)

    methods = Table(title="Ligacoes por regra")
    methods.add_column("Regra")
    methods.add_column("Ligacoes", justify="right")
    for method, count in stats.by_method.most_common():
        methods.add_row(method, f"{count:,}")
    console.print(methods)


# --- etapa com modelo (so texto, em lote) -----------------------------------------


@dataclass
class ModelMatchStats:
    model: str = ""
    compras: int = 0  # com preco em aberto
    skipped: int = 0  # sem documento que diga algo aos precos em aberto
    skipped_offers: int = 0  # precos que nenhum documento pode confirmar: registrados, nao enviados
    planned: int = 0  # pedidos montados (enviados, ou a enviar quando houver verba)
    requests: int = 0
    answered: int = 0
    errors: int = 0
    open_offers: int = 0
    confirmed: int = 0
    not_there: int = 0
    matches: int = 0
    rejected: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {"stage": STAGE_MODEL} | {k: (round(v, 4) if isinstance(v, float) else v) for k, v in vars(self).items()}


class ModelMatcher(_Stage):
    """Manda ao Gemini, em lote, os precos que as regras nao fecharam; espera a resposta
    e grava. Um comando so: se for interrompido, rodar de novo coleta o que ja foi
    enviado e envia so o que falta."""

    _default_client = staticmethod(ItemExtractor._default_client)

    def run(
        self,
        min_interest: float,
        compra_keys: Sequence[str] | None = None,
        limit: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> ModelMatchStats:
        stats = ModelMatchStats(model=self.config.gemini_model)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(MATCH_DATASET)
            try:
                with self.client_factory(self.config) as client, make_progress(self.console) as progress:
                    task = progress.add_task("Casamento com modelo (pedidos)", total=None, detail="montando pedidos")
                    self._submit(client, repo, min_interest, compra_keys, limit, stats)
                    pending = repo.pending_match_batches()
                    progress.update(task, total=sum(len(v) for v in pending.values()))
                    while pending:
                        for name, requests in pending.items():
                            before = stats.answered + stats.errors
                            self._collect(client, repo, min_interest, name, requests, stats)
                            progress.update(task, advance=stats.answered + stats.errors - before)
                        pending = repo.pending_match_batches()
                        progress.update(
                            task,
                            detail=f"casados {stats.confirmed}  nao constam {stats.not_there}  "
                            f"US$ {stats.cost_usd:.2f}  erros {stats.errors}",
                        )
                        if pending:
                            sleep(self.config.extraction_batch_poll_seconds)
            finally:
                repo.rollback()
                stats.seconds = time.perf_counter() - started
                repo.finish_run(run_id, stats.as_dict())
        return stats

    def reapply(self, min_interest: float, compra_keys: Sequence[str] | None = None) -> ModelMatchStats:
        """Le de novo as respostas ja guardadas, sem chamar o modelo: para quando a
        conferencia da resposta (`match_prompt.parse_answer`) muda. Desfaz o que a etapa
        tinha gravado, repoe a decisao das regras e aplica as respostas outra vez."""
        stats = ModelMatchStats(model=self.config.gemini_model)
        started = time.perf_counter()
        with self.repository_factory() as repo:
            run_id = repo.start_run(MATCH_DATASET)
            answered = repo.answered_match_requests(compra_keys)
            keys = sorted({row[0] for row in answered})
            stats.compras = len(keys)
            for start in range(0, len(keys), COMPRAS_PER_BATCH):
                chunk = keys[start : start + COMPRAS_PER_BATCH]
                repo.reset_model_matches(STAGE_MODEL, chunk)
                ItemMatcher._match_chunk(repo, min_interest, chunk, MatchStats())
                offers, documents = repo.match_inputs(min_interest, chunk)
                must_agree = category_files.must_agree()
                taken = repo.unique_rule_lines(chunk)
                matches: list[dict[str, Any]] = []
                confirmed: list[tuple[str, int, int]] = []
                not_there: list[tuple[str, int, int]] = []
                for compra_key, _part, request_map, raw in answered:
                    if compra_key not in chunk:
                        continue
                    try:
                        answer = parse_answer(
                            generate_result(raw, self.config.gemini_model).text,
                            compra_key,
                            request_map,
                            offers.get(compra_key, []),
                            documents.get(compra_key, []),
                            must_agree,
                            taken.get(compra_key),
                        )
                    except ValueError:
                        stats.errors += 1
                        continue
                    stats.answered += 1
                    stats.rejected += answer.rejected
                    confirmed.extend(answer.confirmed)
                    not_there.extend(answer.not_there)
                    matches.extend(_match_row(m) for m in answer.matches)
                stats.matches += len(matches)
                stats.confirmed += len(confirmed)
                stats.not_there += len(not_there)
                repo.apply_model_matches(STAGE_MODEL, matches, confirmed, not_there, SEM_PAR, NOT_THERE)
                repo.commit()
            stats.seconds = time.perf_counter() - started
            repo.finish_run(run_id, stats.as_dict())
        return stats

    def _submit(
        self,
        client: Any,
        repo: Any,
        min_interest: float,
        compra_keys: Sequence[str] | None,
        limit: int | None,
        stats: ModelMatchStats,
        send: bool = True,
    ) -> None:
        """Monta os pedidos das compras com preco em aberto e os envia. O preco que nenhum
        documento pode confirmar nao entra em pedido: ganha um registro `pulado`, sem
        custo. Com `send=False` so faz essa parte sem custo (e conta em `stats.planned`
        quantos pedidos seriam enviados): e o que a etapa roda mesmo sem verba."""
        max_attempts = self.config.extraction_max_attempts
        open_by_compra = repo.open_match_offers(compra_keys, max_attempts)
        keys = sorted(open_by_compra)[:limit] if limit is not None else sorted(open_by_compra)
        stats.compras = len(keys)
        must_agree = category_files.must_agree()
        batch: list[tuple[MatchRequest, int]] = []
        size = 0
        for start in range(0, len(keys), COMPRAS_PER_BATCH):
            chunk = keys[start : start + COMPRAS_PER_BATCH]
            offers, documents = repo.match_inputs(min_interest, chunk)
            stored = repo.match_request_rows(chunk)
            skipped: list[dict[str, Any]] = []
            for key in chunk:
                status = open_by_compra[key]
                open_offers = [o for o in offers.get(key, []) if o.key in status]
                stats.open_offers += len(open_offers)
                requests = build_requests(key, open_offers, documents.get(key, []), status, must_agree)
                stats.skipped += 0 if requests else 1
                # Parte de cada pedido: primeiro as dos pedidos com erro que ainda podem
                # voltar (a contagem de tentativas continua), depois numeros novos.
                rows = stored.get(key, [])
                attempts = {part: tries for part, _, tries in rows}
                retry = sorted(
                    part
                    for part, state, tries in rows
                    if state == ExtractionStatus.ERRO and (max_attempts is None or tries < max_attempts)
                )
                free = (n for n in range(len(rows) + len(requests) + 2) if n not in attempts)
                stats.planned += len(requests)
                for request in requests if send else ():
                    part = retry.pop(0) if retry else next(free)
                    batch.append((replace(request, part=part), attempts.get(part, 0)))
                    size += len(request.prompt)
                    if len(batch) >= MAX_REQUESTS_PER_BATCH or size >= MAX_BATCH_CHARS:
                        self._send(client, repo, batch, stats)
                        batch, size = [], 0
                if send:
                    repo.delete_match_requests(key, retry)  # o que eles pediam foi nos pedidos acima
                sent = {(o[0], o[1]) for request in requests for o in request.request_map["offers"]}
                left = [(o.numero_item, o.sequencial_resultado) for o in open_offers]
                # preco em aberto que nem entra mais no casamento (o item saiu do escopo)
                known = {o.key for o in open_offers}
                left += [(item, seq) for (_, item, seq) in status if (key, item, seq) not in known]
                left = [pair for pair in left if pair not in sent]
                if left:  # nenhum documento pode confirmar: fica registrado, sem custo
                    skipped.append(
                        {
                            "compra_key": key,
                            "part": next(free),
                            "stage": STAGE_MODEL,
                            "status": MATCH_REQUEST_SKIPPED,
                            "error": None,
                            "attempts": 0,
                            "batch_name": None,
                            "request_map": {"offers": [list(pair) for pair in left], "docs": []},
                        }
                    )
                    stats.skipped_offers += len(left)
            repo.upsert_match_requests(skipped)
            repo.commit()
        if batch:
            self._send(client, repo, batch, stats)

    def _send(self, client: Any, repo: Any, batch: Sequence[tuple[MatchRequest, int]], stats: ModelMatchStats) -> None:
        folder = Path(self.config.files_dir) / "_lotes"
        folder.mkdir(parents=True, exist_ok=True)
        jsonl = folder / f"casamento-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%f}.jsonl"
        try:
            with jsonl.open("w", encoding="utf-8") as fh:
                for request, attempts in batch:
                    cap = output_cap(self.config.gemini_max_output_tokens, attempts)
                    body = client.batch_text_request(request.prompt, MATCH_SCHEMA, cap)
                    fh.write(json.dumps({"key": f"{request.compra_key}|{request.part}", "request": body}) + "\n")
            display = f"{REMOTE_PREFIX}{jsonl.stem}"
            name = client.create_batch(client.upload_jsonl(jsonl, display), display)
        finally:
            jsonl.unlink(missing_ok=True)
        repo.upsert_match_requests(
            [
                {
                    "compra_key": request.compra_key,
                    "part": request.part,
                    "stage": STAGE_MODEL,
                    "status": ExtractionStatus.ENVIADO,
                    "error": None,
                    "attempts": attempts + 1,
                    "batch_name": name,
                    "request_map": request.request_map,
                }
                for request, attempts in batch
            ]
        )
        repo.commit()
        stats.requests += len(batch)

    def _collect(
        self,
        client: Any,
        repo: Any,
        min_interest: float,
        name: str,
        requests: dict[tuple[str, int], dict[str, Any]],
        stats: ModelMatchStats,
    ) -> None:
        state = client.get_batch(name)
        if not state.done:
            return
        waiting = dict(requests)
        results: dict[tuple[str, int], tuple[Any, str | None]] = {}
        if state.succeeded:
            for text_key, result, error in client.batch_results(state.responses_file):
                compra_key, _, part = text_key.rpartition("|")
                key = (compra_key, int(part)) if part.isdigit() else None
                if key in waiting:
                    results[key] = (result, error)
            missing = "sem resposta no lote"
        else:
            missing = f"lote {state.state or 'sem estado'}: {state.error or 'sem resultado'}"
        keys = sorted({key for key, _ in waiting})
        for start in range(0, len(keys), COMPRAS_PER_BATCH):
            chunk = keys[start : start + COMPRAS_PER_BATCH]
            offers, documents = repo.match_inputs(min_interest, chunk)
            must_agree = category_files.must_agree()
            taken = repo.unique_rule_lines(chunk)
            rows: list[dict[str, Any]] = []
            matches: list[dict[str, Any]] = []
            confirmed: list[tuple[str, int, int]] = []
            not_there: list[tuple[str, int, int]] = []
            for (compra_key, part), request_map in waiting.items():
                if compra_key not in chunk:
                    continue
                # request_map vai junto: o INSERT do upsert confere o NOT NULL antes do conflito
                row: dict[str, Any] = {
                    "compra_key": compra_key,
                    "part": part,
                    "stage": STAGE_MODEL,
                    "request_map": request_map,
                }
                result, error = results.get((compra_key, part), (None, missing))
                if result is None:
                    rows.append(row | {"status": ExtractionStatus.ERRO, "error": str(error)[:500]})
                    stats.errors += 1
                    continue
                cost = extraction_cost_usd(
                    self.config.gemini_model, result.input_tokens, result.output_tokens, result.thought_tokens, batch=True
                )
                row |= {
                    "model": result.model,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "thought_tokens": result.thought_tokens,
                    "cost_usd": None if cost is None else Decimal(f"{cost:.6f}"),
                    "raw": _no_nul(result.raw),
                }
                stats.input_tokens += result.input_tokens
                stats.output_tokens += result.output_tokens + result.thought_tokens
                stats.cost_usd += cost or 0.0
                try:
                    answer = parse_answer(
                        result.text,
                        compra_key,
                        request_map,
                        offers.get(compra_key, []),
                        documents.get(compra_key, []),
                        must_agree,
                        taken.get(compra_key),
                    )
                except ValueError as exc:
                    rows.append(row | {"status": ExtractionStatus.ERRO, "error": f"{exc} [{result.status}]"[:500]})
                    stats.errors += 1
                    continue
                rows.append(row | {"status": ExtractionStatus.OK, "error": None})
                stats.answered += 1
                stats.rejected += answer.rejected
                stats.matches += len(answer.matches)
                confirmed.extend(answer.confirmed)
                not_there.extend(answer.not_there)
                matches.extend(_match_row(m) for m in answer.matches)
            stats.confirmed += len(confirmed)
            stats.not_there += len(not_there)
            repo.apply_model_matches(STAGE_MODEL, matches, confirmed, not_there, SEM_PAR, NOT_THERE)
            repo.upsert_match_requests(rows)
            repo.commit()
        if state.input_file:
            try:
                client.delete_file(state.input_file)
            except GeminiError as exc:
                logger.warning("nao apagou %s: %s", state.input_file, exc)


def _match_row(match: Any, stage: str = STAGE_MODEL) -> dict[str, Any]:
    return {
        "compra_key": match.offer[0],
        "numero_item": match.offer[1],
        "sequencial_resultado": match.offer[2],
        "documento_tipo": match.document[0],
        "documento_id": match.document[1],
        "sequencial_documento": match.document[2],
        "extracted_index": match.extracted_index,
        "method": match.method,
        "kind": match.kind,
        "stage": stage,
        "confidence": match.confidence,
        "price_check": match.price_check,
        "quantity_check": match.quantity_check,
        "weak_reason": match.weak_reason,
        "pdf_unit_price": None if match.pdf_unit is None else _money(match.pdf_unit),
    }


def _money(value: float) -> Decimal | None:
    """As 4 casas da coluna; None para o numero que nao cabe nela."""
    if value != value or abs(value) >= 1e14:
        return None
    return Decimal(f"{value:.4f}")


def render_model_match_summary(console: Console, stats: ModelMatchStats) -> None:
    table = Table(title=f"Resumo - casamento com modelo ({stats.model}, lote)")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    table.add_row("Compras com preco em aberto", f"{stats.compras:,}")
    table.add_row("    sem documento que sirva (nao enviadas)", f"{stats.skipped:,}")
    table.add_row("Precos em aberto", f"{stats.open_offers:,}")
    table.add_row("Pedidos enviados nesta execucao", f"{stats.requests:,}")
    table.add_row("Pedidos respondidos", f"{stats.answered:,}")
    table.add_row("Pedidos com erro", f"{stats.errors:,}")
    table.add_row("Precos que passaram a casado", f"{stats.confirmed:,}")
    table.add_row("Precos que o modelo diz nao constar", f"{stats.not_there:,}")
    table.add_row("Ligacoes gravadas", f"{stats.matches:,}")
    table.add_row("Ligacoes recusadas na conferencia", f"{stats.rejected:,}")
    table.add_row("Tokens de entrada", f"{stats.input_tokens:,}")
    table.add_row("Tokens de saida", f"{stats.output_tokens:,}")
    table.add_row("Custo (preco de lote, 50%)", f"US$ {stats.cost_usd:.4f}")
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)
