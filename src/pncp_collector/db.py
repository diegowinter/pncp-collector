"""Conexao com o Postgres e escrita em lote (upsert)."""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Sequence
from itertools import groupby
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    Engine,
    Text,
    bindparam,
    case,
    cast,
    create_engine,
    delete,
    func,
    null,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings, settings as default_settings
from .ids import parse_compra_key, url_publica_compra
from .item_rules import normalize_descricao

from .detail_rules import parse_interest_threshold
from .extraction_rules import ignored_indexes
from .file_rules import Route, next_route, select_files_to_read
from .match_rules import CASADO, FRACO, GRUPO, NO_DOCUMENT, NO_FILE, PENDENTE, STAGE_RULES, Document, Offer
from .models import (
    Arquivo,
    Ata,
    Base,
    CategoryRow,
    CategoryStatus,
    CollectionDay,
    CatalogClass,
    CatalogItem,
    CollectionDayProgress,
    CollectionRun,
    Compra,
    Contrato,
    DetailStatus,
    DownloadStatus,
    ExtractionStatus,
    FileExtraction,
    ITEM_INTEREST_THRESHOLD_KEY,
    Item,
    ItemCatalogMatch,
    ItemLabel,
    ItemMatch,
    ItemMatchRequest,
    MATCH_REQUEST_SKIPPED,
    ItemMatchStatus,
    ItemResultado,
    ItemsStatus,
    LabelStatus,
    ResultsStatus,
    ScopeLabel,
    Setting,
    TriageStatus,
)


# Parametros de conexao do psycopg/libpq. Keepalive TCP: A varredura passa minutos sem tocar o
# banco enquanto espera a API, e um Postgres remoto atras de NAT/firewall/
# balanceador derruba conexao ociosa sem avisar: o cliente so descobre na
# proxima escrita, com "could not receive data from server: Connection timed
# out". Com keepalive o socket e sondado a cada 60 s e declarado morto em
# ~50 s de silencio, e o mapeamento do NAT nao expira.
KEEPALIVE_ARGS = {
    "keepalives": 1,
    "keepalives_idle": 60,
    "keepalives_interval": 10,
    "keepalives_count": 5,
    "connect_timeout": 30,
    # Sem prepared statements. O psycopg prepara toda query repetida 5 vezes e
    # guarda ate 100 delas, com o texto inteiro como chave; os inserts de ate
    # 500 linhas x ~40 colunas da fase 1 tem ~1 MB de texto cada e mudam de
    # forma a cada pagina (numero de linhas), entao o cache so gasta memoria
    # aqui e no servidor, sem reaproveitar nada.
    "prepare_threshold": None,
}

# Conexao e devolvida ao pool e recriada depois disto (segundos), antes que um
# limite de idade do lado do servidor a derrube no meio de uma transacao.
POOL_RECYCLE_SECONDS = 1800


def build_engine(config: Settings | None = None) -> Engine:
    config = config or default_settings
    return create_engine(
        config.database_url,
        pool_pre_ping=True,
        pool_recycle=POOL_RECYCLE_SECONDS,
        connect_args=dict(KEEPALIVE_ARGS),
        future=True,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def create_schema(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def drop_schema(engine: Engine) -> None:
    Base.metadata.drop_all(engine)


def sync_categories(session: Session, hashes: dict[str, str]) -> dict[str, list[str]]:
    """Alinha a tabela `categories` com os arquivos de categoria. `hashes` e
    nome -> md5 do TOML (so as de interesse, sem `outros`).

    Categoria com arquivo e sem linha entra como `rascunho`; a que mudou de arquivo tem o
    `config_hash` atualizado. O ESTADO nunca e mexido aqui, e linha sem arquivo fica como
    esta (so e devolvida em `orphans`, para o aviso). Nao faz commit."""
    rows = {row.name: row for row in session.scalars(select(CategoryRow))}
    report: dict[str, list[str]] = {"created": [], "changed": [], "orphans": []}
    for name, config_hash in hashes.items():
        row = rows.get(name)
        if row is None:
            session.add(CategoryRow(name=name, status=CategoryStatus.RASCUNHO, config_hash=config_hash))
            report["created"].append(name)
        elif row.config_hash != config_hash:
            if row.config_hash is not None:
                report["changed"].append(name)
            row.config_hash = config_hash
    report["orphans"] = sorted(set(rows) - set(hashes))
    return report


# Limite do protocolo do Postgres: 65535 parametros por comando. Uma compra com
# 5.551 itens (25 colunas cada) estourou isso em 2026-11-14; o INSERT vai em lotes.
MAX_BIND_PARAMS = 60000


def upsert(session: Session, model: type[Base], rows: Sequence[dict[str, Any]]) -> int:
    """Insere ou atualiza pela chave primaria. Reexecucoes ficam idempotentes.

    No conflito so as colunas que vieram nas linhas sao atualizadas: as demais
    (o estado da fase 2 numa capa, por exemplo) ficam como estao, em vez de
    voltar ao default. Linhas demais para um comando so vao em varios.
    """
    if not rows:
        return 0

    primary_key = [column.name for column in model.__table__.primary_key.columns]
    preserved = set(primary_key) | {"collected_at", "updated_at"}
    sent = set().union(*(row.keys() for row in rows))
    updatable_names = [
        column.name
        for column in model.__table__.columns
        if column.name in sent and column.name not in preserved
    ]
    # Pelo total de colunas do modelo, nao pelas enviadas: o SQLAlchemy acrescenta um
    # parametro por linha para cada coluna com default em Python que nao veio (ex.:
    # `arquivos.download_attempts`). Contando so as enviadas, 5.959 arquivos de um lote
    # do passo A passaram do limite em 2026-12-06.
    batch_size = max(1, MAX_BIND_PARAMS // max(1, len(sent), len(model.__table__.columns)))

    for start in range(0, len(rows), batch_size):
        statement = insert(model).values(list(rows[start : start + batch_size]))
        updatable = {name: statement.excluded[name] for name in updatable_names}
        updatable["updated_at"] = func.now()
        statement = statement.on_conflict_do_update(index_elements=primary_key, set_=updatable)
        session.execute(statement)
    return len(rows)



# --- checkpoint da fase 1 ------------------------------------------------------


def load_done_days(session: Session, dataset: str, reference: date) -> set[date]:
    query = select(CollectionDay.day).where(
        CollectionDay.dataset == dataset, CollectionDay.reference == reference
    )
    return set(session.scalars(query))


def mark_day_done(
    session: Session, dataset: str, reference: date, day: date, records: int
) -> None:
    """Sem commit: quem chama decide a transacao."""
    statement = insert(CollectionDay).values(
        dataset=dataset, reference=reference, day=day, records=records
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["dataset", "reference", "day"],
            set_={"records": statement.excluded.records, "finished_at": func.now()},
        )
    )
    session.execute(
        delete(CollectionDayProgress).where(
            CollectionDayProgress.dataset == dataset,
            CollectionDayProgress.reference == reference,
            CollectionDayProgress.day == day,
        )
    )


def load_partial_days(session: Session, dataset: str, reference: date) -> dict[date, int]:
    """Dia em andamento -> ultima pagina gravada."""
    query = select(CollectionDayProgress.day, CollectionDayProgress.pages_done).where(
        CollectionDayProgress.dataset == dataset, CollectionDayProgress.reference == reference
    )
    return dict(session.execute(query).all())


def save_day_progress(
    session: Session, dataset: str, reference: date, day: date, pages_done: int, total_pages: int
) -> None:
    """Sem commit: quem chama grava junto com os registros da pagina."""
    statement = insert(CollectionDayProgress).values(
        dataset=dataset,
        reference=reference,
        day=day,
        pages_done=pages_done,
        total_pages=total_pages,
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["dataset", "reference", "day"],
            set_={
                "pages_done": statement.excluded.pages_done,
                "total_pages": statement.excluded.total_pages,
                "updated_at": func.now(),
            },
        )
    )


def latest_reference(session: Session, datasets: Sequence[str]) -> date | None:
    return session.scalar(
        select(func.max(CollectionDay.reference)).where(CollectionDay.dataset.in_(list(datasets)))
    )


# --- coleta incremental (plano, fase 2) -------------------------------------------


def load_delta_days(session: Session, dataset: str) -> dict[date, date]:
    """Dia de atualizacao -> data da rodada que o buscou por inteiro pela ultima vez.
    Na coleta incremental a `reference` de `collection_days` e o dia em que a rodada
    comecou: o mesmo dia pode ser buscado em mais de uma rodada (a cauda)."""
    query = (
        select(CollectionDay.day, func.max(CollectionDay.reference))
        .where(CollectionDay.dataset == dataset)
        .group_by(CollectionDay.day)
    )
    return dict(session.execute(query).all())


def _capa_pk(model: type[Ata] | type[Contrato]) -> Any:
    return model.numero_controle_pncp_ata if model is Ata else model.numero_controle_pncp


def stored_capas(session: Session, model: type[Ata] | type[Contrato], ids: Sequence[str]) -> dict[str, Any]:
    """id -> payload gravado (`raw`) das capas que ja estao no banco."""
    if not ids:
        return {}
    pk = _capa_pk(model)
    return dict(session.execute(select(pk, model.raw).where(pk.in_(list(ids)))).all())


def derivation_keys(
    session: Session, ata_refs: Sequence[str], compra_refs: Sequence[str]
) -> tuple[set[str], set[str]]:
    """O mesmo par de `load_ata_keys`, so para as atas e compras citadas numa pagina de
    contratos: (atas que estao na base, compras que tem ata na base)."""
    ata_ids: set[str] = set()
    compra_ids: set[str] = set()
    if ata_refs:
        ata_ids = set(
            session.scalars(select(Ata.numero_controle_pncp_ata).where(Ata.numero_controle_pncp_ata.in_(list(ata_refs))))
        )
    if compra_refs:
        compra_ids = set(
            session.scalars(
                select(Ata.numero_controle_pncp_compra)
                .where(Ata.numero_controle_pncp_compra.in_(list(compra_refs)))
                .distinct()
            )
        )
    return ata_ids, compra_ids


def mark_capas_changed(
    session: Session, model: type[Ata] | type[Contrato], new_ids: Sequence[str], changed_ids: Sequence[str]
) -> None:
    """Carimba as capas novas e alteradas (`capa_changed_at`) e reabre o passo A das
    alteradas: a lista de arquivos pode ter mudado (aditivo, arquivo que faltava)."""
    pk = _capa_pk(model)
    touched = [*new_ids, *changed_ids]
    if touched:
        session.execute(update(model).where(pk.in_(touched)).values(capa_changed_at=func.now()))
    if changed_ids:
        session.execute(
            update(model)
            .where(pk.in_(list(changed_ids)))
            .values(detail_status=DetailStatus.PENDENTE, detail_error=None, detailed_at=None)
        )


def seed_compras(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    """Cria a compra a partir da capa (chave, o que se deriva dela e o objeto). Compra que
    ja existe so ganha o objeto, se ainda nao tiver. Uma linha por compra."""
    unique: dict[str, dict[str, Any]] = {}
    for row in rows:
        known = unique.get(row["compra_key"])
        if known is None or (known.get("objeto") is None and row.get("objeto") is not None):
            unique[row["compra_key"]] = row
    if not unique:
        return
    statement = insert(Compra).values(list(unique.values()))
    statement = statement.on_conflict_do_update(
        index_elements=["compra_key"],
        set_={
            "objeto": func.coalesce(Compra.objeto, statement.excluded.objeto),
            "objeto_source": func.coalesce(Compra.objeto_source, statement.excluded.objeto_source),
        },
        where=Compra.objeto.is_(None),
    )
    session.execute(statement)


def in_scope_sql(alias: str = "itens") -> str:
    """Filtro SQL "a categoria prevista quer a natureza deste item" (plano do pipeline,
    fase 3), sobre `<alias>.predicted_scope` e `<alias>.predicted_category`. E a segunda
    metade do interesse das etapas 4 em diante: nota de interesse acima do limiar E
    natureza aceita pela categoria (`scope_rules.accepts`). Item sem escopo gravado e
    item `indefinido` passam."""
    from . import categories, scope_rules

    rules = categories.scope()
    return scope_rules.accepted_sql(alias, {name: rules.nature(name) for name in rules.by_category})


def reopen_compras(session: Session, compra_keys: Sequence[str], min_interest: float) -> int:
    """Poe de novo na fila da etapa `itens` as compras cuja capa entrou ou mudou, quando
    vale a pena baixar os itens outra vez: a compra tem item de interesse (o preco dele
    pode ter mudado, ou outro item pode ter sido homologado) ou tinha voltado sem item
    nenhum. Compra nova ja nasce na fila. Devolve quantas voltaram."""
    keys = sorted(set(compra_keys))
    if not keys:
        return 0
    has_interest = (
        select(Item.compra_key)
        .where(Item.compra_key == Compra.compra_key, Item.predicted_interest >= min_interest, text(in_scope_sql()))
        .exists()
    )
    result = session.execute(
        update(Compra)
        .where(
            Compra.compra_key.in_(keys),
            (Compra.items_status == ItemsStatus.SEM_ITENS) | ((Compra.items_status == ItemsStatus.OK) & has_interest),
        )
        .values(items_status=ItemsStatus.PENDENTE, items_attempts=0)
    )
    return result.rowcount or 0


def load_ata_keys(session: Session) -> tuple[set[str], set[str]]:
    """Ids de atas e das compras que ja tem ata salva.

    Servem para descartar o contrato derivado de uma ata ja coletada: o preco
    daquele item ja esta registrado pela ata.
    """
    # .scalars() evita montar um Row por linha: com meio milhao de atas isso
    # pesa na caixa ARM. DISTINCT no banco: muitas atas apontam para a mesma compra.
    ata_ids = set(session.scalars(select(Ata.numero_controle_pncp_ata)))
    compra_ids = set(
        session.scalars(
            select(Ata.numero_controle_pncp_compra)
            .where(Ata.numero_controle_pncp_compra.is_not(None))
            .distinct()
        )
    )
    return ata_ids, compra_ids


# --- fase 2 (detalhamento) --------------------------------------------------------

DOCUMENT_MODELS: dict[str, type[Ata] | type[Contrato]] = {"ata": Ata, "contrato": Contrato}


@dataclass(frozen=True)
class FileRow:
    """Arquivo de `arquivos`, so com o que a fase 6 usa."""

    documento_tipo: str
    documento_id: str
    sequencial_documento: int
    tipo_documento_nome: str | None
    url: str | None
    download_status: str | None = None
    download_attempts: int = 0
    storage_key: str | None = None
    file_ext: str | None = None
    extraction_attempts: int = 0
    # Fase 4 do plano: o que `file_rules.next_route` precisa para escolher o caminho.
    # So `select_files_to_extract` preenche; nas outras consultas ficam no padrao.
    extraction_status: str | None = None
    extraction_error: str | None = None
    checks: dict[str, Any] | None = None
    size_bytes: int | None = None

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.documento_tipo, self.documento_id, self.sequencial_documento)

    def route(self, max_attempts: int | None) -> Route | None:
        """O proximo caminho deste arquivo ate o Gemini (None = nada a fazer)."""
        return next_route(
            self.file_ext,
            self.size_bytes,
            self.extraction_status,
            self.extraction_error,
            self.checks,
            self.extraction_attempts,
            max_attempts,
        )


def sample_order(row: FileRow) -> str:
    """Ordem pseudoaleatoria e estavel (amostra): md5 do id, como `md5()` no SQL."""
    return hashlib.md5(f"{row.documento_id}|{row.sequencial_documento}".encode()).hexdigest()


@dataclass
class DocumentRow:
    """O que a fase 2 precisa saber de uma capa, sem carregar o ORM inteiro."""

    tipo: str
    id: str
    numero_controle_pncp_compra: str | None
    detail_status: str
    detail_attempts: int
    compra_key: str | None
    detailed_at: datetime | None


@dataclass
class CompraRow:
    compra_key: str
    items_status: str
    items_attempts: int
    items_error: str | None
    total_homologados: int | None
    results_status: str
    results_attempts: int


@dataclass
class TriageRow:
    compra_key: str
    objeto: str
    triage_attempts: int


@dataclass
class ItemLabelRow:
    """Uma descricao distinta a rotular (fase 4), com o contexto do item exemplo."""

    descricao_norm: str
    descricao: str
    objeto: str | None
    unidade_medida: str | None
    valor_unitario_estimado: Any
    material_ou_servico_nome: str | None
    label_attempts: int


def _doc_row(tipo: str, obj: Ata | Contrato) -> DocumentRow:
    return DocumentRow(
        tipo=tipo,
        id=obj.numero_controle_pncp_ata if tipo == "ata" else obj.numero_controle_pncp,
        numero_controle_pncp_compra=obj.numero_controle_pncp_compra,
        detail_status=obj.detail_status,
        detail_attempts=obj.detail_attempts or 0,
        compra_key=obj.compra_key,
        detailed_at=obj.detailed_at,
    )


def _compra_row(obj: Compra) -> CompraRow:
    return CompraRow(
        compra_key=obj.compra_key,
        items_status=obj.items_status,
        items_attempts=obj.items_attempts or 0,
        items_error=obj.items_error,
        total_homologados=obj.total_homologados,
        results_status=obj.results_status,
        results_attempts=obj.results_attempts or 0,
    )


class DetailRepository:
    """Todo o acesso ao banco da fase 2, numa sessao. Os testes trocam por memoria."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    # --- execucao ------------------------------------------------------------

    def start_run(self, dataset: str) -> int:
        run = CollectionRun(dataset=dataset)
        self.session.add(run)
        self.session.commit()
        return run.id

    def note_run_cost(self, run_id: int | None, cost: float) -> None:
        """Grava o gasto ja feito por uma rodada ainda aberta (fase 8): se ela cair antes
        do fim, o teto (`spent_usd`, que soma `stats.cost_usd`) continua enxergando."""
        run = self.session.get(CollectionRun, run_id) if run_id is not None else None
        if run is not None:
            run.stats = dict(run.stats or {}) | {"cost_usd": round(cost, 6), "partial": True}
            self.session.commit()

    def run_cost(self, run_id: int | None) -> float:
        run = self.session.get(CollectionRun, run_id) if run_id is not None else None
        return float((run.stats or {}).get("cost_usd") or 0) if run is not None else 0.0

    def finish_run(self, run_id: int, stats: dict[str, Any]) -> None:
        run = self.session.get(CollectionRun, run_id)
        if run is not None:
            run.finished_at = datetime.now(timezone.utc)
            run.stats = stats
            self.session.commit()

    # --- parametros no banco (settings) ----------------------------------------

    def interest_threshold(self, default: float) -> float:
        """Limiar de interesse em vigor. O banco manda; na primeira vez grava
        `default` (o do `.env`), que dali em diante so serve de semente."""
        row = self.session.get(Setting, ITEM_INTEREST_THRESHOLD_KEY)
        if row is not None:
            return parse_interest_threshold(row.value)
        self._write_interest_threshold(default)
        return default

    def interest_threshold_row(self) -> Setting | None:
        return self.session.get(Setting, ITEM_INTEREST_THRESHOLD_KEY)

    def set_interest_threshold(self, value: float) -> float:
        value = parse_interest_threshold(value)
        self._write_interest_threshold(value)
        return value

    def _write_interest_threshold(self, value: float) -> None:
        statement = insert(Setting).values(
            key=ITEM_INTEREST_THRESHOLD_KEY,
            value=f"{value:g}",
            description=(
                "Limiar de predicted_interest (soma das chances das categorias de interesse) "
                "a partir do qual o item entra no passo C. Entre 0 e 1."
            ),
        )
        self.session.execute(
            statement.on_conflict_do_update(
                index_elements=["key"],
                set_={"value": statement.excluded.value, "updated_at": func.now()},
            )
        )
        self.session.commit()

    # --- documentos ----------------------------------------------------------

    def select_documents(
        self,
        tipo: str,
        statuses: Sequence[str],
        *,
        max_attempts: int | None,
        limit: int | None = None,
        cnpj: str | None = None,
        triage_statuses: Sequence[str] | None = None,
        min_interest: float | None = None,
    ) -> list[DocumentRow]:
        """Capas a passar pelo passo A, mais recentes primeiro.

        Uma capa pendente que ja passou pelo passo A (compra_key e detailed_at
        preenchidos) esta esperando a compra fechar, nao o passo A: fica de fora.
        Em erro, so ate max_attempts (None = sem limite).

        Com `triage_statuses`, so capas cuja compra (pelo numeroControlePNCPCompra
        da capa) esta nesses estados da fase 3. Capa sem compra na capa (contrato
        que depende do fallback) fica de fora do recorte.

        Com `min_interest`, so capas cuja compra tem preco valido em item de
        interesse (ver `_valid_price_compras`): depende do passo C ja ter rodado.
        """
        model = DOCUMENT_MODELS[tipo]
        query = select(model).where(model.detail_status.in_(list(statuses)))
        if min_interest is not None:
            query = query.where(
                model.numero_controle_pncp_compra.in_(self._valid_price_compras(min_interest))
            )
        if triage_statuses:
            triaged = (
                select(Compra.compra_key)
                .where(
                    Compra.compra_key == model.numero_controle_pncp_compra,
                    Compra.triage_status.in_(list(triage_statuses)),
                )
                .exists()
            )
            query = query.where(triaged)
        query = query.where(
            ~(
                (model.detail_status == DetailStatus.PENDENTE)
                & model.compra_key.is_not(None)
                & model.detailed_at.is_not(None)
            )
        )
        if max_attempts is not None:
            query = query.where(
                ~(
                    (model.detail_status == DetailStatus.ERRO)
                    & (model.detail_attempts >= max_attempts)
                )
            )
        if cnpj:
            cnpj_column = model.cnpj_orgao if tipo == "ata" else model.orgao_entidade_cnpj
            query = query.where(cnpj_column == cnpj)
        query = query.order_by(model.data_assinatura.desc())
        if limit:
            query = query.limit(limit)
        return [_doc_row(tipo, obj) for obj in self.session.scalars(query)]

    def update_documents(self, tipo: str, rows: Sequence[dict[str, Any]]) -> None:
        """Cada linha traz a chave primaria em "id" mais as colunas a gravar."""
        if not rows:
            return
        model = DOCUMENT_MODELS[tipo]
        pk = model.numero_controle_pncp_ata if tipo == "ata" else model.numero_controle_pncp
        for row in rows:
            values = {k: v for k, v in row.items() if k != "id"}
            self.session.execute(update(model).where(pk == row["id"]).values(**values))

    def documents_awaiting_close(self) -> list[tuple[DocumentRow, CompraRow | None]]:
        """Documentos pendentes que ja passaram pelo passo A, com a compra deles."""
        out: list[tuple[DocumentRow, CompraRow | None]] = []
        for tipo, model in DOCUMENT_MODELS.items():
            query = (
                select(model, Compra)
                .outerjoin(Compra, Compra.compra_key == model.compra_key)
                .where(
                    model.detail_status == DetailStatus.PENDENTE,
                    model.compra_key.is_not(None),
                    model.detailed_at.is_not(None),
                )
            )
            for obj, compra in self.session.execute(query):
                out.append((_doc_row(tipo, obj), _compra_row(compra) if compra else None))
        return out

    def count_documents_by_status(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for tipo, model in DOCUMENT_MODELS.items():
            rows = self.session.execute(
                select(model.detail_status, func.count()).group_by(model.detail_status)
            )
            out[tipo] = {status: count for status, count in rows}
        return out

    # --- compras -------------------------------------------------------------

    def ensure_compras(self, rows: Sequence[dict[str, Any]]) -> None:
        """INSERT ... ON CONFLICT DO NOTHING: compra ja conhecida mantem o estado."""
        if not rows:
            return
        unique = {row["compra_key"]: row for row in rows}
        statement = insert(Compra).values(list(unique.values()))
        self.session.execute(statement.on_conflict_do_nothing(index_elements=["compra_key"]))

    def reset_compras(self, keys: Sequence[str]) -> None:
        """Volta a compra para pendente (documento revisitado: itens podem ter mudado)."""
        if not keys:
            return
        self.session.execute(
            update(Compra)
            .where(Compra.compra_key.in_(list(set(keys))))
            .values(items_status=ItemsStatus.PENDENTE, results_status=ResultsStatus.PENDENTE)
        )

    def select_compras_for_items(
        self, statuses: Sequence[str], *, max_attempts: int | None, limit: int | None = None
    ) -> list[CompraRow]:
        """Compras com pelo menos um documento pendente (isto e, com arquivo alvo)."""
        query = select(Compra).where(Compra.items_status.in_(list(statuses)))
        if max_attempts is not None:
            query = query.where(
                ~(
                    (Compra.items_status == ItemsStatus.ERRO)
                    & (Compra.items_attempts >= max_attempts)
                )
            )
        query = query.where(self._has_pending_document())
        if limit:
            query = query.limit(limit)
        return [_compra_row(obj) for obj in self.session.scalars(query)]

    def select_compras_for_results(
        self,
        *,
        max_attempts: int | None,
        limit: int | None = None,
        min_interest: float | None = None,
        refresh: bool = False,
    ) -> list[CompraRow]:
        """Compras a passar pelo passo C.

        Sem `min_interest`: resultado pendente e documento pendente (com arquivo alvo).

        Com `min_interest` (filtro do classificador): compras com item de interesse
        ainda sem resultado buscado. Nao depende de documento nem de
        `results_status`, so do item: compra ja fechada volta sozinha se uma nova
        previsao marcar outro item dela.
        """
        if min_interest is None:
            query = select(Compra).where(
                Compra.items_status == ItemsStatus.OK,
                Compra.results_status.in_(
                    [ResultsStatus.PENDENTE, ResultsStatus.PARCIAL, ResultsStatus.ERRO]
                ),
                self._has_pending_document(),
            )
        else:
            wanted = select(Item.compra_key).where(*self._interest_item(min_interest))
            if not refresh:
                wanted = wanted.where(Item.results_fetched_at.is_(None))
            query = (
                select(Compra)
                .where(Compra.items_status == ItemsStatus.OK, Compra.compra_key.in_(wanted))
                .order_by(Compra.compra_key)
            )
        if max_attempts is not None:
            query = query.where(
                ~(
                    (Compra.results_status == ResultsStatus.ERRO)
                    & (Compra.results_attempts >= max_attempts)
                )
            )
        if limit:
            query = query.limit(limit)
        return [_compra_row(obj) for obj in self.session.scalars(query)]

    @staticmethod
    def _interest_item(min_interest: float) -> tuple[Any, ...]:
        """Item que o passo C filtrado consulta: previsto como de interesse, com a
        natureza que a categoria quer (fase 3 do plano: `in_scope_sql`) e com resultado
        para buscar (homologado com temResultado)."""
        return (
            Item.predicted_interest >= min_interest,
            text(in_scope_sql()),
            Item.situacao_compra_item_nome == "Homologado",
            Item.tem_resultado.is_(True),
        )

    @classmethod
    def _valid_price_compras(cls, min_interest: float) -> Any:
        """Compras com ao menos um preco valido (`is_valid`) em item de interesse.
        E o recorte do passo A filtrado: compra de interesse em que nenhum item
        fechou com preco valido nao gasta chamada de arquivos."""
        return (
            select(ItemResultado.compra_key)
            .join(
                Item,
                (Item.compra_key == ItemResultado.compra_key)
                & (Item.numero_item == ItemResultado.numero_item),
            )
            .where(ItemResultado.is_valid.is_(True), *cls._interest_item(min_interest))
        )

    def count_interest_results(self, min_interest: float) -> dict[str, int]:
        """Andamento do passo C filtrado: itens de interesse buscados e a buscar."""
        fetched = Item.results_fetched_at.is_not(None)
        row = self.session.execute(
            select(
                func.count().filter(fetched),
                func.count().filter(~fetched),
                func.count(func.distinct(Item.compra_key)).filter(~fetched),
            ).where(*self._interest_item(min_interest))
        ).one()
        return {"items_fetched": row[0], "items_pending": row[1], "compras_pending": row[2]}

    @staticmethod
    def _has_pending_document():
        pending_ata = (
            select(Ata.numero_controle_pncp_ata)
            .where(Ata.compra_key == Compra.compra_key, Ata.detail_status == DetailStatus.PENDENTE)
            .exists()
        )
        pending_contrato = (
            select(Contrato.numero_controle_pncp)
            .where(
                Contrato.compra_key == Compra.compra_key,
                Contrato.detail_status == DetailStatus.PENDENTE,
            )
            .exists()
        )
        return pending_ata | pending_contrato

    def update_compra(self, compra_key: str, **values: Any) -> None:
        self.session.execute(
            update(Compra).where(Compra.compra_key == compra_key).values(**values)
        )

    def count_compras_by_status(self) -> dict[str, dict[str, int]]:
        items = self.session.execute(
            select(Compra.items_status, func.count()).group_by(Compra.items_status)
        )
        results = self.session.execute(
            select(Compra.results_status, func.count()).group_by(Compra.results_status)
        )
        return {
            "items": {status: count for status, count in items},
            "results": {status: count for status, count in results},
        }

    # --- fase 3 (triagem por objeto) --------------------------------------------------

    SEED_SOURCES = (
        # (tipo, coluna da chave da compra, coluna do objeto). Ata primeiro: o
        # objeto da ata vence quando a compra tambem tem contrato.
        ("ata", Ata.numero_controle_pncp_compra, Ata.objeto_contratacao),
        ("contrato", Contrato.numero_controle_pncp_compra, Contrato.objeto_contrato),
    )

    def seed_compras_from_capas(self, batch_size: int = 1000) -> int:
        """Cria a compra a partir da capa, com preenchimento parcial: so a chave,
        o que se deriva dela e o objeto. Compra ja existente (da fase 2) ganha o
        objeto se ainda nao tiver; nada mais e tocado. Devolve quantas compras
        foram criadas ou receberam objeto, contado pelo banco: o rowcount de um
        INSERT em lotes (insertmanyvalues) nao e confiavel."""
        before = self._count_with_objeto()
        for source, key_column, objeto_column in self.SEED_SOURCES:
            query = (
                select(key_column, func.min(objeto_column))
                .where(key_column.is_not(None), objeto_column.is_not(None))
                .group_by(key_column)
            )
            batch: list[dict[str, Any]] = []
            for key, objeto in self.session.execute(query).yield_per(batch_size):
                ref = parse_compra_key(key)
                if ref is None:
                    continue
                batch.append(
                    {
                        "compra_key": ref.key,
                        "cnpj": ref.cnpj,
                        "ano": ref.ano,
                        "sequencial": ref.sequencial,
                        "url_pncp": url_publica_compra(ref),
                        "objeto": objeto,
                        "objeto_source": source,
                    }
                )
                if len(batch) >= batch_size:
                    self._seed_batch(batch)
                    batch = []
            self._seed_batch(batch)
            self.session.commit()
        return self._count_with_objeto() - before

    def _count_with_objeto(self) -> int:
        return (
            self.session.scalar(
                select(func.count()).select_from(Compra).where(Compra.objeto.is_not(None))
            )
            or 0
        )

    def _seed_batch(self, rows: list[dict[str, Any]]) -> None:
        seed_compras(self.session, rows)

    def select_compras_for_triage(
        self,
        statuses: Sequence[str],
        *,
        max_attempts: int | None,
        limit: int | None = None,
        source: str | None = None,
    ) -> list["TriageRow"]:
        """`source` = "ata" ou "contrato" restringe a compras cujo objeto veio desse
        tipo de capa (compra com ata e contrato conta como "ata": a ata vence na semeadura)."""
        query = select(Compra.compra_key, Compra.objeto, Compra.triage_attempts).where(
            Compra.triage_status.in_(list(statuses)), Compra.objeto.is_not(None)
        )
        if source:
            query = query.where(Compra.objeto_source == source)
        if max_attempts is not None:
            query = query.where(
                ~(
                    (Compra.triage_status == TriageStatus.ERRO)
                    & (Compra.triage_attempts >= max_attempts)
                )
            )
        query = query.order_by(Compra.ano.desc(), Compra.compra_key)
        if limit:
            query = query.limit(limit)
        return [
            TriageRow(compra_key=key, objeto=objeto, triage_attempts=attempts or 0)
            for key, objeto, attempts in self.session.execute(query)
        ]

    def update_triage(self, rows: Sequence[dict[str, Any]]) -> None:
        """Cada linha traz compra_key mais as colunas triage_* a gravar."""
        for row in rows:
            values = {k: v for k, v in row.items() if k != "compra_key"}
            self.session.execute(
                update(Compra).where(Compra.compra_key == row["compra_key"]).values(**values)
            )

    def count_compras_by_triage(self, source: str | None = None) -> dict[str, int]:
        query = select(Compra.triage_status, func.count()).group_by(Compra.triage_status)
        if source:
            query = query.where(Compra.objeto_source == source)
        return {status: count for status, count in self.session.execute(query)}

    # --- itens, resultados, arquivos ----------------------------------------------

    def upsert_itens(self, rows: Sequence[dict[str, Any]]) -> int:
        return upsert(self.session, Item, rows)

    def select_items_for_results(
        self, compra_key: str, *, refresh: bool = False, min_interest: float | None = None
    ) -> list[int]:
        """Itens homologados com resultado a buscar; sem refresh, pula os ja buscados.
        Com `min_interest`, so os previstos como de interesse."""
        query = select(Item.numero_item).where(
            Item.compra_key == compra_key,
            Item.situacao_compra_item_nome == "Homologado",
            Item.tem_resultado.is_(True),
        )
        if min_interest is not None:
            query = query.where(Item.predicted_interest >= min_interest, text(in_scope_sql()))
        if not refresh:
            query = query.where(Item.results_fetched_at.is_(None))
        return sorted(self.session.scalars(query))

    def mark_results_fetched(
        self, compra_key: str, numeros: Sequence[int], when: datetime
    ) -> None:
        """Registra que o resultado desses itens foi buscado (mesmo voltando vazio)."""
        if not numeros:
            return
        self.session.execute(
            update(Item)
            .where(Item.compra_key == compra_key, Item.numero_item.in_(list(numeros)))
            .values(results_fetched_at=when)
        )

    def upsert_resultados(self, rows: Sequence[dict[str, Any]]) -> int:
        return upsert(self.session, ItemResultado, rows)

    def upsert_arquivos(self, rows: Sequence[dict[str, Any]]) -> int:
        return upsert(self.session, Arquivo, rows)

    # --- fase 6 (arquivos: download e extracao de itens) ------------------------------

    _FILE_COLUMNS = (
        Arquivo.documento_tipo,
        Arquivo.documento_id,
        Arquivo.sequencial_documento,
        Arquivo.tipo_documento_nome,
        Arquivo.url,
        Arquivo.download_status,
        Arquivo.download_attempts,
        Arquivo.storage_key,
        Arquivo.file_ext,
    )

    def files_to_read(
        self,
        min_interest: float,
        tipo: str | None = None,
        compra_keys: Sequence[str] | None = None,
    ) -> list[FileRow]:
        """Arquivos que a cascata de `file_rules` manda ler, nos documentos do recorte
        (compra com preco valido em item de interesse; o mesmo do passo A filtrado),
        ja baixados ou nao. A cascata e por documento, entao o documento vem inteiro.
        `compra_keys` restringe o recorte a essas compras (trabalho numa fatia)."""
        return [row for _, row in self.files_to_read_by_compra(min_interest, tipo, compra_keys)[0]]

    def files_to_read_by_compra(
        self,
        min_interest: float,
        tipo: str | None = None,
        compra_keys: Sequence[str] | None = None,
    ) -> tuple[list[tuple[str, FileRow]], set[str]]:
        """O mesmo de `files_to_read`, com a compra de cada arquivo: (pares (compra,
        arquivo a ler), compras do recorte com algum arquivo listado, de qualquer tipo)."""
        out: list[tuple[str, FileRow]] = []
        listed: set[str] = set()
        wanted = set(compra_keys) if compra_keys is not None else None
        for doc_tipo, model in DOCUMENT_MODELS.items():
            if tipo not in (None, doc_tipo):
                continue
            pk = model.numero_controle_pncp_ata if doc_tipo == "ata" else model.numero_controle_pncp
            in_scope = select(pk, model.numero_controle_pncp_compra).where(
                model.numero_controle_pncp_compra.in_(self._valid_price_compras(min_interest))
            ).subquery()
            query = (
                select(*self._FILE_COLUMNS, in_scope.c[1])
                .join(in_scope, Arquivo.documento_id == in_scope.c[0])
                .where(Arquivo.documento_tipo == doc_tipo)
                .order_by(Arquivo.documento_id, Arquivo.sequencial_documento)
            )
            # A fatia e filtrada aqui, e nao no SQL: sao milhares de chaves.
            rows = [
                (row[-1], FileRow(*row[:-1]))
                for row in self.session.execute(query)
                if wanted is None or row[-1] in wanted
            ]
            listed.update(compra for compra, _ in rows)
            for _, group in groupby(rows, key=lambda pair: pair[1].documento_id):
                pairs = list(group)
                chosen = {id(row) for row in select_files_to_read(doc_tipo, [row for _, row in pairs])}
                out.extend(pair for pair in pairs if id(pair[1]) in chosen)
        return out, listed

    def select_files_to_download(
        self,
        min_interest: float,
        *,
        tipo: str | None = None,
        max_attempts: int | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
        compra_keys: Sequence[str] | None = None,
    ) -> list[FileRow]:
        """Dos arquivos a ler, os que faltam baixar. Em erro, so ate `max_attempts`.
        `sample` troca a ordem do banco por uma pseudoaleatoria estavel."""
        rows = [
            r
            for r in self.files_to_read(min_interest, tipo, compra_keys)
            if r.url
            and (
                refresh
                or r.download_status is None
                or (
                    r.download_status == DownloadStatus.ERRO
                    and (max_attempts is None or r.download_attempts < max_attempts)
                )
            )
        ]
        if sample:
            rows.sort(key=sample_order)
        return rows[:limit] if limit is not None else rows

    def update_files(self, rows: Sequence[dict[str, Any]]) -> None:
        """Cada linha traz a chave (documento_tipo, documento_id, sequencial_documento)
        mais as colunas a gravar."""
        keys = ("documento_tipo", "documento_id", "sequencial_documento")
        for row in rows:
            values = {k: v for k, v in row.items() if k not in keys}
            self.session.execute(
                update(Arquivo)
                .where(
                    Arquivo.documento_tipo == row["documento_tipo"],
                    Arquivo.documento_id == row["documento_id"],
                    Arquivo.sequencial_documento == row["sequencial_documento"],
                )
                .values(**values)
            )

    def select_files_to_extract(
        self,
        *,
        tipo: str | None = None,
        max_attempts: int | None = None,
        limit: int | None = None,
        refresh: bool = False,
        sample: bool = False,
        only: Collection[tuple[str, str, int]] | None = None,
    ) -> list[FileRow]:
        """Arquivos baixados que ainda tem caminho ate o Gemini (`file_rules.next_route`):
        nunca lidos, em erro com tentativa ou recuperacao por fazer (blocos, texto), e os
        lidos com o pedido antigo que o conferidor mandou de volta. O formato sem conserto
        tambem vem, uma vez, para ser registrado como ilegivel. `only` restringe a essas
        chaves de arquivo (o recorte da etapa `pdfs`)."""
        same_file = (
            (FileExtraction.documento_tipo == Arquivo.documento_tipo)
            & (FileExtraction.documento_id == Arquivo.documento_id)
            & (FileExtraction.sequencial_documento == Arquivo.sequencial_documento)
        )
        query = (
            select(
                *self._FILE_COLUMNS,
                func.coalesce(FileExtraction.attempts, 0),
                FileExtraction.status,
                FileExtraction.error,
                FileExtraction.checks,
                Arquivo.size_bytes,
            )
            .outerjoin(FileExtraction, same_file)
            .where(Arquivo.download_status == DownloadStatus.OK)
        )
        if tipo is not None:
            query = query.where(Arquivo.documento_tipo == tipo)
        if not refresh:
            # O banco so tira o que com certeza nao volta; quem decide e `next_route`.
            query = query.where(
                FileExtraction.status.is_(None)
                | (FileExtraction.status == ExtractionStatus.ERRO)
                | ((FileExtraction.status == ExtractionStatus.OK) & FileExtraction.checks["reread"].astext.is_not(None))
            )
        if sample:
            query = query.order_by(
                func.md5(
                    Arquivo.documento_id + "|" + cast(Arquivo.sequencial_documento, Text)
                )
            )
        else:
            query = query.order_by(Arquivo.documento_tipo, Arquivo.documento_id, Arquivo.sequencial_documento)
        wanted = None if only is None else set(only)
        rows: list[FileRow] = []
        for values in self.session.execute(query):
            row = FileRow(*values)
            if wanted is not None and row.key not in wanted:
                continue
            if refresh:
                if row.file_ext != "pdf":
                    continue
                row = replace(row, extraction_status=None, extraction_error=None, checks=None)
            elif row.route(max_attempts) is None:
                continue
            rows.append(row)
            if limit is not None and len(rows) >= limit:
                break
        return rows

    def extraction_checks(self, keys: Collection[tuple[str, str, int]]) -> dict[tuple[str, str, int], dict[str, Any]]:
        """`checks` gravado de cada arquivo dado (so os que tem)."""
        wanted = set(keys)
        if not wanted:
            return {}
        query = select(
            FileExtraction.documento_tipo,
            FileExtraction.documento_id,
            FileExtraction.sequencial_documento,
            FileExtraction.checks,
        ).where(FileExtraction.documento_id.in_({key[1] for key in wanted}), FileExtraction.checks.is_not(None))
        return {tuple(row[:3]): row[3] for row in self.session.execute(query) if tuple(row[:3]) in wanted}

    def extractions_to_check(self, version: int, limit: int) -> list[Any]:
        """Extracoes `ok` ainda nao conferidas por esta versao do conferidor, com a capa
        do contrato: (tipo, id, sequencial, itens, fornecedor do PDF, checks, fornecedor
        da capa, valor global da capa)."""
        query = (
            select(
                FileExtraction.documento_tipo,
                FileExtraction.documento_id,
                FileExtraction.sequencial_documento,
                FileExtraction.items,
                FileExtraction.supplier_ni,
                FileExtraction.checks,
                Contrato.ni_fornecedor,
                Contrato.valor_global,
            )
            .outerjoin(
                Contrato,
                (FileExtraction.documento_tipo == "contrato")
                & (Contrato.numero_controle_pncp == FileExtraction.documento_id),
            )
            .where(
                FileExtraction.status == ExtractionStatus.OK,
                FileExtraction.checks["version"].astext.is_distinct_from(str(version)),
            )
            .order_by(FileExtraction.documento_tipo, FileExtraction.documento_id, FileExtraction.sequencial_documento)
            .limit(limit)
        )
        return list(self.session.execute(query))

    def count_extractions_to_check(self, version: int) -> int:
        return self.session.scalar(
            select(func.count())
            .select_from(FileExtraction)
            .where(
                FileExtraction.status == ExtractionStatus.OK,
                FileExtraction.checks["version"].astext.is_distinct_from(str(version)),
            )
        ) or 0

    def save_checks(self, rows: Sequence[tuple[tuple[str, str, int], dict[str, Any], bool]]) -> None:
        """Grava `checks` de cada arquivo: (chave, checks, mudou o que o casamento pula)."""
        for key, checks, lines_changed in rows:
            values: dict[str, Any] = {"checks": checks}
            if lines_changed:
                values["lines_changed_at"] = func.now()
            self.session.execute(
                update(FileExtraction)
                .where(
                    FileExtraction.documento_tipo == key[0],
                    FileExtraction.documento_id == key[1],
                    FileExtraction.sequencial_documento == key[2],
                )
                .values(**values)
            )

    def upsert_file_extractions(self, rows: Sequence[dict[str, Any]]) -> int:
        # Chamada que falhou antes de ser paga nao traz tokens nem custo: as linhas do
        # lote podem ter colunas diferentes, e o INSERT de varias linhas exige as mesmas.
        groups: dict[frozenset[str], list[dict[str, Any]]] = {}
        for row in rows:
            groups.setdefault(frozenset(row), []).append(row)
        return sum(upsert(self.session, FileExtraction, group) for group in groups.values())

    # --- fase 7: casamento item x documento ------------------------------------

    def match_scope(self, min_interest: float, compra_keys: Sequence[str] | None = None) -> list[str]:
        """Compras do recorte (preco valido em item de interesse), em ordem estavel.
        `compra_keys` restringe a essas compras (trabalho numa fatia)."""
        keys = set(self.session.scalars(self._valid_price_compras(min_interest).distinct()))
        if compra_keys is not None:
            keys &= set(compra_keys)
        return sorted(keys)

    def compra_item_totals(self, compra_keys: Sequence[str]) -> dict[str, int]:
        """Quantos itens cada compra tem ao todo, de interesse ou nao (`match_compra`)."""
        query = (
            select(Item.compra_key, func.count())
            .where(Item.compra_key.in_(list(compra_keys)))
            .group_by(Item.compra_key)
        )
        return {key: total for key, total in self.session.execute(query)}

    def match_inputs(
        self, min_interest: float, compra_keys: Sequence[str]
    ) -> tuple[dict[str, list[Offer]], dict[str, list[Document]]]:
        """Os dois lados do casamento destas compras: ofertas (preco valido de item de
        interesse) e documentos (arquivos com extracao, mais os contratos sem arquivo
        lido, que entram so com a capa)."""
        keys = list(compra_keys)
        number = lambda value: None if value is None else float(value)  # noqa: E731
        offers: dict[str, list[Offer]] = {}
        query = (
            select(
                ItemResultado.compra_key,
                ItemResultado.numero_item,
                ItemResultado.sequencial_resultado,
                ItemResultado.ni_fornecedor,
                ItemResultado.quantidade_homologada,
                ItemResultado.valor_unitario_homologado,
                ItemResultado.valor_total_homologado,
                Item.descricao,
                Item.predicted_category,
                Item.valor_unitario_estimado,
                Item.unidade_medida,
            )
            .join(
                Item,
                (Item.compra_key == ItemResultado.compra_key) & (Item.numero_item == ItemResultado.numero_item),
            )
            .where(
                ItemResultado.is_valid.is_(True),
                ItemResultado.compra_key.in_(keys),
                *self._interest_item(min_interest),
            )
            .order_by(ItemResultado.compra_key, ItemResultado.numero_item, ItemResultado.sequencial_resultado)
        )
        for row in self.session.execute(query):
            offers.setdefault(row[0], []).append(
                Offer(
                    row[0], row[1], row[2], row[3], number(row[4]), number(row[5]), number(row[6]), row[7], row[8],
                    number(row[9]), row[10],
                )  # fmt: skip
            )
        documents: dict[str, list[Document]] = {}
        read: set[str] = set()
        for doc_tipo, model in DOCUMENT_MODELS.items():
            is_contract = doc_tipo == "contrato"
            pk = model.numero_controle_pncp if is_contract else model.numero_controle_pncp_ata
            cover = (
                (Contrato.ni_fornecedor, Contrato.valor_global, Contrato.objeto_contrato)
                if is_contract
                else (null(), null(), Ata.objeto_contratacao)
            )
            query = (
                select(
                    model.compra_key,
                    FileExtraction.documento_id,
                    FileExtraction.sequencial_documento,
                    FileExtraction.supplier_ni,
                    FileExtraction.items,
                    FileExtraction.global_value,
                    *cover,
                    FileExtraction.checks["lines"],
                )
                .join(model, pk == FileExtraction.documento_id)
                .where(FileExtraction.documento_tipo == doc_tipo, model.compra_key.in_(keys))
                .order_by(FileExtraction.documento_id, FileExtraction.sequencial_documento)
            )
            for row in self.session.execute(query):
                documents.setdefault(row[0], []).append(
                    Document(
                        doc_tipo,
                        row[1],
                        row[2],
                        row[3],
                        row[4] or (),
                        row[6],
                        number(row[7]),
                        number(row[5]),
                        row[8],
                        ignored=ignored_indexes(row[9]),
                        flags={int(index): tuple(flags) for index, flags in (row[9] or {}).items() if str(index).isdigit()},
                    )
                )
                if is_contract:
                    read.add(row[1])
        query = select(
            Contrato.compra_key,
            Contrato.numero_controle_pncp,
            Contrato.ni_fornecedor,
            Contrato.valor_global,
            Contrato.objeto_contrato,
        ).where(Contrato.compra_key.in_(keys)).order_by(Contrato.numero_controle_pncp)
        for key, doc_id, supplier, value, subject in self.session.execute(query):
            if doc_id not in read:
                documents.setdefault(key, []).append(
                    Document(
                        "contrato", doc_id, NO_FILE, pncp_supplier=supplier, pncp_value=number(value), subject=subject
                    )
                )
        return offers, documents

    def open_match_offers(
        self, compra_keys: Sequence[str] | None = None, max_attempts: int | None = None
    ) -> dict[str, dict[tuple[str, int, int], str]]:
        """Precos que as regras deixaram em aberto e que o modelo ainda nao viu ->
        situacao de cada um, por compra. "Ja viu" e por PRECO, nao por compra (fase 5 do
        plano): o preco que esta num pedido enviado, respondido ou pulado nao volta; o que
        ficou em aberto depois (uma ligacao que a conferencia de preco rebaixou) vai. O
        pedido com erro volta ate `max_attempts`."""
        wanted = set(compra_keys) if compra_keys is not None else None
        asked: dict[str, set[tuple[int, int]]] = {}
        requests = select(
            ItemMatchRequest.compra_key, ItemMatchRequest.status, ItemMatchRequest.attempts, ItemMatchRequest.request_map
        )
        for key, status, attempts, request_map in self.session.execute(requests):
            if status == ExtractionStatus.ERRO and (max_attempts is None or (attempts or 0) < max_attempts):
                continue
            asked.setdefault(key, set()).update((o[0], o[1]) for o in (request_map or {}).get("offers") or ())
        query = select(
            ItemMatchStatus.compra_key,
            ItemMatchStatus.numero_item,
            ItemMatchStatus.sequencial_resultado,
            ItemMatchStatus.status,
        ).where(
            ItemMatchStatus.stage == STAGE_RULES,
            ItemMatchStatus.status.in_((GRUPO, FRACO))
            | ((ItemMatchStatus.status == PENDENTE) & (ItemMatchStatus.reason != NO_DOCUMENT)),
        )
        out: dict[str, dict[tuple[str, int, int], str]] = {}
        for key, item, seq, status in self.session.execute(query):
            if (wanted is None or key in wanted) and (item, seq) not in asked.get(key, ()):
                out.setdefault(key, {})[(key, item, seq)] = status
        return out

    def match_request_rows(self, compra_keys: Sequence[str]) -> dict[str, list[tuple[int, str, int]]]:
        """compra -> (parte, situacao, tentativas) dos pedidos ja gravados."""
        query = select(
            ItemMatchRequest.compra_key, ItemMatchRequest.part, ItemMatchRequest.status, ItemMatchRequest.attempts
        ).where(ItemMatchRequest.compra_key.in_(list(compra_keys)))
        out: dict[str, list[tuple[int, str, int]]] = {}
        for key, part, status, attempts in self.session.execute(query):
            out.setdefault(key, []).append((part, status, attempts or 0))
        return out

    def delete_match_requests(self, compra_key: str, parts: Sequence[int]) -> None:
        if parts:
            self.session.execute(
                delete(ItemMatchRequest).where(
                    ItemMatchRequest.compra_key == compra_key, ItemMatchRequest.part.in_(list(parts))
                )
            )

    def compras_with_answers(self, compra_keys: Sequence[str]) -> set[str]:
        """Das compras dadas, as que tem resposta do modelo guardada."""
        wanted = set(compra_keys)
        query = select(ItemMatchRequest.compra_key).where(ItemMatchRequest.raw.is_not(None)).distinct()
        return {key for key in self.session.scalars(query) if key in wanted}

    def unique_rule_lines(
        self, compra_keys: Sequence[str]
    ) -> dict[str, dict[tuple[tuple[str, str, int], int], set[tuple[str, int, int]]]]:
        """compra -> (documento, linha) -> precos a que as REGRAS ligaram a linha como
        unica (mais de um so entre itens gemeos). A etapa com modelo nao pode tomar essas
        linhas para um item que nao seja gemeo deles."""
        query = select(
            ItemMatch.compra_key,
            ItemMatch.numero_item,
            ItemMatch.sequencial_resultado,
            ItemMatch.documento_tipo,
            ItemMatch.documento_id,
            ItemMatch.sequencial_documento,
            ItemMatch.extracted_index,
        ).where(
            ItemMatch.compra_key.in_(list(compra_keys)),
            ItemMatch.stage == STAGE_RULES,
            ItemMatch.kind == "unico",
            ItemMatch.extracted_index.is_not(None),
        )
        out: dict[str, dict[tuple[tuple[str, str, int], int], set[tuple[str, int, int]]]] = {}
        for row in self.session.execute(query):
            out.setdefault(row[0], {}).setdefault(((row[3], row[4], row[5]), row[6]), set()).add((row[0], row[1], row[2]))
        return out

    def answered_match_requests(
        self, compra_keys: Sequence[str] | None = None
    ) -> list[tuple[str, int, dict[str, Any], dict[str, Any]]]:
        """Pedidos ja respondidos, com o mapa de apelidos e a resposta bruta guardada."""
        query = select(
            ItemMatchRequest.compra_key, ItemMatchRequest.part, ItemMatchRequest.request_map, ItemMatchRequest.raw
        ).where(ItemMatchRequest.raw.is_not(None)).order_by(ItemMatchRequest.compra_key, ItemMatchRequest.part)
        wanted = set(compra_keys) if compra_keys is not None else None
        return [tuple(row) for row in self.session.execute(query) if wanted is None or row[0] in wanted]

    def reset_model_matches(self, stage: str, compra_keys: Sequence[str]) -> None:
        """Apaga o que a etapa com modelo gravou nestas compras (as respostas brutas ficam)."""
        keys = list(compra_keys)
        self.session.execute(delete(ItemMatch).where(ItemMatch.compra_key.in_(keys), ItemMatch.stage == stage))
        self.session.execute(
            delete(ItemMatchStatus).where(ItemMatchStatus.compra_key.in_(keys), ItemMatchStatus.stage == stage)
        )

    def match_request_attempts(self, compra_keys: Sequence[str]) -> dict[tuple[str, int], int]:
        query = select(ItemMatchRequest.compra_key, ItemMatchRequest.part, ItemMatchRequest.attempts).where(
            ItemMatchRequest.compra_key.in_(list(compra_keys))
        )
        return {(key, part): attempts for key, part, attempts in self.session.execute(query)}

    def upsert_match_requests(self, rows: Sequence[dict[str, Any]]) -> int:
        groups: dict[frozenset[str], list[dict[str, Any]]] = {}
        for row in rows:
            groups.setdefault(frozenset(row), []).append(row)
        return sum(upsert(self.session, ItemMatchRequest, group) for group in groups.values())

    def pending_match_batches(self) -> dict[str, dict[tuple[str, int], dict[str, Any]]]:
        """Lotes do modelo ainda nao coletados -> pedidos de cada um e o mapa de apelidos."""
        query = select(
            ItemMatchRequest.batch_name, ItemMatchRequest.compra_key, ItemMatchRequest.part, ItemMatchRequest.request_map
        ).where(ItemMatchRequest.status == ExtractionStatus.ENVIADO, ItemMatchRequest.batch_name.is_not(None))
        batches: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}
        for name, key, part, request_map in self.session.execute(query):
            batches.setdefault(name, {})[(key, part)] = request_map
        return batches

    def apply_model_matches(
        self,
        stage: str,
        matches: Sequence[dict[str, Any]],
        confirmed: Sequence[tuple[str, int, int]],
        not_there: Sequence[tuple[str, int, int]],
        final_status: str,
        final_reason: str,
    ) -> None:
        """Grava as ligacoes do modelo. Preco confirmado vira `casado`; preco que o modelo
        diz nao constar so muda se as regras tambem nao tinham achado nada (`pendente`)."""
        size = MAX_BIND_PARAMS // len(ItemMatch.__table__.columns)
        for start in range(0, len(matches), size):
            self.session.execute(insert(ItemMatch).values(list(matches[start : start + size])))

        def of(keys: Sequence[tuple[str, int, int]]) -> Any:
            return tuple_(
                ItemMatchStatus.compra_key, ItemMatchStatus.numero_item, ItemMatchStatus.sequencial_resultado
            ).in_(list(keys))

        for start in range(0, len(confirmed), 5000):
            self.session.execute(
                update(ItemMatchStatus)
                .where(of(confirmed[start : start + 5000]))
                .values(status=CASADO, reason=None, stage=stage)
            )
        for start in range(0, len(not_there), 5000):
            self.session.execute(
                update(ItemMatchStatus)
                .where(of(not_there[start : start + 5000]), ItemMatchStatus.status == PENDENTE)
                .values(status=final_status, reason=final_reason, stage=stage)
            )

    def replace_rule_matches(
        self, compra_keys: Sequence[str], matches: Sequence[dict[str, Any]], statuses: Sequence[dict[str, Any]]
    ) -> None:
        """Regrava o que as REGRAS decidiram nestas compras. O que uma etapa com modelo
        ja decidiu (outro `stage`) fica como esta. O registro de preco PULADO pela etapa
        com modelo sai: com as regras refeitas (documento novo), o preco e visto de novo."""
        keys = list(compra_keys)
        self.session.execute(
            delete(ItemMatchRequest).where(
                ItemMatchRequest.compra_key.in_(keys), ItemMatchRequest.status == MATCH_REQUEST_SKIPPED
            )
        )
        self.session.execute(
            delete(ItemMatch).where(ItemMatch.compra_key.in_(keys), ItemMatch.stage == STAGE_RULES)
        )
        self.session.execute(
            delete(ItemMatchStatus).where(
                ItemMatchStatus.compra_key.in_(keys), ItemMatchStatus.stage == STAGE_RULES
            )
        )
        for model, rows in ((ItemMatch, matches), (ItemMatchStatus, statuses)):
            size = MAX_BIND_PARAMS // len(model.__table__.columns)
            for start in range(0, len(rows), size):
                statement = insert(model).values(list(rows[start : start + size]))
                self.session.execute(statement.on_conflict_do_nothing())

    # --- fase 8: catalogo (CATMAT/CATSER) ----------------------------------------

    def replace_catalog(self, items: Sequence[dict[str, Any]], classes: Sequence[dict[str, Any]]) -> None:
        """Carrega o catalogo. Classe que ja tinha vetor e nao mudou de nome o conserva."""
        upsert(self.session, CatalogItem, items)
        upsert(self.session, CatalogClass, classes)

    def catalog_counts(self) -> dict[str, int]:
        items = self.session.scalar(select(func.count()).select_from(CatalogItem)) or 0
        classes = self.session.scalar(select(func.count()).select_from(CatalogClass)) or 0
        return {"items": items, "classes": classes}

    def catalog_classes(self, model: str | None = None, missing: bool = False) -> list[Any]:
        """Classes do catalogo: (tipo, class_code, name, context, embedding). `missing`
        devolve so as que nao tem vetor deste `model`."""
        query = select(
            CatalogClass.tipo, CatalogClass.class_code, CatalogClass.name, CatalogClass.context, CatalogClass.embedding
        ).order_by(CatalogClass.tipo, CatalogClass.class_code)
        if missing:
            query = query.where(CatalogClass.embedding.is_(None) | (CatalogClass.embedding_model != model))
        return list(self.session.execute(query))

    def catalog_class_names(self) -> dict[tuple[str, int], str]:
        query = select(CatalogClass.tipo, CatalogClass.class_code, CatalogClass.name)
        return {(tipo, code): name for tipo, code, name in self.session.execute(query)}

    def save_class_embeddings(self, rows: Sequence[dict[str, Any]]) -> None:
        upsert(self.session, CatalogClass, rows)

    def catalog_items(self) -> list[Any]:
        """(tipo, codigo, class_code, descricao) de todo o catalogo, para a busca por palavras."""
        query = select(CatalogItem.tipo, CatalogItem.codigo, CatalogItem.class_code, CatalogItem.descricao)
        return list(self.session.execute(query.order_by(CatalogItem.tipo, CatalogItem.codigo)))

    def catalog_item_descriptions(self, keys: Sequence[tuple[str, int]]) -> dict[tuple[str, int], str]:
        out: dict[tuple[str, int], str] = {}
        keys = list(keys)
        for start in range(0, len(keys), 5000):
            query = select(CatalogItem.tipo, CatalogItem.codigo, CatalogItem.descricao).where(
                tuple_(CatalogItem.tipo, CatalogItem.codigo).in_(keys[start : start + 5000])
            )
            out.update({(tipo, code): text for tipo, code, text in self.session.execute(query)})
        return out

    def catalog_class_items(self, classes: Sequence[tuple[str, int]]) -> dict[tuple[str, int], list[tuple[int, str]]]:
        """Todos os itens de cada classe pedida: {(tipo, classe): [(codigo, descricao)]}."""
        out: dict[tuple[str, int], list[tuple[int, str]]] = {}
        keys = list(classes)
        for start in range(0, len(keys), 5000):
            query = (
                select(CatalogItem.tipo, CatalogItem.class_code, CatalogItem.codigo, CatalogItem.descricao)
                .where(tuple_(CatalogItem.tipo, CatalogItem.class_code).in_(keys[start : start + 5000]))
                .order_by(CatalogItem.tipo, CatalogItem.codigo)
            )
            for tipo, class_code, codigo, descricao in self.session.execute(query):
                out.setdefault((tipo, class_code), []).append((codigo, descricao))
        return out

    def seed_catalog_matches(
        self, min_interest: float, compra_keys: Sequence[str] | None = None, limit: int | None = None
    ) -> int:
        """Cria a linha `pendente` de cada descricao distinta dos itens de interesse com
        preco valido (as que ainda nao existem). `limit`: so as N primeiras numa ordem
        pseudoaleatoria estavel (piloto). Devolve quantas criou."""
        query = (
            select(Item.compra_key, Item.descricao, Item.material_ou_servico)
            .where(Item.descricao.is_not(None), *self._interest_item(min_interest))
            .where(Item.compra_key.in_(self._valid_price_compras(min_interest)))
        )
        wanted = set(compra_keys) if compra_keys is not None else None
        found: dict[str, dict[str, Any]] = {}
        for key, descricao, kind in self.session.execute(query):
            if wanted is not None and key not in wanted:
                continue
            norm = normalize_descricao(descricao)
            if norm and norm not in found:
                found[norm] = {"descricao_norm": norm, "descricao": descricao, "material_ou_servico": kind}
        existing = set(self.session.scalars(select(ItemCatalogMatch.descricao_norm)))
        rows = [row for norm, row in found.items() if norm not in existing]
        rows.sort(key=lambda r: hashlib.md5(r["descricao_norm"].encode()).hexdigest())
        if limit is not None:
            rows = rows[:limit]
        # o INSERT leva tambem as colunas com valor padrao (status, attempts): a conta dos
        # parametros por linha e do modelo inteiro, nao so das tres chaves enviadas
        size = MAX_BIND_PARAMS // len(ItemCatalogMatch.__table__.columns)
        for start in range(0, len(rows), size):
            statement = insert(ItemCatalogMatch).values(rows[start : start + size])
            self.session.execute(statement.on_conflict_do_nothing())
        return len(rows)

    def catalog_matches_to_embed(self, model: str) -> list[Any]:
        """Descricoes sem vetor deste modelo de vetores."""
        query = select(ItemCatalogMatch.descricao_norm, ItemCatalogMatch.descricao).where(
            ItemCatalogMatch.embedding.is_(None) | (ItemCatalogMatch.embedding_model.is_distinct_from(model))
        )
        return list(self.session.execute(query.order_by(ItemCatalogMatch.descricao_norm)))

    def catalog_matches_to_send(self, max_attempts: int | None = None) -> list[Any]:
        """Descricoes com vetor e sem resposta: (norm, descricao, material_ou_servico,
        embedding, attempts). As que deram erro voltam ate `max_attempts`."""
        retry = ItemCatalogMatch.status == ExtractionStatus.ERRO
        if max_attempts is not None:
            retry &= ItemCatalogMatch.attempts < max_attempts
        query = select(
            ItemCatalogMatch.descricao_norm,
            ItemCatalogMatch.descricao,
            ItemCatalogMatch.material_ou_servico,
            ItemCatalogMatch.embedding,
            ItemCatalogMatch.attempts,
        ).where(ItemCatalogMatch.embedding.is_not(None), (ItemCatalogMatch.status == "pendente") | retry)
        return list(self.session.execute(query.order_by(ItemCatalogMatch.descricao_norm)))

    def upsert_catalog_matches(self, rows: Sequence[dict[str, Any]]) -> int:
        groups: dict[frozenset[str], list[dict[str, Any]]] = {}
        for row in rows:
            groups.setdefault(frozenset(row), []).append(row)
        return sum(upsert(self.session, ItemCatalogMatch, group) for group in groups.values())

    def pending_catalog_batches(self) -> dict[str, dict[str, dict[str, Any]]]:
        """Lotes do catalogo ainda nao coletados -> {descricao_norm: linha} de cada um."""
        query = select(
            ItemCatalogMatch.batch_name,
            ItemCatalogMatch.descricao_norm,
            ItemCatalogMatch.descricao,
            ItemCatalogMatch.candidates,
        ).where(ItemCatalogMatch.status == ExtractionStatus.ENVIADO, ItemCatalogMatch.batch_name.is_not(None))
        batches: dict[str, dict[str, dict[str, Any]]] = {}
        for name, norm, descricao, candidates in self.session.execute(query):
            batches.setdefault(name, {})[norm] = {"descricao": descricao, "candidates": candidates}
        return batches

    # --- export no formato PLASEG ---------------------------------------------

    def plaseg_export_inputs(self) -> dict[str, list[Any]]:
        """O que `plaseg_export.build_rows` precisa, lido de uma vez: precos casados,
        as ligacoes unicas deles (com a descricao da linha do PDF e o link do arquivo),
        as capas dos documentos, a classificacao no catalogo e a UF de cada orgao."""
        run = lambda sql: list(self.session.execute(text(sql)))  # noqa: E731
        return {
            "offers": run(
                """
                select s.compra_key, s.numero_item, s.sequencial_resultado, i.descricao,
                       i.unidade_medida, i.valor_unitario_estimado, r.quantidade_homologada,
                       r.valor_unitario_homologado, r.nome_razao_social_fornecedor, r.data_resultado,
                       i.predicted_category
                  from item_match_status s
                  join itens i on i.compra_key = s.compra_key and i.numero_item = s.numero_item
                  join itens_resultados r on r.compra_key = s.compra_key and r.numero_item = s.numero_item
                                         and r.sequencial_resultado = s.sequencial_resultado
                 where s.status = 'casado'
                 order by 1, 2, 3
                """
            ),
            "matches": run(
                """
                select m.compra_key, m.numero_item, m.sequencial_resultado, m.documento_tipo,
                       m.documento_id, m.sequencial_documento,
                       case when m.extracted_index is not null
                            then e.items -> m.extracted_index ->> 'desc' end,
                       a.url
                  from item_matches m
                  left join file_extractions e on e.documento_tipo = m.documento_tipo
                       and e.documento_id = m.documento_id and e.sequencial_documento = m.sequencial_documento
                  left join arquivos a on a.documento_tipo = m.documento_tipo
                       and a.documento_id = m.documento_id and a.sequencial_documento = m.sequencial_documento
                 where m.kind = 'unico'
                 order by m.id
                """
            ),
            "documents": run(
                """
                select 'ata', numero_controle_pncp_ata, nome_orgao, cnpj_orgao, null, vigencia_fim, data_assinatura
                  from atas
                 where numero_controle_pncp_ata in
                       (select documento_id from item_matches where kind = 'unico' and documento_tipo = 'ata')
                 union all
                select 'contrato', numero_controle_pncp, orgao_entidade_razao_social, orgao_entidade_cnpj,
                       unidade_orgao_uf_sigla, data_vigencia_fim, data_assinatura
                  from contratos
                 where numero_controle_pncp in
                       (select documento_id from item_matches where kind = 'unico' and documento_tipo = 'contrato')
                """
            ),
            # a capa da ata nao traz UF: vale a que o mesmo orgao mais usa nos contratos
            "uf_by_cnpj": run(
                """
                select orgao_entidade_cnpj, mode() within group (order by unidade_orgao_uf_sigla)
                  from contratos
                 where orgao_entidade_cnpj is not null and unidade_orgao_uf_sigla is not null
                 group by 1
                """
            ),
            "catalog": run(
                """
                select descricao_norm, catalog_tipo, class_code, class_name, item_code, confidence
                  from item_catalog_matches
                 where status = 'ok' and class_code is not null
                """
            ),
            "class_context": run("select tipo, class_code, context from catalog_classes"),
        }

    def pending_batches(self) -> dict[str, list[tuple[str, str, int]]]:
        """Lotes do Gemini com resposta ainda nao coletada -> chaves dos arquivos de cada um."""
        query = select(
            FileExtraction.batch_name,
            FileExtraction.documento_tipo,
            FileExtraction.documento_id,
            FileExtraction.sequencial_documento,
        ).where(FileExtraction.status == ExtractionStatus.ENVIADO, FileExtraction.batch_name.is_not(None))
        batches: dict[str, list[tuple[str, str, int]]] = {}
        for name, *key in self.session.execute(query):
            batches.setdefault(name, []).append(tuple(key))
        return batches

    def count_files(self, min_interest: float) -> dict[str, dict[str, int]]:
        """Andamento da fase 6: arquivos a ler por estado do download, e extracoes."""
        download: dict[str, int] = {}
        for row in self.files_to_read(min_interest):
            key = f"{row.documento_tipo}:{row.download_status or 'pendente'}"
            download[key] = download.get(key, 0) + 1
        extraction = {
            f"{tipo}:{status}": count
            for tipo, status, count in self.session.execute(
                select(FileExtraction.documento_tipo, FileExtraction.status, func.count()).group_by(
                    FileExtraction.documento_tipo, FileExtraction.status
                )
            )
        }
        return {"download": download, "extraction": extraction}

    # --- fase 4 (rotulagem de itens) --------------------------------------------------

    # Mesma normalizacao de item_rules.normalize_descricao. Mudou uma, muda a outra.
    DESCRICAO_NORM_SQL = r"lower(regexp_replace(btrim(i.descricao), '\s+', ' ', 'g'))"

    def seed_item_labels(self, sample_slice: str, pattern: str, limit: int | None) -> int:
        """Cria as linhas de `item_labels` de uma fatia da amostra de treino, a partir
        das descricoes distintas de `itens` que ainda nao estao na tabela:

            peneira    descricao bate na regex (todas, ou ate `limit`)
            reserva    nao bate, mas a compra e `potencial` (sorteio ate `limit`)
            aleatorio  nao bate (sorteio ate `limit`)
            ativo      descricao bate na regex dada na hora (rotulagem direcionada:
                       `triar-itens --padrao`, para categoria nova ou buraco da peneira)

        O sorteio e por md5 da descricao normalizada: estavel entre execucoes.
        Devolve quantas linhas entraram."""
        if sample_slice in ("peneira", "ativo"):
            where = f"i.descricao ~* :pattern"
        elif sample_slice == "reserva":
            where = f"NOT (i.descricao ~* :pattern) AND c.triage_status = '{TriageStatus.POTENCIAL}'"
        elif sample_slice == "aleatorio":
            where = "NOT (i.descricao ~* :pattern)"
        else:
            raise ValueError(f"fatia desconhecida: {sample_slice!r}")
        norm = self.DESCRICAO_NORM_SQL
        sql = f"""
            WITH d AS (
                SELECT {norm} AS descricao_norm,
                       min(i.descricao) AS descricao,
                       min(i.compra_key) AS compra_key,
                       count(*) AS item_count
                  FROM itens i
                  JOIN compras c ON c.compra_key = i.compra_key
                 WHERE i.descricao IS NOT NULL AND btrim(i.descricao) <> '' AND {where}
                 GROUP BY 1
            ),
            picked AS (
                SELECT d.*
                  FROM d
                 WHERE NOT EXISTS (SELECT 1 FROM item_labels l WHERE l.descricao_norm = d.descricao_norm)
                 ORDER BY md5(d.descricao_norm)
                 {"LIMIT :limit" if limit else ""}
            )
            INSERT INTO item_labels (descricao_norm, descricao, compra_key, objeto, unidade_medida,
                                     valor_unitario_estimado, material_ou_servico_nome, item_count,
                                     sample_slice, label_status, label_attempts)
            SELECT p.descricao_norm, p.descricao, p.compra_key, c.objeto, x.unidade_medida,
                   x.valor_unitario_estimado, x.material_ou_servico_nome, p.item_count,
                   :slice, '{LabelStatus.PENDENTE}', 0
              FROM picked p
              JOIN compras c ON c.compra_key = p.compra_key
              JOIN LATERAL (
                    SELECT i.unidade_medida, i.valor_unitario_estimado, i.material_ou_servico_nome
                      FROM itens i
                     WHERE i.compra_key = p.compra_key AND {norm} = p.descricao_norm
                     LIMIT 1
              ) x ON true
            ON CONFLICT (descricao_norm) DO NOTHING
        """
        params: dict[str, Any] = {"pattern": pattern, "slice": sample_slice}
        if limit:
            params["limit"] = limit
        result = self.session.execute(text(sql), params)
        self.session.commit()
        return result.rowcount or 0

    def select_item_labels(
        self,
        statuses: Sequence[str],
        *,
        max_attempts: int | None,
        limit: int | None = None,
        sample_slice: str | None = None,
        pattern: str | None = None,
    ) -> list[ItemLabelRow]:
        query = select(ItemLabel).where(ItemLabel.label_status.in_(list(statuses)))
        if sample_slice:
            query = query.where(ItemLabel.sample_slice == sample_slice)
        if pattern:
            query = query.where(ItemLabel.descricao.op("~*")(pattern))
        if max_attempts is not None:
            query = query.where(
                ~(
                    (ItemLabel.label_status == LabelStatus.ERRO)
                    & (ItemLabel.label_attempts >= max_attempts)
                )
            )
        # Peneira primeiro (alfabetico: 'aleatorio' < 'peneira' < 'reserva' nao serve),
        # e dentro da fatia em ordem estavel mas embaralhada, para que um --limit
        # pequeno seja uma amostra e nao as descricoes que comecam com digito.
        order = case(
            {"peneira": 0, "reserva": 1, "aleatorio": 2, "ativo": 3}, value=ItemLabel.sample_slice, else_=4
        )
        query = query.order_by(order, func.md5(ItemLabel.descricao_norm))
        if limit:
            query = query.limit(limit)
        return [
            ItemLabelRow(
                descricao_norm=obj.descricao_norm,
                descricao=obj.descricao,
                objeto=obj.objeto,
                unidade_medida=obj.unidade_medida,
                valor_unitario_estimado=obj.valor_unitario_estimado,
                material_ou_servico_nome=obj.material_ou_servico_nome,
                label_attempts=obj.label_attempts or 0,
            )
            for obj in self.session.scalars(query)
        ]

    def reset_item_labels(self, pattern: str) -> int:
        """Devolve a `pendente` os rotulos ja dados cuja descricao bate na regex, para
        serem rotulados de novo (o criterio mudou). O rotulo antigo fica na linha ate o
        novo chegar. Devolve quantas linhas voltaram."""
        result = self.session.execute(
            update(ItemLabel)
            .where(
                ItemLabel.descricao.op("~*")(pattern),
                ItemLabel.label_status != LabelStatus.PENDENTE,
            )
            .values(label_status=LabelStatus.PENDENTE, label_attempts=0, label_error=None)
        )
        self.session.commit()
        return result.rowcount or 0

    def update_item_labels(self, rows: Sequence[dict[str, Any]]) -> None:
        """Cada linha traz descricao_norm mais as colunas label_* a gravar."""
        for row in rows:
            values = {k: v for k, v in row.items() if k != "descricao_norm"}
            self.session.execute(
                update(ItemLabel)
                .where(ItemLabel.descricao_norm == row["descricao_norm"])
                .values(**values)
            )

    def count_item_labels(self) -> dict[str, int]:
        """`fatia:status` -> quantidade."""
        query = select(ItemLabel.sample_slice, ItemLabel.label_status, func.count()).group_by(
            ItemLabel.sample_slice, ItemLabel.label_status
        )
        return {f"{s}:{st}": n for s, st, n in self.session.execute(query)}

    # --- fase 5 (classificador local de itens) ----------------------------------------

    def training_rows(self) -> list[tuple[str, str, str]]:
        """(descricao_norm, objeto, categoria) de todo rotulo ok em item_labels."""
        query = select(ItemLabel.descricao_norm, ItemLabel.objeto, ItemLabel.label_category).where(
            ItemLabel.label_status == LabelStatus.OK
        )
        return [(d, o or "", c) for d, o, c in self.session.execute(query)]

    def objeto_by_descricao(self, descricoes: Sequence[str]) -> dict[str, str]:
        """Objeto de UMA compra exemplo para cada descricao normalizada (contexto da
        validacao, que so tem a descricao)."""
        if not descricoes:
            return {}
        norm = self.DESCRICAO_NORM_SQL
        sql = text(
            f"""select v.d, coalesce(c.objeto, '')
                  from (select {norm} as d, min(i.compra_key) as ck
                          from itens i
                         where {norm} = any(:ds)
                         group by 1) v
                  join compras c on c.compra_key = v.ck"""
        )
        return {d: o for d, o in self.session.execute(sql, {"ds": list(descricoes)})}

    def count_items_to_predict(self, model_id: str, refresh: bool) -> int:
        query = select(func.count()).select_from(Item).where(Item.descricao.is_not(None))
        if not refresh:
            query = query.where(
                (Item.predicted_model.is_(None)) | (Item.predicted_model != model_id)
            )
        return self.session.scalar(query) or 0

    def select_compras_to_predict(self, model_id: str, refresh: bool, limit: int | None) -> list[str]:
        """Chaves das compras com algum item ainda sem previsao deste modelo."""
        query = select(Item.compra_key).where(Item.descricao.is_not(None))
        if not refresh:
            query = query.where(
                (Item.predicted_model.is_(None)) | (Item.predicted_model != model_id)
            )
        query = query.group_by(Item.compra_key).order_by(Item.compra_key)
        if limit:
            query = query.limit(limit)
        return list(self.session.scalars(query))

    def items_with_objeto(self, compra_keys: Sequence[str]) -> list[tuple[str, int, str, str]]:
        """(compra_key, numero_item, descricao, objeto) dos itens dessas compras."""
        query = (
            select(Item.compra_key, Item.numero_item, Item.descricao, Compra.objeto)
            .join(Compra, Compra.compra_key == Item.compra_key)
            .where(Item.compra_key.in_(list(compra_keys)), Item.descricao.is_not(None))
        )
        return [(k, n, d, o or "") for k, n, d, o in self.session.execute(query)]

    def items_for_prediction(self, compra_keys: Sequence[str]) -> list[tuple[Any, ...]]:
        """(compra_key, numero_item, descricao, objeto, unidade, preco estimado,
        material/servico) dos itens dessas compras: o que a categoria e o escopo leem."""
        query = (
            select(
                Item.compra_key,
                Item.numero_item,
                Item.descricao,
                Compra.objeto,
                Item.unidade_medida,
                Item.valor_unitario_estimado,
                Item.material_ou_servico,
            )
            .join(Compra, Compra.compra_key == Item.compra_key)
            .where(Item.compra_key.in_(list(compra_keys)), Item.descricao.is_not(None))
        )
        return [(k, n, d, o or "", u, float(e) if e is not None else None, ms) for k, n, d, o, u, e, ms in self.session.execute(query)]

    def scope_label_rows(self) -> list[tuple[Any, ...]]:
        """Os rotulos de escopo com os campos do item: (categoria, rotulo, split,
        descricao, objeto, unidade, preco estimado, material/servico)."""
        query = (
            select(
                ScopeLabel.category,
                ScopeLabel.label,
                ScopeLabel.split,
                Item.descricao,
                Compra.objeto,
                Item.unidade_medida,
                Item.valor_unitario_estimado,
                Item.material_ou_servico,
            )
            .join(Item, (Item.compra_key == ScopeLabel.compra_key) & (Item.numero_item == ScopeLabel.numero_item))
            .join(Compra, Compra.compra_key == ScopeLabel.compra_key)
            .order_by(ScopeLabel.compra_key, ScopeLabel.numero_item)
        )
        return [(c, l, s, d or "", o or "", u, float(e) if e is not None else None, ms) for c, l, s, d, o, u, e, ms in self.session.execute(query)]

    def update_item_predictions(self, rows: Sequence[dict[str, Any]]) -> None:
        """Cada linha: compra_key, numero_item e as colunas predicted_* e scope_source."""
        if not rows:
            return
        # Tabela Core, nao a entidade ORM: UPDATE em lote (executemany) com WHERE por
        # parametro nao passa pela sincronizacao de sessao, que o ORM exigiria.
        table = Item.__table__
        self.session.execute(
            update(table)
            .where(
                table.c.compra_key == bindparam("b_compra_key"),
                table.c.numero_item == bindparam("b_numero_item"),
            )
            .values(
                predicted_category=bindparam("b_category"),
                predicted_confidence=bindparam("b_confidence"),
                predicted_interest=bindparam("b_interest"),
                predicted_model=bindparam("b_model"),
                predicted_at=bindparam("b_at"),
                predicted_scope=bindparam("b_scope"),
                scope_source=bindparam("b_scope_source"),
            ),
            [
                {
                    "b_compra_key": r["compra_key"],
                    "b_numero_item": r["numero_item"],
                    "b_category": r["predicted_category"],
                    "b_confidence": r["predicted_confidence"],
                    "b_interest": r["predicted_interest"],
                    "b_model": r["predicted_model"],
                    "b_at": r["predicted_at"],
                    "b_scope": r.get("predicted_scope"),
                    "b_scope_source": r.get("scope_source"),
                }
                for r in rows
            ],
        )

    def count_items_by_prediction(self) -> dict[str, int]:
        query = select(Item.predicted_category, func.count()).group_by(Item.predicted_category)
        return {(c or "sem_previsao"): n for c, n in self.session.execute(query)}
