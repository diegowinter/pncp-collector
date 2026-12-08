"""Acesso ao banco das etapas do pipeline (`stages/`), do `status`, do `medir` e do
`exportar`: o que o `DetailRepository` ja fazia mais as consultas do plano (fase 1).

Tabelas novas: `price_status`, `export_rows`, `description_decisions` (formato em
docs/plano_pipeline/CONTRATOS.md, secao 3). `price_status` e `export_rows` sao gravadas
pela diferenca: so a linha que mudou e regravada, entao rodar duas vezes nao altera nada.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert

from .db import MAX_BIND_PARAMS, DetailRepository, FileRow, in_scope_sql, upsert
from .file_rules import KIND_UNREADABLE, MAX_INLINE_BYTES, next_route, skip_contract
from .models import (
    Arquivo,
    Contrato,
    BUDGET_USD_DAY_KEY,
    BUDGET_USD_MONTH_KEY,
    CAPAS_RESCAN_DAYS_KEY,
    CategoryRow,
    CategoryStatus,
    CollectionRun,
    Compra,
    DescriptionDecision,
    DownloadStatus,
    ExportRow,
    ExtractionStatus,
    FileExtraction,
    Item,
    ItemCatalogMatch,
    ItemMatchRequest,
    ItemsStatus,
    PriceStatus,
    Setting,
)

STAGE_RUN_PREFIX = "etapa:"
LEGACY_MATCH_DATASET = "casamento_itens"
STOPPED_BUDGET = "teto"  # o mesmo valor de `stages.base.STOPPED_BUDGET`

_BUDGET_TEXT = {
    BUDGET_USD_DAY_KEY: "Teto de gasto das etapas pagas, em dolares por dia. 0 = nenhuma chamada paga.",
    BUDGET_USD_MONTH_KEY: "Teto de gasto das etapas pagas, em dolares por mes. 0 = nenhuma chamada paga.",
}
#: colunas que nao entram na comparacao "a linha mudou?"
_CONTROL = {"collected_at", "updated_at", "run_id", "published_at"}
_PRICE_KEY = ("compra_key", "numero_item", "sequencial_resultado")


def _content_columns(model: Any) -> list[str]:
    return [c.name for c in model.__table__.columns if c.name not in _CONTROL and c.name not in _PRICE_KEY]


def _same(a: Any, b: Any) -> bool:
    """Texto vazio e nulo contam como iguais; numero compara pelo valor, nao pelas casas."""
    a = None if a == "" else a
    b = None if b == "" else b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, Decimal) or isinstance(b, Decimal):
        return Decimal(str(a)) == Decimal(str(b))
    return a == b


class StageRepository(DetailRepository):
    # --- parametros (settings) --------------------------------------------------------

    def budget_limits(self, default_day: float, default_month: float) -> tuple[float, float]:
        """(teto do dia, teto do mes), em dolares. O banco manda; na primeira vez grava o
        padrao (o do `.env`), que dali em diante so serve de semente."""
        out = []
        for key, default in ((BUDGET_USD_DAY_KEY, default_day), (BUDGET_USD_MONTH_KEY, default_month)):
            row = self.session.get(Setting, key)
            if row is None:
                self.session.add(Setting(key=key, value=f"{default:g}", description=_BUDGET_TEXT[key]))
                self.session.commit()
                out.append(float(default))
            else:
                out.append(float(row.value))
        return out[0], out[1]

    def capas_rescan_days(self, default: int) -> int:
        """Cauda da coleta incremental, em dias. O banco manda; na primeira vez grava o
        padrao (o do `.env`)."""
        row = self.session.get(Setting, CAPAS_RESCAN_DAYS_KEY)
        if row is None:
            self.session.add(
                Setting(
                    key=CAPAS_RESCAN_DAYS_KEY,
                    value=str(default),
                    description="Coleta incremental: quantos dias, depois de fechado, um dia de atualizacao "
                    "do PNCP ainda e buscado de novo (0 = cada dia e buscado uma vez so).",
                )
            )
            self.session.commit()
            return default
        return max(0, int(float(row.value)))

    def spent_usd(self, since: datetime) -> float:
        """Gasto registrado pelas etapas desde `since` (`collection_runs`, `etapa:*`)."""
        query = text(
            "select coalesce(sum((stats->>'cost_usd')::numeric), 0) from collection_runs "
            "where dataset like :prefix and started_at >= :since and stats ? 'cost_usd'"
        )
        return float(self.session.execute(query, {"prefix": f"{STAGE_RUN_PREFIX}%", "since": since}).scalar() or 0)

    def average_cost(self, model: Any, default: float) -> float:
        """Custo medio, em dolares, de uma unidade ja paga (arquivo, pedido, descricao)."""
        value = self.session.scalar(select(func.avg(model.cost_usd)).where(model.cost_usd.is_not(None)))
        return float(value) if value else default

    def active_categories(self) -> list[str]:
        query = select(CategoryRow.name).where(CategoryRow.status == CategoryStatus.ATIVA).order_by(CategoryRow.name)
        return list(self.session.scalars(query))

    # --- registro de rodada -----------------------------------------------------------

    def last_stage_runs(self) -> dict[str, CollectionRun]:
        """A ultima rodada registrada de cada etapa (`etapa:<nome>` -> linha)."""
        latest = (
            select(CollectionRun.dataset, func.max(CollectionRun.id).label("id"))
            .where(CollectionRun.dataset.like(f"{STAGE_RUN_PREFIX}%"))
            .group_by(CollectionRun.dataset)
            .subquery()
        )
        query = select(CollectionRun).join(latest, CollectionRun.id == latest.c.id)
        return {run.dataset[len(STAGE_RUN_PREFIX) :]: run for run in self.session.scalars(query)}

    def last_match_start(self, stage_name: str) -> datetime | None:
        """Inicio da ultima rodada de casamento que terminou (inteira, ou parada so pelo
        teto de gasto): a da etapa, senao a do comando antigo. Extracao mais nova que isso pede casamento de novo."""
        query = text(
            """
            select max(started_at) from collection_runs
             where finished_at is not null
               and ((dataset = :stage and coalesce(stats->>'stopped', '') in ('', :budget))
                    or (dataset = :legacy and not exists
                        (select 1 from collection_runs x where x.dataset = :stage and x.finished_at is not null
                            and coalesce(x.stats->>'stopped', '') in ('', :budget))))
            """
        )
        return self.session.execute(
            query, {"stage": f"{STAGE_RUN_PREFIX}{stage_name}", "legacy": LEGACY_MATCH_DATASET, "budget": STOPPED_BUDGET}
        ).scalar()

    # --- pendencias das etapas ---------------------------------------------------------

    def compras_without_items(self, max_attempts: int | None, count_only: bool = False) -> list[Any]:
        """Compras cujos itens ainda nao foram baixados (pendente, ou erro ate o maximo
        de tentativas), em ordem estavel. Todas as compras: o item decide, nao a capa.
        `count_only` devolve so as chaves."""
        query = select(Compra.compra_key if count_only else Compra).where(
            Compra.items_status.in_([ItemsStatus.PENDENTE, ItemsStatus.ERRO])
        )
        if max_attempts is not None:
            query = query.where(~((Compra.items_status == ItemsStatus.ERRO) & (Compra.items_attempts >= max_attempts)))
        return list(self.session.scalars(query.order_by(Compra.compra_key)))

    def stored_items(self, compra_keys: Sequence[str]) -> dict[str, dict[int, dict[str, Any]]]:
        """compra -> numero_item -> os campos que `collect_rules.item_changes` compara, dos
        itens ja gravados dessas compras (compra nova nao aparece)."""
        out: dict[str, dict[int, dict[str, Any]]] = {}
        if not compra_keys:
            return out
        query = select(
            Item.compra_key,
            Item.numero_item,
            Item.descricao,
            Item.data_atualizacao,
            Item.situacao_compra_item_nome,
            Item.tem_resultado,
            Item.results_fetched_at,
        ).where(Item.compra_key.in_(list(compra_keys)))
        for row in self.session.execute(query):
            out.setdefault(row[0], {})[row[1]] = {
                "descricao": row[2],
                "data_atualizacao": row[3],
                "situacao_compra_item_nome": row[4],
                "tem_resultado": row[5],
                "results_fetched_at": row[6],
            }
        return out

    def reopen_items(self, compra_key: str, repredict: Sequence[int], refetch_results: Sequence[int]) -> None:
        """Item baixado de novo que mudou: sem `predicted_model` a etapa `classificar` o
        preve de novo; sem `results_fetched_at` a etapa `precos` busca o resultado de novo.
        Sem commit: vai junto com a gravacao dos itens."""
        if repredict:
            self.session.execute(
                update(Item)
                .where(Item.compra_key == compra_key, Item.numero_item.in_(list(repredict)))
                .values(predicted_model=None)
            )
        if refetch_results:
            self.session.execute(
                update(Item)
                .where(Item.compra_key == compra_key, Item.numero_item.in_(list(refetch_results)))
                .values(results_fetched_at=None)
            )

    def match_pending_compras(self, min_interest: float, compra_keys: Iterable[str], since: datetime | None) -> list[str]:
        """Compras do recorte que as regras do casamento precisam (re)ver: com preco
        valido de item de interesse ainda sem situacao, ou com algo gravado depois de
        `since` (a ultima rodada de casamento): extracao de arquivo, capa de ata ou de
        contrato que entrou ou mudou (fase 2), resultado buscado de novo (fase 2), linhas
        do documento que o casamento passou a pular ou deixou de pular (fase 4). E as que
        tem ligacao ainda sem conferencia de preco (gravada antes da fase 5)."""
        wanted = set(compra_keys)
        found = set(
            self.session.scalars(
                text(
                    """
                    select distinct r.compra_key
                      from itens_resultados r
                      join itens i on i.compra_key = r.compra_key and i.numero_item = r.numero_item
                      left join item_match_status s on s.compra_key = r.compra_key and s.numero_item = r.numero_item
                           and s.sequencial_resultado = r.sequencial_resultado
                     where r.is_valid and s.compra_key is null
                       and i.predicted_interest >= :limiar
                       and i.situacao_compra_item_nome = 'Homologado' and i.tem_resultado
                       and """
                    + in_scope_sql("i")
                ),
                {"limiar": min_interest},
            )
        )
        # ligacao gravada antes da fase 5 do plano, sem conferencia de preco: refaz uma vez
        found.update(self.session.scalars(text("select distinct compra_key from item_matches where price_check is null")))
        if since is not None:
            found.update(
                key
                for key in self.session.scalars(
                    text(
                        """
                        select a.compra_key from file_extractions e
                          join atas a on a.numero_controle_pncp_ata = e.documento_id
                         where e.documento_tipo = 'ata' and e.status = 'ok'
                           and (e.extracted_at > :since or e.lines_changed_at > :since)
                         union
                        select c.compra_key from file_extractions e
                          join contratos c on c.numero_controle_pncp = e.documento_id
                         where e.documento_tipo = 'contrato' and e.status = 'ok'
                           and (e.extracted_at > :since or e.lines_changed_at > :since)
                         union
                        select coalesce(compra_key, numero_controle_pncp_compra) from atas
                         where capa_changed_at > :since
                         union
                        select coalesce(compra_key, numero_controle_pncp_compra) from contratos
                         where capa_changed_at > :since
                         union
                        select compra_key from itens_resultados where updated_at > :since
                        """
                    ),
                    {"since": since},
                )
                if key
            )
        return sorted(found & wanted)

    def count_waiting_match_requests(self) -> int:
        return self.session.scalar(
            select(func.count()).select_from(ItemMatchRequest).where(ItemMatchRequest.status == ExtractionStatus.ENVIADO)
        ) or 0

    def count_waiting_catalog(self) -> int:
        return self.session.scalar(
            select(func.count()).select_from(ItemCatalogMatch).where(ItemCatalogMatch.status == ExtractionStatus.ENVIADO)
        ) or 0

    def catalog_unanswered(self, norms: Iterable[str]) -> set[str]:
        """Das descricoes dadas, as que ja estao na fila do catalogo sem resposta `ok`."""
        wanted = set(norms)
        query = select(ItemCatalogMatch.descricao_norm).where(ItemCatalogMatch.status != ExtractionStatus.OK)
        return {norm for norm in self.session.scalars(query) if norm in wanted}

    def catalog_unsent(self, norms: Iterable[str]) -> set[str]:
        """Das descricoes dadas, as que estao na fila do catalogo como `pendente` e sem
        lote: entraram numa rodada que caiu antes do envio (chave do Gemini recusada no
        vetor, em 2026-12-08) e tem de ser enviadas de novo."""
        wanted = set(norms)
        query = select(ItemCatalogMatch.descricao_norm).where(
            ItemCatalogMatch.status == "pendente", ItemCatalogMatch.batch_name.is_(None)
        )
        return {norm for norm in self.session.scalars(query) if norm in wanted}

    def catalog_queue_to_embed(self, model: str) -> list[Any]:
        """(descricao normalizada, descricao) das descricoes da fila do catalogo SEM
        resposta e sem vetor deste modelo. So elas precisam de vetor: a que ja tem
        resposta `ok` nao volta a ser enviada (`catalog_matches_to_embed` devolveria
        tambem as 25 mil respondidas com vetor de outro provedor, e pagaria por elas)."""
        query = select(ItemCatalogMatch.descricao_norm, ItemCatalogMatch.descricao).where(
            ItemCatalogMatch.status != ExtractionStatus.OK,
            ItemCatalogMatch.embedding.is_(None) | ItemCatalogMatch.embedding_model.is_distinct_from(model),
        )
        return list(self.session.execute(query.order_by(ItemCatalogMatch.descricao_norm)))

    def seed_catalog_descriptions(self, rows: Sequence[dict[str, Any]]) -> int:
        """Poe na fila do catalogo as descricoes dadas ({descricao_norm, descricao,
        material_ou_servico}); as que ja existem ficam como estao."""
        size = MAX_BIND_PARAMS // len(ItemCatalogMatch.__table__.columns)
        for start in range(0, len(rows), size):
            self.session.execute(insert(ItemCatalogMatch).values(list(rows[start : start + size])).on_conflict_do_nothing())
        return len(rows)

    # --- leitura para `codificar` e `publicar` ----------------------------------------

    def valid_interest_prices(self, min_interest: float) -> list[Any]:
        """Todo preco valido de item de interesse, com a situacao do casamento. Quem e
        alvo de categoria ativa e decidido depois, por `publish_rules.target_category`.
        NAO filtra pelo escopo: o preco de item fora do escopo continua na lista, para
        ganhar estado `retido` com o motivo (`publish_rules.decide`)."""
        return list(
            self.session.execute(
                text(
                    """
                    select r.compra_key, r.numero_item, r.sequencial_resultado, i.predicted_category,
                           i.descricao, i.unidade_medida, i.valor_unitario_estimado, r.quantidade_homologada,
                           r.valor_unitario_homologado, r.nome_razao_social_fornecedor, r.data_resultado,
                           s.status, s.reason, i.material_ou_servico, i.predicted_scope, i.scope_source,
                           r.is_winner, i.criterio_julgamento_nome
                      from itens_resultados r
                      join itens i on i.compra_key = r.compra_key and i.numero_item = r.numero_item
                      left join item_match_status s on s.compra_key = r.compra_key and s.numero_item = r.numero_item
                           and s.sequencial_resultado = r.sequencial_resultado
                     where r.is_valid and i.predicted_interest >= :limiar
                       and i.situacao_compra_item_nome = 'Homologado' and i.tem_resultado
                     order by 1, 2, 3
                    """
                ),
                {"limiar": min_interest},
            )
        )

    def publish_inputs(self) -> dict[str, list[Any]]:
        """Ligacoes unicas, capas dos documentos, links e UF: o que `publish_rules.Context`
        precisa alem dos precos. As posicoes iniciais de `matches` e `documents` sao as de
        `plaseg_export_inputs`, para a escolha do documento ser a mesma."""
        run = lambda sql: list(self.session.execute(text(sql)))  # noqa: E731
        return {
            "matches": run(
                """
                select m.compra_key, m.numero_item, m.sequencial_resultado, m.documento_tipo,
                       m.documento_id, m.sequencial_documento,
                       case when m.extracted_index is not null
                            then e.items -> m.extracted_index ->> 'desc' end,
                       a.url, m.extracted_index, m.method,
                       case when m.extracted_index is not null
                            then e.items -> m.extracted_index -> 'vu' end,
                       case when m.extracted_index is not null
                            then e.items -> m.extracted_index -> 'qtd' end,
                       m.confidence, m.price_check, m.quantity_check, m.pdf_unit_price,
                       case when m.extracted_index is not null
                            then e.items -> m.extracted_index ->> 'marca' end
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
                select 'ata', numero_controle_pncp_ata, nome_orgao, cnpj_orgao, null, vigencia_fim, data_assinatura,
                       false, objeto_contratacao, (cancelado or data_cancelamento is not null)
                  from atas
                 where numero_controle_pncp_ata in
                       (select documento_id from item_matches where kind = 'unico' and documento_tipo = 'ata')
                 union all
                select 'contrato', numero_controle_pncp, orgao_entidade_razao_social, orgao_entidade_cnpj,
                       unidade_orgao_uf_sigla, data_vigencia_fim, data_assinatura, derived_from_ata, objeto_contrato,
                       false
                  from contratos
                 where numero_controle_pncp in
                       (select documento_id from item_matches where kind = 'unico' and documento_tipo = 'contrato')
                """
            ),
            # fase 5: por que a ligacao que seria unica ficou fraca (motivo do `retido`)
            "weak": run(
                """
                select distinct compra_key, numero_item, sequencial_resultado, weak_reason
                  from item_matches where kind = 'fraco' and weak_reason is not null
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
            # contrato casado so pela capa: o link e o do arquivo principal dele
            "cover_links": run(
                """
                select documento_id, url from arquivos
                 where url is not null and documento_id in (select documento_id from item_matches where kind = 'unico')
                 order by documento_id, is_target_type desc, sequencial_documento
                """
            ),
        }

    def catalog_answers(self) -> dict[str, tuple[Any, ...]]:
        """descricao normalizada -> (catalog_tipo, class_code, class_name, item_code,
        confidence) das descricoes que a etapa automatica do catalogo ja respondeu."""
        query = select(
            ItemCatalogMatch.descricao_norm,
            ItemCatalogMatch.catalog_tipo,
            ItemCatalogMatch.class_code,
            ItemCatalogMatch.class_name,
            ItemCatalogMatch.item_code,
            ItemCatalogMatch.confidence,
        ).where(ItemCatalogMatch.status == ExtractionStatus.OK)
        return {row[0]: tuple(row[1:]) for row in self.session.execute(query)}

    def catalog_family_items(self, classes: Iterable[tuple[str, int]]) -> list[tuple[Any, ...]]:
        """Os itens das classes pedidas: (tipo, codigo, descricao, classe, nome da classe,
        contexto da classe). E a familia que o conferidor de codigo le (fase 6)."""
        wanted = sorted(set(classes))
        if not wanted:
            return []
        query = text(
            """
            select i.tipo, i.codigo, i.descricao, i.class_code, c.name, c.context
              from catalog_items i
              join catalog_classes c on c.tipo = i.tipo and c.class_code = i.class_code
             where i.tipo = :tipo and i.class_code = any(:classes)
             order by i.codigo
            """
        )
        out: list[tuple[Any, ...]] = []
        for tipo in sorted({t for t, _ in wanted}):
            codes = [code for t, code in wanted if t == tipo]
            out.extend(tuple(row) for row in self.session.execute(query, {"tipo": tipo, "classes": codes}))
        return out

    def catalog_items_by_code(self, codes: Iterable[tuple[str, int]]) -> dict[tuple[str, int], tuple[Any, ...]]:
        """(tipo, codigo) -> (descricao do item, nome da classe, contexto da classe)."""
        wanted = sorted(set(codes))
        out: dict[tuple[str, int], tuple[Any, ...]] = {}
        query = text(
            """
            select i.tipo, i.codigo, i.descricao, c.name, c.context
              from catalog_items i
              join catalog_classes c on c.tipo = i.tipo and c.class_code = i.class_code
             where i.tipo = :tipo and i.codigo = any(:codes)
            """
        )
        for tipo in sorted({t for t, _ in wanted}):
            codes_of = [code for t, code in wanted if t == tipo]
            for row in self.session.execute(query, {"tipo": tipo, "codes": codes_of}):
                out[(row[0], row[1])] = tuple(row[2:])
        return out

    def description_decisions(self) -> list[DescriptionDecision]:
        return list(self.session.scalars(select(DescriptionDecision)))

    def upsert_description_decisions(self, rows: Sequence[dict[str, Any]]) -> int:
        return upsert(self.session, DescriptionDecision, rows)

    def file_wait_state(
        self,
        min_interest: float,
        compra_keys: Sequence[str],
        download_max_attempts: int | None,
        extraction_max_attempts: int | None,
        winners: Mapping[str, Collection[str]] | None = None,
    ) -> tuple[dict[str, tuple[int, int]], set[str]]:
        """(compra -> (arquivos ainda por ler, quantos deles ja enviados em lote), compras
        com algum arquivo listado). "Por ler": falta baixar, ou esta baixado e ainda tem
        caminho ate o Gemini (`file_rules.next_route`: tentativa, blocos, texto); o que
        esgotou os caminhos, ou nao tem conserto, nao conta. Com `winners` (compra ->
        fornecedores com preco ativo), o contrato de quem nao venceu nada nao conta nem
        como arquivo listado (`files_to_work`)."""
        if winners is None:
            pairs, listed = self.files_to_read_by_compra(min_interest, compra_keys=compra_keys)
        else:
            pairs, listed, _ = self.files_to_work(min_interest, compra_keys, winners)
        extraction = {
            (row[0], row[1], row[2]): tuple(row[3:])
            for row in self.session.execute(
                select(
                    FileExtraction.documento_tipo,
                    FileExtraction.documento_id,
                    FileExtraction.sequencial_documento,
                    FileExtraction.status,
                    FileExtraction.attempts,
                    FileExtraction.error,
                    FileExtraction.checks,
                )
            )
        }
        sizes = self.file_sizes([row.key for _, row in pairs if row.download_status == DownloadStatus.OK])
        out: dict[str, tuple[int, int]] = {}
        for compra, row in pairs:
            waiting = sent = False
            if row.download_status != DownloadStatus.OK:
                exhausted = download_max_attempts is not None and row.download_attempts >= download_max_attempts
                waiting = bool(row.url) and not (row.download_status == DownloadStatus.ERRO and exhausted)
            else:
                status, attempts, error, checks = extraction.get(row.key, (None, 0, None, None))
                if status == ExtractionStatus.ENVIADO:
                    waiting = sent = True
                elif status != ExtractionStatus.OK:  # o relido (`reread`) ja tem leitura: nao segura o preco
                    route = next_route(
                        row.file_ext, sizes.get(row.key), status, error, checks, attempts or 0, extraction_max_attempts
                    )
                    waiting = route is not None and route.kind != KIND_UNREADABLE
            if waiting:
                total, in_batch = out.get(compra, (0, 0))
                out[compra] = (total + 1, in_batch + sent)
        return out, listed

    def file_sizes(self, keys: Collection[tuple[str, str, int]]) -> dict[tuple[str, str, int], int]:
        wanted = set(keys)
        if not wanted:
            return {}
        query = select(
            Arquivo.documento_tipo, Arquivo.documento_id, Arquivo.sequencial_documento, Arquivo.size_bytes
        ).where(Arquivo.size_bytes > MAX_INLINE_BYTES)
        return {tuple(row[:3]): row[3] for row in self.session.execute(query) if tuple(row[:3]) in wanted}

    def winners_by_compra(self, price_keys: Collection[tuple[str, int, int]]) -> dict[str, set[str]]:
        """compra -> fornecedores (CNPJ ou CPF) dos precos dados. Os precos sao os
        precos-alvo dentro do escopo: e o "item ativo" da regra de pular contrato."""
        wanted = set(price_keys)
        compras = sorted({key[0] for key in wanted})
        out: dict[str, set[str]] = {}
        query = text(
            "select compra_key, numero_item, sequencial_resultado, ni_fornecedor from itens_resultados "
            "where is_valid and compra_key = any(:compras)"
        )
        for start in range(0, len(compras), 5000):
            for row in self.session.execute(query, {"compras": compras[start : start + 5000]}):
                if tuple(row[:3]) in wanted:
                    out.setdefault(row[0], set())
                    if row[3]:
                        out[row[0]].add(row[3])
        return out

    def files_to_work(
        self, min_interest: float, compra_keys: Sequence[str], winners: Mapping[str, Collection[str]]
    ) -> tuple[list[tuple[str, FileRow]], set[str], int]:
        """Os arquivos que a etapa `pdfs` baixa e le: os de `files_to_read_by_compra`
        menos os de contrato cujo fornecedor (capa do PNCP) nao venceu nenhum item ativo
        da compra (`file_rules.skip_contract`). Devolve (pares (compra, arquivo), compras
        com arquivo listado que vale ler, quantos arquivos foram pulados)."""
        pairs, _ = self.files_to_read_by_compra(min_interest, compra_keys=compra_keys)
        contracts = sorted({row.documento_id for _, row in pairs if row.documento_tipo == "contrato"})
        cover: dict[str, str | None] = {}
        for start in range(0, len(contracts), 5000):
            cover.update(
                self.session.execute(
                    select(Contrato.numero_controle_pncp, Contrato.ni_fornecedor).where(
                        Contrato.numero_controle_pncp.in_(contracts[start : start + 5000])
                    )
                ).all()
            )
        kept: list[tuple[str, FileRow]] = []
        skipped = 0
        for compra, row in pairs:
            if row.documento_tipo == "contrato" and skip_contract(cover.get(row.documento_id), sorted(winners.get(compra, ()))):
                skipped += 1
            else:
                kept.append((compra, row))
        return kept, {compra for compra, _ in kept}, skipped

    # --- gravacao pela diferenca -------------------------------------------------------

    def _sync(self, model: Any, rows: Sequence[dict[str, Any]], extra: dict[str, Any], dry_run: bool) -> dict[str, int]:
        columns = _content_columns(model)
        key_columns = [getattr(model, name) for name in _PRICE_KEY]
        current = {
            tuple(row[:3]): row[3:]
            for row in self.session.execute(select(*key_columns, *(getattr(model, c) for c in columns)))
        }
        changed: list[dict[str, Any]] = []
        created = 0
        seen: set[tuple[Any, ...]] = set()
        for row in rows:
            key = tuple(row[name] for name in _PRICE_KEY)
            seen.add(key)
            old = current.get(key)
            if old is None:
                created += 1
            elif all(_same(row.get(c), value) for c, value in zip(columns, old)):
                continue
            changed.append({c: row.get(c) for c in (*_PRICE_KEY, *columns)} | extra)
        gone = [key for key in current if key not in seen]
        report = {"created": created, "updated": len(changed) - created, "deleted": len(gone)}
        if dry_run:
            return report
        upsert(self.session, model, changed)
        for start in range(0, len(gone), 5000):
            self.session.execute(delete(model).where(tuple_(*key_columns).in_(gone[start : start + 5000])))
        return report

    def sync_price_status(self, rows: Sequence[dict[str, Any]], run_id: int | None, dry_run: bool = False) -> dict[str, int]:
        """Deixa `price_status` igual a `rows`; so a linha que mudou ganha o `run_id`."""
        return self._sync(PriceStatus, rows, {"run_id": run_id}, dry_run)

    def sync_export_rows(self, rows: Sequence[dict[str, Any]], run_id: int | None, dry_run: bool = False) -> dict[str, int]:
        """Deixa `export_rows` igual a `rows`: substitui a linha que mudou e apaga a que
        deixou de valer (o motivo fica em `price_status`)."""
        return self._sync(ExportRow, rows, {"run_id": run_id, "published_at": func.now()}, dry_run)

    # --- status, medir e exportar ------------------------------------------------------

    def price_funnel(self) -> list[tuple[str, str, str, str | None, int]]:
        """(categoria, etapa, situacao, motivo, precos) de `price_status`."""
        query = (
            select(PriceStatus.category, PriceStatus.stage, PriceStatus.status, PriceStatus.reason, func.count())
            .group_by(PriceStatus.category, PriceStatus.stage, PriceStatus.status, PriceStatus.reason)
            .order_by(PriceStatus.category, PriceStatus.stage, PriceStatus.status, PriceStatus.reason)
        )
        return [tuple(row) for row in self.session.execute(query)]

    def export_rows(self) -> list[ExportRow]:
        query = select(ExportRow).order_by(
            ExportRow.grupo_plaseg, ExportRow.nome, ExportRow.tipo_item, ExportRow.valor_homologado,
            ExportRow.compra_key, ExportRow.numero_item, ExportRow.sequencial_resultado,
        )  # fmt: skip
        return list(self.session.scalars(query))

    # --- comando `categoria` (fase 7 do plano) -----------------------------------------

    def category_row(self, name: str, create: bool = False) -> CategoryRow | None:
        row = self.session.get(CategoryRow, name)
        if row is None and create:
            row = CategoryRow(name=name, status=CategoryStatus.RASCUNHO, progress={})
            self.session.add(row)
            self.session.flush()
        return row

    def category_rows(self) -> list[CategoryRow]:
        return list(self.session.scalars(select(CategoryRow).order_by(CategoryRow.name)))

    def save_category(self, name: str, status: str | None = None, step: str | None = None, data: Mapping[str, Any] | None = None, config_hash: str | None = None) -> CategoryRow:
        """Grava o estado e o que o passo fechou (`progress[step]`, por cima do que havia
        nesse passo). Faz commit."""
        row = self.category_row(name, create=True)
        if status is not None and status != row.status:
            row.status = status
            if status == CategoryStatus.ATIVA:
                row.activated_at = func.now()
        if step is not None:
            row.progress = {**(row.progress or {}), step: {**((row.progress or {}).get(step) or {}), **(data or {})}}
        if config_hash is not None:
            row.config_hash = config_hash
        self.session.commit()
        return row

    def sieve_descriptions(self, pattern: str) -> list[tuple[str, str, int, bool]]:
        """As descricoes distintas de `itens` que batem na regex (sintaxe do Postgres):
        (descricao normalizada, um exemplo, quantos itens, ja tem linha em `item_labels`)."""
        norm = self.DESCRICAO_NORM_SQL
        sql = text(
            f"""
            with d as (
                select {norm} as norm, min(i.descricao) as descricao, count(*) as n
                  from itens i
                 where i.descricao is not null and i.descricao ~* :pattern
                 group by 1
            )
            select d.norm, d.descricao, d.n, l.descricao_norm is not null
              from d left join item_labels l on l.descricao_norm = d.norm
            """
        )
        return [tuple(row) for row in self.session.execute(sql, {"pattern": pattern})]

    def labels_without_category(self, pattern: str, name: str, count_only: bool = True) -> int:
        """Rotulos ja dados na vizinhanca (a regex) SEM a categoria existir: a resposta do
        rotulador nao traz a chance dela. Rotulo corrigido a mao nao conta. Com
        `count_only=False`, devolve-os a `pendente` (o rotulo antigo fica na linha ate o
        novo chegar) e faz commit."""
        where = (
            "descricao ~* :pattern and label_status = 'ok' "
            "and not (coalesce(label_probabilities, '{}'::jsonb) ? :name) "
            "and coalesce(label_model, '') not like 'manual%'"
        )
        params = {"pattern": pattern, "name": name}
        if count_only:
            return int(self.session.execute(text(f"select count(*) from item_labels where {where}"), params).scalar() or 0)
        result = self.session.execute(
            text(f"update item_labels set label_status = 'pendente', label_attempts = 0, label_error = null where {where}"), params
        )
        self.session.commit()
        return result.rowcount or 0

    def pending_labels(self, pattern: str) -> int:
        sql = text("select count(*) from item_labels where descricao ~* :pattern and label_status in ('pendente', 'erro')")
        return int(self.session.execute(sql, {"pattern": pattern}).scalar() or 0)

    def label_unit_cost(self, default: float) -> float:
        """Custo medio, em dolares, de uma descricao rotulada (rodadas `rotulos_itens`)."""
        sql = text(
            "select sum((stats->>'cost_usd')::numeric), sum((stats->>'calls')::numeric) from collection_runs "
            "where dataset = 'rotulos_itens' and stats ? 'calls' and (stats->>'calls')::numeric > 0"
        )
        cost, calls = self.session.execute(sql).one()
        return float(cost) / float(calls) if cost and calls else default

    def category_labels(self, name: str, pattern: str | None, near: float = 0.2) -> list[tuple[Any, ...]]:
        """Os rotulos para ler um a um: os da categoria e, na vizinhanca, os que o
        rotulador quase pos nela. (descricao normalizada, descricao, objeto, rotulo,
        chance da categoria, quem rotulou)."""
        sql = text(
            """
            select descricao_norm, descricao, objeto, label_category,
                   (label_probabilities->>:name)::numeric, label_model
              from item_labels
             where label_status = 'ok'
               and (label_category = :name
                    or (cast(:pattern as text) is not null and descricao ~* :pattern
                        and (label_probabilities->>:name)::numeric >= :near))
             order by (label_category = :name) desc, descricao_norm
            """
        )
        return [tuple(row) for row in self.session.execute(sql, {"name": name, "pattern": pattern, "near": near})]

    def correct_labels(self, corrections: Mapping[str, str], model: str) -> int:
        """Rotulo corrigido a mao: descricao normalizada -> categoria. Faz commit."""
        from .models import ItemLabel

        done = 0
        for norm, category in corrections.items():
            result = self.session.execute(
                update(ItemLabel)
                .where(ItemLabel.descricao_norm == norm)
                .values(
                    label_category=category,
                    label_status="ok",
                    label_confidence=Decimal("1"),
                    label_interest=Decimal("0") if category == "outros" else Decimal("1"),
                    label_model=model,
                    labeled_at=func.now(),
                )
            )
            done += result.rowcount or 0
        self.session.commit()
        return done

    def label_state(self) -> tuple[int, datetime | None, dict[str, int]]:
        """(rotulos `ok`, o mais novo deles, quantos por categoria): o que o treino le."""
        total, newest = self.session.execute(text("select count(*), max(labeled_at) from item_labels where label_status = 'ok'")).one()
        by = dict(self.session.execute(text("select label_category, count(*) from item_labels where label_status = 'ok' group by 1")).all())
        return int(total or 0), newest, {str(k): int(v) for k, v in by.items()}

    def items_to_compare(self, min_interest: float, pattern: str | None, sample_percent: float = 0.0) -> list[tuple[Any, ...]]:
        """Itens para comparar a previsao de agora com a de um modelo novo: os de
        interesse (`origem = interesse`), os da vizinhanca da categoria (`peneira`) e,
        com `sample_percent`, uma amostra do resto (`amostra`). Cada linha: (compra,
        numero, descricao, objeto, categoria prevista, interesse previsto, origem)."""
        base = """
            select i.compra_key, i.numero_item, i.descricao, coalesce(c.objeto, ''), i.predicted_category,
                   i.predicted_interest, '{origin}'
              from itens i {sample} join compras c on c.compra_key = i.compra_key
             where i.descricao is not null and {where}
        """
        interest = "(i.predicted_interest >= :limiar or i.predicted_category <> 'outros')"
        rows = [tuple(r) for r in self.session.execute(text(base.format(origin="interesse", sample="", where=interest)), {"limiar": min_interest})]
        seen = {(r[0], r[1]) for r in rows}
        if pattern:
            sql = text(base.format(origin="peneira", sample="", where="i.descricao ~* :pattern"))
            for r in self.session.execute(sql, {"pattern": pattern}):
                if (r[0], r[1]) not in seen:
                    seen.add((r[0], r[1]))
                    rows.append(tuple(r))
        if sample_percent:
            sql = text(base.format(origin="amostra", sample=f"tablesample system ({float(sample_percent):g}) repeatable (7)", where="true"))
            for r in self.session.execute(sql):
                if (r[0], r[1]) not in seen:
                    seen.add((r[0], r[1]))
                    rows.append(tuple(r))
        return rows

    def category_item_examples(self, name: str, limit: int = 100) -> list[tuple[Any, ...]]:
        """Itens que a previsao pos na categoria: (descricao, objeto, interesse, escopo)."""
        sql = text(
            """
            select i.descricao, coalesce(c.objeto, ''), i.predicted_interest, i.predicted_scope
              from itens i join compras c on c.compra_key = i.compra_key
             where i.predicted_category = :name
             order by md5(i.compra_key || ':' || i.numero_item) limit :limit
            """
        )
        return [tuple(row) for row in self.session.execute(sql, {"name": name, "limit": limit})]

    def category_descriptions(self, name: str, limit: int = 2000) -> list[str]:
        """Descricoes da categoria para a proposta de catalogo: as rotuladas e, se forem
        poucas, as dos itens que a previsao pos nela."""
        rows = list(
            self.session.scalars(
                text("select descricao from item_labels where label_status = 'ok' and label_category = :name order by md5(descricao_norm) limit :limit"),
                {"name": name, "limit": limit},
            )
        )
        if len(rows) < 200:
            known = {r.lower() for r in rows}
            more = self.session.scalars(
                text("select distinct descricao from itens where predicted_category = :name and descricao is not null limit :limit"),
                {"name": name, "limit": limit},
            )
            rows.extend(d for d in more if d.lower() not in known)
        return rows[:limit]

    def catalog_class_names(self) -> dict[tuple[str, int], str]:
        return {(tipo, code): name for tipo, code, name in self.session.execute(text("select tipo, class_code, name from catalog_classes"))}

    def pilot_verdicts(self, name: str) -> list[dict[str, Any]]:
        sql = text("select escopo, casamento, preco, codigo, enriquecida, linha from audit_verdicts where audit = :audit")
        return [dict(row._mapping) for row in self.session.execute(sql, {"audit": f"piloto:{name}"})]

    def save_pilot_verdicts(self, rows: Sequence[dict[str, Any]]) -> int:
        from .models import AuditVerdict

        count = upsert(self.session, AuditVerdict, list(rows))
        self.session.commit()
        return count
