"""Fase 8: carrega o catalogo federal e classifica nele as descricoes dos itens.

Dois comandos:
  carregar  le os arquivos do catalogo (parquet do dados abertos de compras) e grava os
            itens ativos e as classes. Sem custo.
  classificar  um comando so, retomavel: cria a fila de descricoes, calcula os vetores
            que faltam (classes do catalogo e descricoes), monta os candidatos, envia ao
            Gemini em lote, espera e grava classe e item.

A versao de producao e a do Gemini. A variante temporaria do OpenRouter (2026-11-28), que
trocava so o provedor dos vetores e das respostas, esta em `avulsos/temporarios_openrouter/`.

Sem GPU: a busca por palavras e TF-IDF do scikit-learn e a busca por sentido e um
produto de matrizes no numpy. Regras e textos em `catalog_rules`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
from rich.console import Console
from rich.table import Table

from .catalog_rules import (
    CATALOG_SCHEMA,
    LEXICAL_POOL,
    MATERIAL,
    MAX_ITEMS,
    SERVICO,
    build_prompt,
    catalog_tipo,
    class_quota,
    class_text,
    embedding_cost_usd,
    merge_ranked,
    pack_vector,
    parse_choice,
    plain,
    query_text,
)
from .file_rules import extraction_cost_usd, output_cap
from .files import REMOTE_PREFIX, ItemExtractor, _no_nul, _Stage
from .gemini import GeminiError
from .models import ExtractionStatus
from .pipeline import make_progress

logger = logging.getLogger(__name__)

CATALOG_DATASET = "catalogo_itens"
CANDIDATE_BATCH = 200  # descricoes por rodada da busca (memoria: 200 x catalogo inteiro)
MAX_REQUESTS_PER_BATCH = 5000
BATCH_OUTPUT_TOKENS = 256  # a resposta sao tres campos curtos
ITEMS_PER_CLASS = 2  # itens que cada classe candidata leva ao modelo


# --- carga do catalogo ------------------------------------------------------------


def read_catalog(materials: Path, services: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parquets do catalogo -> (itens ativos, classes). Material: classe = PDM. Servico:
    classe = classe do CATSER (ou o grupo, quando o servico nao tem classe)."""
    import pyarrow.parquet as pq

    items: list[dict[str, Any]] = []
    classes: dict[tuple[str, int], dict[str, Any]] = {}

    def add(tipo: str, code: Any, text: Any, class_code: Any, name: Any, context: str) -> None:
        if code is None or class_code is None or not str(text or "").strip() or class_code != class_code:
            return
        key = (tipo, int(class_code))
        items.append({"tipo": tipo, "codigo": int(code), "descricao": str(text).strip(), "class_code": key[1]})
        row = classes.setdefault(
            key, {"tipo": tipo, "class_code": key[1], "name": str(name).strip(), "context": context, "item_count": 0}
        )
        row["item_count"] += 1

    for row in pq.read_table(materials).to_pylist():
        if row.get("statusItem"):
            context = f"{row.get('nomeClasse') or ''}; {row.get('nomeGrupo') or ''}"
            add(MATERIAL, row["codigoItem"], row["descricaoItem"], row["codigoPdm"], row["nomePdm"], context)
    for row in pq.read_table(services).to_pylist():
        if not row.get("statusServico"):
            continue
        has_class = row.get("codigoClasse") == row.get("codigoClasse") and row.get("codigoClasse") is not None
        code, name = (
            (row["codigoClasse"], row["nomeClasse"]) if has_class else (row["codigoGrupo"], row["nomeGrupo"])
        )
        context = f"{row.get('nomeGrupo') or ''}; {row.get('nomeDivisao') or ''}"
        add(SERVICO, row["codigoServico"], row["nomeServico"], code, name, context)
    seen: set[tuple[str, int]] = set()
    unique = [i for i in items if (i["tipo"], i["codigo"]) not in seen and not seen.add((i["tipo"], i["codigo"]))]
    return unique, list(classes.values())


class CatalogLoader(_Stage):
    def run(self, materials: Path, services: Path) -> dict[str, int]:
        items, classes = read_catalog(materials, services)
        with self.repository_factory() as repo:
            repo.replace_catalog(items, classes)
            repo.commit()
            return repo.catalog_counts()


# --- classificacao ------------------------------------------------------------------


@dataclass
class CatalogStats:
    model: str = ""
    seeded: int = 0
    class_vectors: int = 0
    description_vectors: int = 0
    embedding_tokens: int = 0
    requests: int = 0
    answered: int = 0
    errors: int = 0
    with_class: int = 0
    with_item: int = 0
    rejected: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in vars(self).items()}


class _Index:
    """O catalogo na memoria, pronto para as tres buscas."""

    def __init__(self, items: Sequence[Any], classes: Sequence[Any]) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer

        def tfidf() -> Any:
            return TfidfVectorizer(sublinear_tf=True, dtype=np.float32, token_pattern=r"[a-z0-9]{2,}")

        self.item_keys = [(tipo, code) for tipo, code, _, _ in items]
        self.item_class = [(tipo, int(class_code)) for tipo, _, class_code, _ in items]
        self.item_words = tfidf()
        self.item_matrix = self.item_words.fit_transform(plain(text) for _, _, _, text in items)
        self.class_keys = [(c[0], c[1]) for c in classes]
        self.class_info = {(c[0], c[1]): (c[2], c[3]) for c in classes}
        self.name_words = tfidf()
        self.name_matrix = self.name_words.fit_transform(plain(c[2]) for c in classes)
        ready = [n for n, c in enumerate(classes) if c[4]]
        self.vector_rows = np.array(ready, dtype=np.int64)
        self.class_matrix = (
            np.frombuffer(b"".join(classes[n][4] for n in ready), dtype="<f4").reshape(len(ready), -1)
            if ready
            else None
        )
        self.is_service = {
            "items": np.array([tipo == SERVICO for tipo, _ in self.item_keys]),
            "classes": np.array([tipo == SERVICO for tipo, _ in self.class_keys]),
        }
        members: dict[tuple[str, int], list[int]] = {}
        for n, key in enumerate(self.item_class):
            members.setdefault(key, []).append(n)
        self.class_items = {key: np.array(idx) for key, idx in members.items()}

    def candidates(self, rows: Sequence[Any]) -> list[dict[str, list[list[Any]]]]:
        """Candidatos de cada linha (norm, descricao, material_ou_servico, embedding, ...)."""
        texts = [plain(r[1]) for r in rows]
        by_item = (self.item_words.transform(texts) @ self.item_matrix.T).toarray()
        by_name = (self.name_words.transform(texts) @ self.name_matrix.T).toarray()
        by_sense = np.full((len(rows), len(self.class_keys)), -1.0, dtype=np.float32)
        if self.class_matrix is not None:
            queries = np.frombuffer(b"".join(r[3] for r in rows), dtype="<f4").reshape(len(rows), -1)
            by_sense[:, self.vector_rows] = queries @ self.class_matrix.T
        out = []
        for n, row in enumerate(rows):
            keys: list[tuple[str, int]] = []
            for tipo, quota in class_quota(catalog_tipo(row[2])).items():
                service = tipo == SERVICO
                items = np.where(self.is_service["items"] == service, by_item[n], 0.0)
                classes = self.is_service["classes"] == service
                top_items = [i for i in _top(items, LEXICAL_POOL) if items[i] > 0]
                names = np.where(classes, by_name[n], 0.0)
                rankings = [
                    list(dict.fromkeys(self.item_class[i] for i in top_items)),
                    [self.class_keys[i] for i in _top(np.where(classes, by_sense[n], -1.0), quota) if by_sense[n, i] > -1],
                    [self.class_keys[i] for i in _top(names, quota) if names[i] > 0],
                ]
                keys.extend(merge_ranked(rankings, quota))
            # De cada classe candidata, os itens que mais repetem palavras da descricao:
            # a classe achada pelo sentido ou pelo nome tambem precisa de itens para o modelo olhar.
            scored: list[tuple[float, int]] = []
            for key in keys:
                idx = self.class_items.get(key)
                if idx is None:
                    continue
                best = idx[np.argsort(-by_item[n, idx])[:ITEMS_PER_CLASS]]
                scored.extend((float(by_item[n, i]), int(i)) for i in best if by_item[n, i] > 0)
            chosen = [i for _, i in sorted(scored, reverse=True)[:MAX_ITEMS]]
            out.append(
                {
                    "classes": [list(key) for key in keys],
                    "items": [[*self.item_keys[i], self.item_class[i][1]] for i in chosen],
                }
            )
        return out


def _top(scores: Any, size: int) -> Any:
    """Indices dos `size` maiores, do maior para o menor."""
    size = min(size, len(scores))
    part = np.argpartition(-scores, size - 1)[:size]
    return part[np.argsort(-scores[part])]


class NearestItems:
    """Item do catalogo mais parecido com uma descricao, DENTRO da classe ja escolhida.

    Serve a descricao que ficou com classe e sem item: o modelo so viu alguns itens de
    cada classe e respondeu que nenhum era compativel. Aqui nao ha modelo nem custo: e a
    busca por palavras (TF-IDF de palavras e pares) entre todos os itens da classe. O
    resultado e uma aproximacao (o item mais proximo, nao um item equivalente); quando
    nenhuma palavra bate, vale o item de descricao mais curta, o mais generico da classe.
    """

    def __init__(self, class_items: dict[tuple[str, int], list[tuple[int, str]]]) -> None:
        self._items = class_items
        self._fitted: dict[tuple[str, int], Any] = {}
        self._cache: dict[tuple[str, int, str], tuple[int, str, float] | None] = {}

    def pick(self, tipo: str, class_code: int, description: str | None) -> tuple[int, str, float] | None:
        """(codigo, descricao do item, semelhanca de 0 a 1), ou None se a classe nao tem item."""
        items = self._items.get((tipo, class_code))
        if not items:
            return None
        query = plain(description)
        key = (tipo, class_code, query)
        if key not in self._cache:
            self._cache[key] = self._pick(tipo, class_code, items, query)
        return self._cache[key]

    def _pick(self, tipo: str, class_code: int, items: list[tuple[int, str]], query: str) -> tuple[int, str, float]:
        from sklearn.feature_extraction.text import TfidfVectorizer

        generic = min(items, key=lambda item: (len(item[1]), item[0]))
        if len(items) == 1 or not query:
            return (*generic, 0.0)
        if (tipo, class_code) not in self._fitted:
            vectorizer = TfidfVectorizer(
                sublinear_tf=True, dtype=np.float32, token_pattern=r"[a-z0-9]{2,}", ngram_range=(1, 2)
            )
            try:
                matrix = vectorizer.fit_transform([plain(text) for _, text in items])
            except ValueError:  # nenhuma palavra em nenhum item
                matrix = None
            self._fitted[(tipo, class_code)] = (vectorizer, matrix)
        vectorizer, matrix = self._fitted[(tipo, class_code)]
        if matrix is None:
            return (*generic, 0.0)
        scores = (matrix @ vectorizer.transform([query]).T).toarray().ravel()
        best = int(np.argmax(scores))
        if scores[best] <= 0:
            return (*generic, 0.0)
        return (*items[best], float(scores[best]))


class CatalogClassifier(_Stage):
    """Versao de producao: vetores e escolha pelo Gemini, a escolha em lote (metade do
    preco). A variante do OpenRouter (em `avulsos/`) trocava so de onde vem os vetores e as respostas."""

    _default_client = staticmethod(ItemExtractor._default_client)
    embed_batch = 100  # limite da API do Gemini por chamada

    @property
    def embedding_model(self) -> str:
        return self.config.catalog_embedding_model

    @property
    def model(self) -> str:
        return self.config.gemini_model

    def run(
        self,
        min_interest: float,
        compra_keys: Sequence[str] | None = None,
        limit: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> CatalogStats:
        """Classifica as descricoes dos itens de interesse (`compra_keys` restringe a uma
        fatia). `limit` e para piloto: cria no maximo N descricoes novas e pede ao modelo
        no maximo N nesta execucao. Retomavel."""
        stats = CatalogStats(model=self.model)
        started = time.perf_counter()
        self._limit = limit
        with self.repository_factory() as repo:
            run_id = repo.start_run(CATALOG_DATASET)
            try:
                stats.seeded = repo.seed_catalog_matches(min_interest, compra_keys, limit)
                repo.commit()
                with self.client_factory(self.config) as client, make_progress(self.console) as progress:
                    self._embed_classes(client, repo, stats, progress)
                    self._embed_descriptions(client, repo, stats, progress)
                    self._classify(client, repo, stats, progress, sleep)
            finally:
                repo.rollback()
                stats.seconds = time.perf_counter() - started
                repo.finish_run(run_id, stats.as_dict())
        return stats

    # --- vetores ---

    class_text = staticmethod(class_text)
    query_text = staticmethod(query_text)

    def _embed_texts(self, client: Any, texts: Sequence[str]) -> tuple[list[list[float]], int, float]:
        """(vetores, tokens, custo em US$) de ate `embed_batch` textos."""
        vectors, tokens = client.embed_texts(texts, self.embedding_model, self.config.catalog_embedding_dims)
        return vectors, tokens, embedding_cost_usd(self.embedding_model, tokens) or 0.0

    def _embed(self, client: Any, texts: Sequence[str], stats: CatalogStats) -> list[bytes]:
        vectors, tokens, cost = self._embed_texts(client, texts)
        stats.embedding_tokens += tokens
        stats.cost_usd += cost
        return [pack_vector(v) for v in vectors]

    def _embed_classes(self, client: Any, repo: Any, stats: CatalogStats, progress: Any) -> None:
        missing = repo.catalog_classes(self.embedding_model, missing=True)
        if not missing:
            return
        task = progress.add_task("Vetores do catalogo (classes)", total=len(missing), detail="")
        for start in range(0, len(missing), self.embed_batch):
            chunk = missing[start : start + self.embed_batch]
            vectors = self._embed(client, [self.class_text(c[2], c[3]) for c in chunk], stats)
            repo.save_class_embeddings(
                [
                    {"tipo": c[0], "class_code": c[1], "name": c[2], "embedding": v, "embedding_model": self.embedding_model}
                    for c, v in zip(chunk, vectors)
                ]
            )
            repo.commit()
            stats.class_vectors += len(chunk)
            progress.update(task, advance=len(chunk), detail=f"US$ {stats.cost_usd:.3f}")

    def _embed_descriptions(self, client: Any, repo: Any, stats: CatalogStats, progress: Any) -> None:
        missing = repo.catalog_matches_to_embed(self.embedding_model)
        if not missing:
            return
        task = progress.add_task("Vetores das descricoes", total=len(missing), detail="")
        for start in range(0, len(missing), self.embed_batch):
            chunk = missing[start : start + self.embed_batch]
            vectors = self._embed(client, [self.query_text(row[1]) for row in chunk], stats)
            repo.upsert_catalog_matches(
                [
                    {"descricao_norm": row[0], "descricao": row[1], "embedding": v, "embedding_model": self.embedding_model}
                    for row, v in zip(chunk, vectors)
                ]
            )
            repo.commit()
            stats.description_vectors += len(chunk)
            progress.update(task, advance=len(chunk), detail=f"US$ {stats.cost_usd:.3f}")

    # --- escolha, em lote ---

    def _classify(
        self, client: Any, repo: Any, stats: CatalogStats, progress: Any, sleep: Callable[[float], None]
    ) -> None:
        self._submit(client, repo, stats, progress)
        self._watch(client, repo, stats, progress, sleep)

    def _requests(self, repo: Any, progress: Any, label: str) -> Iterator[list[tuple[Any, dict[str, Any], str]]]:
        """Blocos de (linha, candidatos, pedido) das descricoes que esperam resposta."""
        rows = repo.catalog_matches_to_send(self.config.extraction_max_attempts)[: getattr(self, "_limit", None)]
        if not rows:
            return
        task = progress.add_task(label, total=len(rows), detail="lendo o catalogo")
        index = _Index(repo.catalog_items(), repo.catalog_classes())
        for start in range(0, len(rows), CANDIDATE_BATCH):
            chunk = rows[start : start + CANDIDATE_BATCH]
            found = index.candidates(chunk)
            texts = repo.catalog_item_descriptions({(i[0], i[1]) for c in found for i in c["items"]})
            yield [(row, candidates, build_request(row, candidates, index, texts)) for row, candidates in zip(chunk, found)]
            progress.update(task, advance=len(chunk), detail=self._progress_detail())

    def _progress_detail(self) -> str:
        return "montando pedidos"

    def _submit(self, client: Any, repo: Any, stats: CatalogStats, progress: Any) -> None:
        batch: list[tuple[Any, dict[str, Any], str]] = []
        for jobs in self._requests(repo, progress, "Candidatos e envio"):
            batch.extend(jobs)
            if len(batch) >= MAX_REQUESTS_PER_BATCH:
                self._send(client, repo, batch, stats)
                batch = []
        if batch:
            self._send(client, repo, batch, stats)

    def _send(self, client: Any, repo: Any, batch: Sequence[tuple[Any, dict[str, Any], str]], stats: CatalogStats) -> None:
        folder = Path(self.config.files_dir) / "_lotes"
        folder.mkdir(parents=True, exist_ok=True)
        jsonl = folder / f"catalogo-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%f}.jsonl"
        try:
            with jsonl.open("w", encoding="utf-8") as fh:
                for n, (row, _, prompt) in enumerate(batch):
                    cap = output_cap(BATCH_OUTPUT_TOKENS, row[4])
                    body = client.batch_text_request(prompt, CATALOG_SCHEMA, cap)
                    fh.write(json.dumps({"key": str(n), "request": body}) + "\n")
            display = f"{REMOTE_PREFIX}{jsonl.stem}"
            name = client.create_batch(client.upload_jsonl(jsonl, display), display)
        finally:
            jsonl.unlink(missing_ok=True)
        repo.upsert_catalog_matches(
            [
                {
                    "descricao_norm": row[0],
                    "descricao": row[1],
                    # a posicao no lote e a chave da resposta: a descricao e longa demais para isso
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

    def _watch(self, client: Any, repo: Any, stats: CatalogStats, progress: Any, sleep: Callable[[float], None]) -> None:
        pending = repo.pending_catalog_batches()
        if not pending:
            return
        task = progress.add_task("Respostas do modelo", total=sum(len(v) for v in pending.values()), detail="")
        while pending:
            for name, rows in pending.items():
                before = stats.answered + stats.errors
                self._collect(client, repo, name, rows, stats)
                progress.update(task, advance=stats.answered + stats.errors - before)
            pending = repo.pending_catalog_batches()
            progress.update(task, detail=_result_detail(stats))
            if pending:
                sleep(self.config.extraction_batch_poll_seconds)

    def _collect(self, client: Any, repo: Any, name: str, rows: dict[str, dict[str, Any]], stats: CatalogStats) -> None:
        state = client.get_batch(name)
        if not state.done:
            return
        by_key = {row["candidates"]["key"]: (norm, row) for norm, row in rows.items()}
        results: dict[str, tuple[Any, str | None]] = {}
        if state.succeeded:
            for key, result, error in client.batch_results(state.responses_file):
                if key in by_key:
                    results[key] = (result, error)
            missing = "sem resposta no lote"
        else:
            missing = f"lote {state.state or 'sem estado'}: {state.error or 'sem resultado'}"
        class_names = repo.catalog_class_names()
        records: list[dict[str, Any]] = []
        for key, (norm, row) in by_key.items():
            record: dict[str, Any] = {"descricao_norm": norm, "descricao": row["descricao"]}
            result, error = results.get(key, (None, missing))
            if result is None:
                records.append(record | {"status": ExtractionStatus.ERRO, "error": str(error)[:500]})
                continue
            cost = extraction_cost_usd(
                self.model, result.input_tokens, result.output_tokens, result.thought_tokens, batch=True
            )
            record |= {
                "model": result.model,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens + result.thought_tokens,
                "cost_usd": None if cost is None else Decimal(f"{cost:.6f}"),
                "raw": _no_nul(result.raw),
            }
            try:
                records.append(record | choice_fields(result.text, row["candidates"], class_names))
            except ValueError as exc:
                records.append(record | {"status": ExtractionStatus.ERRO, "error": f"{exc} [{result.status}]"[:500]})
        for record in records:
            account(record, stats)
        for start in range(0, len(records), 500):
            repo.upsert_catalog_matches(records[start : start + 500])
            repo.commit()
        if state.input_file:
            try:
                client.delete_file(state.input_file)
            except GeminiError as exc:
                logger.warning("nao apagou %s: %s", state.input_file, exc)


def account(record: dict[str, Any], stats: CatalogStats) -> None:
    """Soma uma resposta gravada nas estatisticas."""
    stats.input_tokens += record.get("input_tokens") or 0
    stats.output_tokens += record.get("output_tokens") or 0
    stats.cost_usd += float(record.get("cost_usd") or 0)
    if record["status"] != ExtractionStatus.OK:
        stats.errors += 1
        return
    stats.answered += 1
    stats.rejected += len(record["error"].split("; ")) if record.get("error") else 0
    stats.with_class += record["class_code"] is not None
    stats.with_item += record["item_code"] is not None


def _result_detail(stats: CatalogStats) -> str:
    share = f"{100 * stats.with_item / stats.answered:.0f}%" if stats.answered else "-"
    return (
        f"com classe {stats.with_class}  com item {stats.with_item} ({share})  "
        f"US$ {stats.cost_usd:.2f}  erros {stats.errors}"
    )


def build_request(row: Any, candidates: dict[str, list[list[Any]]], index: _Index, texts: dict[tuple[str, int], str]) -> str:
    """Pedido de uma descricao: (norm, descricao, material_ou_servico, ...) e seus candidatos."""
    classes = []
    for tipo, code in candidates["classes"]:
        name, context = index.class_info.get((tipo, code), ("", ""))
        classes.append({"cod": code, "nome": name, "grupo": context})
    items = [
        {"cod": code, "classe": class_code, "desc": texts.get((tipo, code), "")}
        for tipo, code, class_code in candidates["items"]
    ]
    return build_prompt(row[1], catalog_tipo(row[2]), classes, items)


def choice_fields(
    text: str, candidates: dict[str, list[list[Any]]], class_names: dict[tuple[str, int], str]
) -> dict[str, Any]:
    """Resposta do modelo -> colunas do resultado. ValueError se nao for o JSON pedido."""
    # Um pedido procura num catalogo so, ou nos dois quando o PNCP nao diz o tipo; codigo
    # de classe repetido entre os dois catalogos fica com o primeiro candidato.
    class_tipo = {code: tipo for tipo, code in reversed(candidates["classes"])}
    item_class = {code: class_code for _, code, class_code in candidates["items"]}
    choice = parse_choice(text, list(class_tipo), item_class)
    tipo = class_tipo.get(choice.class_code) if choice.class_code is not None else None
    return {
        "status": ExtractionStatus.OK,
        "error": "; ".join(choice.rejected) or None,
        "catalog_tipo": tipo,
        "class_code": choice.class_code,
        "class_name": class_names.get((tipo, choice.class_code)) if tipo else None,
        "item_code": choice.item_code,
        "confidence": choice.confidence,
    }


def render_catalog_summary(console: Console, stats: CatalogStats) -> None:
    table = Table(title=f"Resumo - classificacao no catalogo ({stats.model})")
    table.add_column("Metrica")
    table.add_column("Valor", justify="right")
    table.add_row("Descricoes novas na fila", f"{stats.seeded:,}")
    table.add_row("Vetores calculados: classes do catalogo", f"{stats.class_vectors:,}")
    table.add_row("Vetores calculados: descricoes", f"{stats.description_vectors:,}")
    table.add_row("    tokens dos vetores", f"{stats.embedding_tokens:,}")
    table.add_row("Pedidos ao modelo", f"{stats.requests:,}")
    table.add_row("Respondidos", f"{stats.answered:,}")
    if stats.answered:
        table.add_row("    com classe", f"{stats.with_class:,} ({100 * stats.with_class / stats.answered:.1f}%)")
        table.add_row("    com item", f"{stats.with_item:,} ({100 * stats.with_item / stats.answered:.1f}%)")
    table.add_row("Com erro", f"{stats.errors:,}")
    table.add_row("Codigos recusados na conferencia", f"{stats.rejected:,}")
    table.add_row("Tokens de entrada (modelo)", f"{stats.input_tokens:,}")
    table.add_row("Tokens de saida (modelo)", f"{stats.output_tokens:,}")
    table.add_row("Custo (vetores + modelo)", f"US$ {stats.cost_usd:.4f}")
    table.add_row("Tempo", f"{stats.seconds:.1f}s")
    console.print(table)
