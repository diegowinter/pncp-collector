"""Modelo de dados (SQLAlchemy 2.0) das atas e contratos coletados.

Convencao de nomes: as colunas que vem do PNCP mantem o nome da API, apenas
convertido de camelCase para snake_case (`dataAssinatura` -> `data_assinatura`),
inclusive as de objetos aninhados, que carregam o caminho no nome
(`orgaoEntidade.razaoSocial` -> `orgao_entidade_razao_social`). So os campos de
controle nossos ficam em ingles: `collected_at`, `updated_at`, `raw`,
`suspicious`, `derived_from_ata`, `detail_status`, `is_winner` e afins.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class StampMixin:
    """Quando a linha entrou e quando foi tocada pela ultima vez."""

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ControlMixin(StampMixin):
    """Campos de controle nossos das capas, sem contrapartida no PNCP."""

    suspicious: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    suspicious_reasons: Mapped[list[str] | None] = mapped_column(JSONB)
    raw: Mapped[dict] = mapped_column(JSONB)


class DetailStatus:
    """Estado do detalhamento (fase 2) de uma capa. Ver README, § Detalhamento."""

    PENDENTE = "pendente"
    OK = "ok"
    SEM_IDENTIFICACAO = "sem_identificacao"
    SEM_ARQUIVO = "sem_arquivo"
    SEM_HOMOLOGADO = "sem_homologado"
    ERRO = "erro"


class ItemsStatus:
    """Estado da busca de itens de uma compra."""

    PENDENTE = "pendente"
    OK = "ok"
    SEM_ITENS = "sem_itens"
    ERRO = "erro"


class TriageStatus:
    """Estado da triagem por objeto (fase 3) de uma compra. Ver triage_rules."""

    PENDENTE = "pendente"
    POTENCIAL = "potencial"
    FORA_POR_ORA = "fora_por_ora"
    INDEFINIDO = "indefinido"
    ERRO = "erro"


class LabelStatus:
    """Estado da rotulagem de uma descricao de item (fase 4). Ver item_rules."""

    PENDENTE = "pendente"
    OK = "ok"
    ERRO = "erro"


class ResultsStatus:
    """Estado da busca de resultados de uma compra (N chamadas; pode parar no meio)."""

    PENDENTE = "pendente"
    OK = "ok"
    PARCIAL = "parcial"
    ERRO = "erro"


class DetailMixin:
    """Estado da fase 2 por documento. Persistido para retomar de onde parou."""

    detail_status: Mapped[str] = mapped_column(
        String(30),
        default=DetailStatus.PENDENTE,
        server_default=DetailStatus.PENDENTE,
        index=True,
    )
    detail_error: Mapped[str | None] = mapped_column(Text)
    detailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # FK logica para compras.compra_key; preenchida na resolucao (passo A).
    compra_key: Mapped[str | None] = mapped_column(String(80), index=True)
    # Coleta incremental (plano, fase 2): quando a capa entrou ou chegou diferente do que
    # estava gravado. Nulo = igual desde a ultima varredura completa. E o que faz a etapa
    # `casar` rever a compra. O indice (parcial) e criado pela migracao 015.
    capa_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Ata(Base, ControlMixin, DetailMixin):
    """Ata de registro de precos. GET /api/consulta/v1/atas."""

    __tablename__ = "atas"

    numero_controle_pncp_ata: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_controle_pncp_compra: Mapped[str | None] = mapped_column(
        String(80), index=True
    )
    # Texto livre do orgao: nao tem tamanho confiavel.
    numero_ata_registro_preco: Mapped[str | None] = mapped_column(Text)
    ano_ata: Mapped[int | None] = mapped_column(Integer)

    data_assinatura: Mapped[date] = mapped_column(Date, index=True)
    vigencia_inicio: Mapped[date | None] = mapped_column(Date)
    vigencia_fim: Mapped[date | None] = mapped_column(Date)
    data_publicacao_pncp: Mapped[date | None] = mapped_column(Date, index=True)
    data_inclusao: Mapped[date | None] = mapped_column(Date)
    data_atualizacao: Mapped[date | None] = mapped_column(Date)
    data_atualizacao_global: Mapped[date | None] = mapped_column(Date)

    cancelado: Mapped[bool] = mapped_column(Boolean, default=False)
    data_cancelamento: Mapped[date | None] = mapped_column(Date)

    objeto_contratacao: Mapped[str | None] = mapped_column(Text)

    cnpj_orgao: Mapped[str | None] = mapped_column(String(20), index=True)
    nome_orgao: Mapped[str | None] = mapped_column(Text)
    cnpj_orgao_subrogado: Mapped[str | None] = mapped_column(String(20))
    nome_orgao_subrogado: Mapped[str | None] = mapped_column(Text)
    codigo_unidade_orgao: Mapped[str | None] = mapped_column(String(40))
    nome_unidade_orgao: Mapped[str | None] = mapped_column(Text)
    codigo_unidade_orgao_subrogado: Mapped[str | None] = mapped_column(String(40))
    nome_unidade_orgao_subrogado: Mapped[str | None] = mapped_column(Text)

    usuario: Mapped[str | None] = mapped_column(Text)
    possibilidade_adesao: Mapped[bool | None] = mapped_column(Boolean)


class Contrato(Base, ControlMixin, DetailMixin):
    """Contrato. GET /api/consulta/v1/contratos.

    A API nao devolve `cancelado`/`dataCancelamento` para contratos, entao essas
    colunas nao existem aqui.
    """

    __tablename__ = "contratos"

    numero_controle_pncp: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_controle_pncp_compra: Mapped[str | None] = mapped_column(
        String(80), index=True
    )
    numero_controle_pncp_ata: Mapped[str | None] = mapped_column(String(80), index=True)
    # Texto livre do orgao (o PNCP nao limita): `processo` chega com a descricao
    # inteira do pregao em alguns orgaos.
    numero_contrato_empenho: Mapped[str | None] = mapped_column(Text)
    ano_contrato: Mapped[int | None] = mapped_column(Integer)
    sequencial_contrato: Mapped[int | None] = mapped_column(Integer)
    processo: Mapped[str | None] = mapped_column(Text)

    data_assinatura: Mapped[date] = mapped_column(Date, index=True)
    data_vigencia_inicio: Mapped[date | None] = mapped_column(Date)
    data_vigencia_fim: Mapped[date | None] = mapped_column(Date)
    data_publicacao_pncp: Mapped[date | None] = mapped_column(Date, index=True)
    data_atualizacao: Mapped[date | None] = mapped_column(Date)
    data_atualizacao_global: Mapped[date | None] = mapped_column(Date)

    objeto_contrato: Mapped[str | None] = mapped_column(Text)
    informacao_complementar: Mapped[str | None] = mapped_column(Text)

    # Fornecedor estrangeiro vem como "ESTRANGEIRO_<NOME>" (texto livre, passa
    # de 30 chars); CNPJ/CPF cabem, mas o campo nao e so documento.
    ni_fornecedor: Mapped[str | None] = mapped_column(Text, index=True)
    tipo_pessoa: Mapped[str | None] = mapped_column(String(2))
    nome_razao_social_fornecedor: Mapped[str | None] = mapped_column(Text)

    valor_inicial: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_parcela: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_global: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_acumulado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    numero_parcelas: Mapped[int | None] = mapped_column(Integer)
    receita: Mapped[bool | None] = mapped_column(Boolean)

    orgao_entidade_cnpj: Mapped[str | None] = mapped_column(String(20), index=True)
    orgao_entidade_razao_social: Mapped[str | None] = mapped_column(Text)
    orgao_entidade_poder_id: Mapped[str | None] = mapped_column(String(2))
    orgao_entidade_esfera_id: Mapped[str | None] = mapped_column(String(2))

    unidade_orgao_codigo_unidade: Mapped[str | None] = mapped_column(String(40))
    unidade_orgao_nome_unidade: Mapped[str | None] = mapped_column(Text)
    unidade_orgao_uf_sigla: Mapped[str | None] = mapped_column(String(2))
    unidade_orgao_municipio_nome: Mapped[str | None] = mapped_column(Text)
    unidade_orgao_codigo_ibge: Mapped[str | None] = mapped_column(String(10))

    tipo_contrato_id: Mapped[int | None] = mapped_column(Integer)
    tipo_contrato_nome: Mapped[str | None] = mapped_column(Text)
    categoria_processo_id: Mapped[int | None] = mapped_column(Integer)
    categoria_processo_nome: Mapped[str | None] = mapped_column(Text)

    usuario_nome: Mapped[str | None] = mapped_column(Text)

    # Controle nosso: o contrato deriva de uma ata que tambem esta na base.
    derived_from_ata: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    derivation_match: Mapped[str | None] = mapped_column(String(20))
    # De onde saiu compra_key: "capa" (numero_controle_pncp_compra) ou "fallback"
    # (chamada extra a /orgaos/{cnpj}/contratos/{ano}/{seq}).
    compra_resolved_by: Mapped[str | None] = mapped_column(String(20))


Index("ix_atas_assinatura_orgao", Ata.data_assinatura, Ata.cnpj_orgao)
Index(
    "ix_contratos_assinatura_orgao",
    Contrato.data_assinatura,
    Contrato.orgao_entidade_cnpj,
)


class Compra(Base, StampMixin):
    """Uma compra (pregao/contratacao): a unidade da fase 2.

    Itens e resultados sao consultados uma vez por compra e ligados as N atas e
    contratos que saem dela. Nao tem `raw`: nao existe um payload "da compra"
    nesta etapa, so o dos itens.
    """

    __tablename__ = "compras"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    cnpj: Mapped[str] = mapped_column(String(14), index=True)
    ano: Mapped[int] = mapped_column(Integer)
    sequencial: Mapped[int] = mapped_column(Integer)
    url_pncp: Mapped[str | None] = mapped_column(Text)

    # Preenchimento parcial pela capa (fase 3): so o objeto, copiado da ata ou
    # do contrato que trouxe a compra, e usado na triagem. Os demais campos da
    # capa nao sao copiados: podem divergir entre documentos da mesma compra.
    objeto: Mapped[str | None] = mapped_column(Text)
    objeto_source: Mapped[str | None] = mapped_column(String(10))  # ata | contrato

    # Fase 3 (triagem por objeto). Ver triage_rules.
    triage_status: Mapped[str] = mapped_column(
        String(20),
        default=TriageStatus.PENDENTE,
        server_default=TriageStatus.PENDENTE,
        index=True,
    )
    triage_clarity: Mapped[str | None] = mapped_column(String(20))
    triage_potential: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    # {grupo: probabilidade}; a lista de grupos sugeridos sai daqui por limiar.
    triage_groups: Mapped[dict | None] = mapped_column(JSONB)
    triage_model: Mapped[str | None] = mapped_column(Text)
    triage_error: Mapped[str | None] = mapped_column(Text)
    triage_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    triaged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Resposta crua do modelo (answers + usage): permite reclassificar sem nova chamada.
    triage_raw: Mapped[dict | None] = mapped_column(JSONB)

    items_status: Mapped[str] = mapped_column(
        String(30),
        default=ItemsStatus.PENDENTE,
        server_default=ItemsStatus.PENDENTE,
        index=True,
    )
    items_error: Mapped[str | None] = mapped_column(Text)
    items_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_itens: Mapped[int | None] = mapped_column(Integer)
    total_homologados: Mapped[int | None] = mapped_column(Integer)

    results_status: Mapped[str] = mapped_column(
        String(30),
        default=ResultsStatus.PENDENTE,
        server_default=ResultsStatus.PENDENTE,
        index=True,
    )
    results_error: Mapped[str | None] = mapped_column(Text)
    results_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    results_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Item(Base, StampMixin):
    """Item de uma compra. GET /api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens.

    Todos os itens sao gravados com a situacao que vieram; so `Homologado`
    conta para o status do documento (regra em detail_rules).
    """

    __tablename__ = "itens"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)

    descricao: Mapped[str | None] = mapped_column(Text)
    material_ou_servico: Mapped[str | None] = mapped_column(String(2))
    material_ou_servico_nome: Mapped[str | None] = mapped_column(String(40))
    unidade_medida: Mapped[str | None] = mapped_column(Text)
    quantidade: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_unitario_estimado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_total: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    orcamento_sigiloso: Mapped[bool | None] = mapped_column(Boolean)

    # A API chama de situacaoCompraItem (sem sufixo Id); o nome segue a API.
    situacao_compra_item: Mapped[int | None] = mapped_column(Integer)
    situacao_compra_item_nome: Mapped[str | None] = mapped_column(String(60), index=True)
    tem_resultado: Mapped[bool | None] = mapped_column(Boolean)

    criterio_julgamento_id: Mapped[int | None] = mapped_column(Integer)
    criterio_julgamento_nome: Mapped[str | None] = mapped_column(Text)
    item_categoria_id: Mapped[int | None] = mapped_column(Integer)
    item_categoria_nome: Mapped[str | None] = mapped_column(Text)
    tipo_beneficio: Mapped[int | None] = mapped_column(Integer)
    tipo_beneficio_nome: Mapped[str | None] = mapped_column(Text)
    ncm_nbs_codigo: Mapped[str | None] = mapped_column(String(40))
    ncm_nbs_descricao: Mapped[str | None] = mapped_column(Text)
    catalogo_codigo_item: Mapped[str | None] = mapped_column(String(80))
    informacao_complementar: Mapped[str | None] = mapped_column(Text)

    data_inclusao: Mapped[date | None] = mapped_column(Date)
    data_atualizacao: Mapped[date | None] = mapped_column(Date)

    # Fase 5: previsao do classificador local (item_classifier). Controle nosso.
    predicted_category: Mapped[str | None] = mapped_column(String(40), index=True)
    predicted_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    predicted_interest: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), index=True)
    predicted_model: Mapped[str | None] = mapped_column(String(80))
    predicted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Plano do pipeline, fase 3: a natureza do item (`scope_rules.SCOPES`) e quem decidiu
    # (`regra:<nome>`, `modelo:<id>`, `sem_sinal`). Nulo = previsao anterior a fase 3.
    predicted_scope: Mapped[str | None] = mapped_column(String(20))
    scope_source: Mapped[str | None] = mapped_column(String(60))

    # Passo C: quando o resultado deste item foi buscado (None = ainda nao). Por item,
    # e nao so por compra, porque com o filtro do classificador so parte dos itens da
    # compra e consultada, e item consultado pode voltar sem nenhum resultado.
    results_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    raw: Mapped[dict] = mapped_column(JSONB)


class ItemLabel(Base, StampMixin):
    """Rotulo de uma DESCRICAO de item (fase 4), nao de uma linha de `itens`.

    A mesma descricao ("Pneu veiculo automotivo") aparece em centenas de compras;
    o rotulo e pedido ao modelo uma vez e vale para todas. A chave e a descricao
    normalizada (minusculas, espacos colapsados; ver item_rules.normalize_descricao).
    Os demais campos sao de UM item exemplo, so para dar contexto ao modelo.
    Tabela nossa: controle em ingles, valores em portugues.
    """

    __tablename__ = "item_labels"

    descricao_norm: Mapped[str] = mapped_column(Text, primary_key=True)
    descricao: Mapped[str] = mapped_column(Text)
    compra_key: Mapped[str | None] = mapped_column(String(80), index=True)
    objeto: Mapped[str | None] = mapped_column(Text)
    unidade_medida: Mapped[str | None] = mapped_column(Text)
    valor_unitario_estimado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    material_ou_servico_nome: Mapped[str | None] = mapped_column(String(40))
    item_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    # De qual fatia da amostra de treino a descricao veio: peneira (bateu na
    # regex de palavras-chave), reserva (compra potencial, fora da peneira) ou
    # aleatorio (fora da peneira, sorteada).
    sample_slice: Mapped[str] = mapped_column(String(20), index=True)

    label_status: Mapped[str] = mapped_column(
        String(20),
        default=LabelStatus.PENDENTE,
        server_default=LabelStatus.PENDENTE,
        index=True,
    )
    label_category: Mapped[str | None] = mapped_column(String(40), index=True)
    label_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    label_interest: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    label_probabilities: Mapped[dict | None] = mapped_column(JSONB)
    label_model: Mapped[str | None] = mapped_column(Text)
    label_error: Mapped[str | None] = mapped_column(Text)
    label_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    labeled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    label_raw: Mapped[dict | None] = mapped_column(JSONB)


class ItemResultado(Base, StampMixin):
    """Resultado (proposta homologada) de um item.

    GET .../itens/{numeroItem}/resultados. Todos os resultados sao gravados, com
    o payload inteiro em `raw` (reprocessar a regra nao exige recoletar).
    `is_valid` marca os que valem como preco (detail_rules.is_valid_result), 1:n
    por item; `is_winner` marca o primeiro deles (detail_rules.pick_winner).
    """

    __tablename__ = "itens_resultados"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequencial_resultado: Mapped[int] = mapped_column(Integer, primary_key=True)

    ordem_classificacao_srp: Mapped[int | None] = mapped_column(Integer)
    # Fornecedor estrangeiro vem como "ESTRANGEIRO_<NOME>" (texto livre, passa
    # de 30 chars); CNPJ/CPF cabem, mas o campo nao e so documento.
    ni_fornecedor: Mapped[str | None] = mapped_column(Text, index=True)
    nome_razao_social_fornecedor: Mapped[str | None] = mapped_column(Text)
    tipo_pessoa: Mapped[str | None] = mapped_column(String(2))
    codigo_pais: Mapped[str | None] = mapped_column(String(3))
    porte_fornecedor_id: Mapped[int | None] = mapped_column(Integer)
    porte_fornecedor_nome: Mapped[str | None] = mapped_column(Text)

    quantidade_homologada: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_unitario_homologado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_total_homologado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    percentual_desconto: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))

    situacao_compra_item_resultado_id: Mapped[int | None] = mapped_column(Integer)
    situacao_compra_item_resultado_nome: Mapped[str | None] = mapped_column(String(60))
    data_resultado: Mapped[date | None] = mapped_column(Date)
    data_cancelamento: Mapped[date | None] = mapped_column(Date)
    motivo_cancelamento: Mapped[str | None] = mapped_column(Text)

    indicador_subcontratacao: Mapped[bool | None] = mapped_column(Boolean)
    aplicacao_margem_preferencia: Mapped[bool | None] = mapped_column(Boolean)
    aplicacao_beneficio_me_epp: Mapped[bool | None] = mapped_column(Boolean)
    aplicacao_criterio_desempate: Mapped[bool | None] = mapped_column(Boolean)

    # Controle nosso: os que valem como preco e, entre eles, o vencedor.
    is_valid: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", index=True
    )
    is_winner: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    raw: Mapped[dict] = mapped_column(JSONB)


class DownloadStatus:
    """Estado do download (fase 6) de um arquivo. NULL = ainda nao tentado."""

    OK = "ok"
    ERRO = "erro"


class ExtractionStatus:
    """Estado da extracao de itens (fase 6) de um arquivo baixado."""

    OK = "ok"
    ERRO = "erro"
    #: enviado num lote do Gemini (`batch_name`), resposta ainda nao coletada
    ENVIADO = "enviado"


class Arquivo(Base, StampMixin):
    """Arquivo listado de uma ata ou de um contrato.

    Pertence ao documento, nao a compra: `documento_id` e
    `numero_controle_pncp_ata` ou `numero_controle_pncp`. O passo A so lista; a
    fase 6 baixa os que `file_rules.select_files_to_read` escolhe.
    """

    __tablename__ = "arquivos"

    documento_tipo: Mapped[str] = mapped_column(String(10), primary_key=True)
    documento_id: Mapped[str] = mapped_column(String(80), primary_key=True, index=True)
    sequencial_documento: Mapped[int] = mapped_column(Integer, primary_key=True)

    # tipoDocumentoId so vem para ata; contrato nao traz.
    tipo_documento_id: Mapped[int | None] = mapped_column(Integer)
    tipo_documento_nome: Mapped[str | None] = mapped_column(String(120), index=True)
    titulo: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    data_publicacao_pncp: Mapped[date | None] = mapped_column(Date)

    # Controle nosso: e do tipo principal do documento (PNCP_TARGET_FILE_TYPES_*)?
    # O status sem_arquivo nao usa esta coluna: segue a cascata de file_rules.
    is_target_type: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    raw: Mapped[dict] = mapped_column(JSONB)

    # Fase 6 (download). `storage_key` e relativa: no disco fica em
    # PNCP_FILES_DIR/<storage_key>; num bucket, e o nome do objeto.
    download_status: Mapped[str | None] = mapped_column(String(12), index=True)
    download_error: Mapped[str | None] = mapped_column(Text)
    download_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    storage_key: Mapped[str | None] = mapped_column(Text)
    file_ext: Mapped[str | None] = mapped_column(String(10))
    content_type: Mapped[str | None] = mapped_column(String(160))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))


class FileExtraction(Base, StampMixin):
    """Itens que o LLM listou a partir de um arquivo baixado (fase 6), 1:1 com
    `arquivos`. Tabela nossa: nomes em ingles. `items` e a lista normalizada por
    `file_rules.parse_extraction` (chaves curtas: n, lote, desc, marca, un, qtd, vu,
    vt, forn); `raw` e a resposta inteira do modelo, para reprocessar sem pagar de novo.
    """

    __tablename__ = "file_extractions"

    documento_tipo: Mapped[str] = mapped_column(String(10), primary_key=True)
    documento_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    sequencial_documento: Mapped[int] = mapped_column(Integer, primary_key=True)

    status: Mapped[str] = mapped_column(String(12), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    model: Mapped[str | None] = mapped_column(String(60))
    supplier_ni: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list | None] = mapped_column(JSONB)
    item_count: Mapped[int | None] = mapped_column(Integer)
    #: so com item_count = 0: por que nao ha itens (file_rules.EMPTY_REASONS:
    #: so_valor_global, outro_documento, ilegivel) e o valor total que o documento cita
    empty_reason: Mapped[str | None] = mapped_column(String(20), index=True)
    global_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    thought_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw: Mapped[dict | None] = mapped_column(JSONB)
    #: lote do Gemini em que o arquivo foi enviado pela ultima vez (modo de lote)
    batch_name: Mapped[str | None] = mapped_column(String(120), index=True)
    #: fase 4 do plano. Como o arquivo foi enviado (`prompt`, `route`, `route_tries`,
    #: `chunks`, `real_type`, `unreadable`) e o que o conferidor achou
    #: (`extraction_rules.document_checks`: `version`, `lines`, `flags`, `sum_vs_cover`,
    #: `supplier`, `supplier_vs_cover`, `warnings`, `reread`). CONTRATOS.md, secao 4.
    checks: Mapped[dict | None] = mapped_column(JSONB)
    #: quando mudou o conjunto de linhas que o casamento pula (`checks.lines`): a etapa
    #: `casar` reve a compra, como faz com extracao nova
    lines_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ItemMatch(Base, StampMixin):
    """Fase 7: ligacao de um preco homologado (item de interesse + fornecedor) com o
    documento em que ele esta. Regras em `match_rules`. Tabela nossa: tudo em ingles,
    valores em portugues. Uma oferta pode ter varias ligacoes (ata e contratos)."""

    __tablename__ = "item_matches"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    compra_key: Mapped[str] = mapped_column(String(80))
    numero_item: Mapped[int] = mapped_column(Integer)
    sequencial_resultado: Mapped[int] = mapped_column(Integer)
    documento_tipo: Mapped[str] = mapped_column(String(10))
    documento_id: Mapped[str] = mapped_column(String(80))
    #: 0 = contrato ligado so pela capa do PNCP, sem arquivo lido
    sequencial_documento: Mapped[int] = mapped_column(Integer)
    #: posicao do item em `file_extractions.items`; None = o documento inteiro
    extracted_index: Mapped[int | None] = mapped_column(Integer)
    #: regra que decidiu (ver match_rules), p.ex. "fornecedor+preco+numero"
    method: Mapped[str] = mapped_column(String(40), index=True)
    #: unico | grupo (empate entre itens de mesmo preco) | fraco (so a capa do contrato)
    kind: Mapped[str] = mapped_column(String(10), index=True)
    #: etapa que criou a ligacao: regra | llm_texto | llm_pdf
    stage: Mapped[str] = mapped_column(String(12), index=True)
    # Plano do pipeline, fase 5 (migracao 018; `match_rules.grade`). Nulo = ligacao gravada
    # antes da fase 5 e ainda nao refeita.
    #: forte | media | fraca. So forte e media publicam
    confidence: Mapped[str | None] = mapped_column(String(8))
    #: igual | total_como_unitario | mensal_x_n | virgula_deslocada | diverge | sem_preco_no_pdf
    price_check: Mapped[str | None] = mapped_column(String(24))
    #: igual | diferente | sem_quantidade
    quantity_check: Mapped[str | None] = mapped_column(String(16))
    #: so na ligacao fraca que seria unica: preco_diverge | atributo_diferente |
    #: sem_fornecedor_nem_descricao | objeto_generico | linha_de_outro_item
    weak_reason: Mapped[str | None] = mapped_column(String(32))
    #: o unitario que a linha do PDF da
    pdf_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))


class ItemMatchStatus(Base, StampMixin):
    """Fase 7: situacao do casamento de cada preco homologado de interesse."""

    __tablename__ = "item_match_status"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequencial_resultado: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: casado | grupo | fraco | pendente (match_rules)
    status: Mapped[str] = mapped_column(String(12), index=True)
    #: so com `pendente`: por que nada casou
    reason: Mapped[str | None] = mapped_column(String(40), index=True)
    stage: Mapped[str] = mapped_column(String(12), index=True)
    match_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


#: `item_match_requests.status` do registro sem pedido: precos em aberto que a etapa com
#: modelo viu e NAO enviou, porque nenhum documento da compra pode confirma-los (fase 5 do
#: plano). Sem ele o preco ficaria "andando" para sempre.
MATCH_REQUEST_SKIPPED = "pulado"


class ItemMatchRequest(Base, StampMixin):
    """Fase 7: pedido ao modelo para os precos em aberto de uma compra (`match_prompt`).
    Guarda o lote em que foi enviado, o que os apelidos do pedido querem dizer e a
    resposta bruta, para reprocessar sem pagar de novo."""

    __tablename__ = "item_match_requests"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    #: compra com precos demais vai em mais de um pedido
    part: Mapped[int] = mapped_column(Integer, primary_key=True)
    stage: Mapped[str] = mapped_column(String(12), index=True)
    #: enviado | ok | erro (os mesmos de ExtractionStatus) | pulado (MATCH_REQUEST_SKIPPED)
    status: Mapped[str] = mapped_column(String(12), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    batch_name: Mapped[str | None] = mapped_column(String(120), index=True)
    request_map: Mapped[dict] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(60))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    thought_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    raw: Mapped[dict | None] = mapped_column(JSONB)


class CatalogItem(Base, StampMixin):
    """Fase 8: item ativo do catalogo federal (CATMAT material, CATSER servico)."""

    __tablename__ = "catalog_items"

    tipo: Mapped[str] = mapped_column(String(10), primary_key=True)  # material | servico
    codigo: Mapped[int] = mapped_column(Integer, primary_key=True)
    descricao: Mapped[str] = mapped_column(Text)
    #: classe: PDM no CATMAT, classe (ou grupo, se nao houver) no CATSER
    class_code: Mapped[int] = mapped_column(Integer, index=True)


class CatalogClass(Base, StampMixin):
    """Fase 8: classe do catalogo (PDM do CATMAT, classe do CATSER) e o vetor do nome."""

    __tablename__ = "catalog_classes"

    tipo: Mapped[str] = mapped_column(String(10), primary_key=True)
    class_code: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    #: de onde a classe pende no catalogo (classe e grupo do CATMAT; grupo e divisao do CATSER)
    context: Mapped[str | None] = mapped_column(Text)
    item_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)  # float32, little-endian
    embedding_model: Mapped[str | None] = mapped_column(String(60))
    #: categoria do projeto (item_rules) da classe, ou "outros"; nulo = classe nao avaliada
    category: Mapped[str | None] = mapped_column(String(40))
    #: alta | media (nulo quando a categoria e "outros")
    category_confidence: Mapped[str | None] = mapped_column(String(10))
    #: quem decidiu a categoria (p.ex. claude-sonnet-subagente)
    category_source: Mapped[str | None] = mapped_column(String(40))


class ItemCatalogMatch(Base, StampMixin):
    """Fase 8: classificacao de uma DESCRICAO de item no catalogo (regras em
    `catalog_rules`). Como em `item_labels`, a chave e a descricao normalizada: a mesma
    descricao em centenas de compras e classificada uma vez."""

    __tablename__ = "item_catalog_matches"

    descricao_norm: Mapped[str] = mapped_column(Text, primary_key=True)
    descricao: Mapped[str] = mapped_column(Text)
    material_ou_servico: Mapped[str | None] = mapped_column(String(2))
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_model: Mapped[str | None] = mapped_column(String(60))
    #: {"classes": [[tipo, codigo]], "items": [[tipo, codigo, classe]]} enviados ao modelo
    candidates: Mapped[dict | None] = mapped_column(JSONB)
    #: pendente | enviado (num lote do Gemini) | ok | erro
    status: Mapped[str] = mapped_column(String(12), default="pendente", server_default="pendente", index=True)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    batch_name: Mapped[str | None] = mapped_column(String(120), index=True)
    #: resultado: catalogo, classe (com o nome, para consulta direta) e item; None = nenhum serve
    catalog_tipo: Mapped[str | None] = mapped_column(String(10))
    class_code: Mapped[int | None] = mapped_column(Integer, index=True)
    class_name: Mapped[str | None] = mapped_column(Text)
    item_code: Mapped[int | None] = mapped_column(Integer, index=True)
    confidence: Mapped[str | None] = mapped_column(String(10), index=True)
    model: Mapped[str | None] = mapped_column(String(60))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    raw: Mapped[dict | None] = mapped_column(JSONB)


Index("ix_item_matches_item", ItemMatch.compra_key, ItemMatch.numero_item)
Index("ix_item_matches_documento", ItemMatch.documento_tipo, ItemMatch.documento_id)
Index("ix_itens_situacao_compra", Item.situacao_compra_item_nome, Item.compra_key)


#: Chave, em `settings`, do limiar de interesse do passo C.
ITEM_INTEREST_THRESHOLD_KEY = "item_interest_threshold"


class Setting(Base):
    """Parametro de operacao guardado no banco: muda sem mexer em codigo nem em
    `.env`, vale para toda maquina que usa o mesmo banco e pode ser editado por um
    painel. Tabela nossa: tudo em ingles. `value` e texto; quem le converte."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CollectionRun(Base):
    """Registro de cada execucao. Tabela nossa: tudo em ingles."""

    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_start: Mapped[date | None] = mapped_column(Date)
    window_end: Mapped[date | None] = mapped_column(Date)
    stats: Mapped[dict | None] = mapped_column(JSONB)


class CollectionDay(Base):
    """Dia da fase 1 ja gravado por inteiro: a proxima execucao com a mesma
    referencia pula esse dia. Dia com falha nao entra, e fica para a retomada."""

    __tablename__ = "collection_days"

    dataset: Mapped[str] = mapped_column(String(20), primary_key=True)
    # Data de referencia da varredura (o "hoje" que define a janela).
    reference: Mapped[date] = mapped_column(Date, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    records: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CollectionDayProgress(Base):
    """Dia da fase 1 em andamento: quantas paginas ja foram gravadas. Some quando
    o dia vai para collection_days. Uma retomada continua da pagina seguinte."""

    __tablename__ = "collection_day_progress"

    dataset: Mapped[str] = mapped_column(String(20), primary_key=True)
    reference: Mapped[date] = mapped_column(Date, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    pages_done: Mapped[int] = mapped_column(Integer)
    total_pages: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# --- plano do pipeline, fase 0 (docs/plano_pipeline/CONTRATOS.md, secao 3) -----------


class CategoryStatus:
    """Estado de uma categoria. As etapas pagas so rodam para as `ativa`."""

    RASCUNHO = "rascunho"
    ROTULADA = "rotulada"
    TREINADA = "treinada"
    PILOTO = "piloto"
    ATIVA = "ativa"
    PAUSADA = "pausada"
    ALL = (RASCUNHO, ROTULADA, TREINADA, PILOTO, ATIVA, PAUSADA)


class CategoryRow(Base, StampMixin):
    """Estado de cada categoria. A DEFINICAO mora em `categories/<nome>.toml`
    (modulo `categories`); aqui fica so em que ponto ela esta."""

    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    status: Mapped[str] = mapped_column(
        String(12), default=CategoryStatus.RASCUNHO, server_default=CategoryStatus.RASCUNHO, index=True
    )
    #: md5 do TOML carregado por ultimo (`init-db`); mostra que a definicao mudou
    config_hash: Mapped[str | None] = mapped_column(String(32))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: fase 7 do plano: o que cada passo do comando `categoria` fechou (passo -> dados)
    progress: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")


class PackageReview(Base):
    """Decisoes do pacote de 2026-11-29 (regra e subagentes Sonnet), uma por descricao.
    A tabela ja existia no banco, criada por script do pacote; aqui so o registro, com as
    mesmas colunas. Lista de conferencia de escopo (GABARITO.md); nenhuma etapa grava nela."""

    __tablename__ = "package_reviews"

    review_key: Mapped[str] = mapped_column(String(12), primary_key=True)
    package: Mapped[str] = mapped_column(String(40))
    item_group: Mapped[str] = mapped_column(String(20))
    descricao: Mapped[str | None] = mapped_column(Text)
    descricao_pdf: Mapped[str | None] = mapped_column(Text)
    #: viatura | arma_nao_letal | municao_nao_letal | fora
    decision: Mapped[str] = mapped_column(String(20))
    item_code: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[str | None] = mapped_column(String(10))
    item_kind: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    enriched_description: Mapped[str | None] = mapped_column(Text)
    #: regra | claude-sonnet-subagente | claude-sonnet-subagente-retrabalho
    source: Mapped[str] = mapped_column(String(40))
    #: quantos precos a descricao cobre
    offers: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScopeLabel(Base):
    """Rotulo de escopo de um item (plano do pipeline, fase 3): o que o item e, segundo
    quem decidiu com o documento na frente. Treino e medida do escopo saem daqui.

    `label`: `aquisicao` (compra do bem da categoria), `locacao`, `servico`, `seguro`,
    `peca`, `usado`, `outro_bem` (compra de um bem que nao e da categoria: trator,
    reboque, airsoft), `preco_baixo` (fora pelo piso de preco, tipo nao identificado) e
    `vago` (compra do bem, mas a descricao nao diz qual). `split`: `treino` ou `teste`,
    pela regra fixa de GABARITO.md, secao 3; o `teste` nunca treina."""

    __tablename__ = "scope_labels"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(20))
    split: Mapped[str] = mapped_column(String(10))
    #: package_reviews | catalogo_automatico; categoria nova acrescenta a origem dela
    source: Mapped[str] = mapped_column(String(40))
    description_key: Mapped[str | None] = mapped_column(String(12))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


Index("ix_scope_labels_category", ScopeLabel.category, ScopeLabel.split)


class AuditVerdict(Base, StampMixin):
    """Lista de conferencia: um veredito por linha julgada numa auditoria (GABARITO.md).

    `audit` diz qual: `B` (linhas entregues), `A` (PDF x extracao), `C` (casamento pela
    capa), depois `B2`, `B3`... e `piloto:<categoria>`. A chave do preco vem preenchida em
    B e C; a do arquivo, em A, B e C (em C, `sequencial_documento` = 0: ligado pela capa).
    Os seis quesitos so existem em B; as colunas proprias de A e de C vao em `details`."""

    __tablename__ = "audit_verdicts"

    audit: Mapped[str] = mapped_column(String(40), primary_key=True)
    row_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    compra_key: Mapped[str | None] = mapped_column(String(80))
    numero_item: Mapped[int | None] = mapped_column(Integer)
    sequencial_resultado: Mapped[int | None] = mapped_column(Integer)
    documento_tipo: Mapped[str | None] = mapped_column(String(10))
    documento_id: Mapped[str | None] = mapped_column(String(80))
    sequencial_documento: Mapped[int | None] = mapped_column(Integer)
    extracted_index: Mapped[int | None] = mapped_column(Integer)
    #: estrato da amostra e peso = populacao / amostra do estrato (conta ponderada)
    stratum: Mapped[str | None] = mapped_column(String(40))
    weight: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    escopo: Mapped[str | None] = mapped_column(String(30))
    casamento: Mapped[str | None] = mapped_column(String(30))
    preco: Mapped[str | None] = mapped_column(String(30))
    codigo: Mapped[str | None] = mapped_column(String(30))
    enriquecida: Mapped[str | None] = mapped_column(String(30))
    linha: Mapped[str | None] = mapped_column(String(30))
    obs: Mapped[str | None] = mapped_column(Text)
    #: colunas do CSV que nao sao quesito (A: contagens e erros por item; C: veredito)
    details: Mapped[dict | None] = mapped_column(JSONB)
    judged_by: Mapped[str | None] = mapped_column(String(60))
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index("ix_audit_verdicts_preco", AuditVerdict.compra_key, AuditVerdict.numero_item)


class SchemaMigration(Base):
    """Migracoes de `migrations/` ja aplicadas neste banco (modulo `migrations`)."""

    __tablename__ = "schema_migrations"

    version: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(120))
    #: aplicada | base (ja estava no banco quando o controle comecou)
    how: Mapped[str] = mapped_column(String(10))
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- plano do pipeline, fase 1 (docs/plano_pipeline/CONTRATOS.md, secoes 3, 5 e 8) ----

#: Chaves, em `settings`, do teto de gasto das etapas pagas (dolares por dia e por mes).
BUDGET_USD_DAY_KEY = "budget_usd_day"
BUDGET_USD_MONTH_KEY = "budget_usd_month"
#: coleta incremental (fase 2): quantos dias, depois de fechado, um dia de atualizacao
#: ainda e buscado de novo (`collect_rules.delta_days`)
CAPAS_RESCAN_DAYS_KEY = "capas_rescan_days"


class PriceState:
    """Situacao de um preco-alvo em `price_status`."""

    ANDANDO = "andando"
    ESPERANDO = "esperando"
    PUBLICADO = "publicado"
    RETIDO = "retido"
    ALL = (ANDANDO, ESPERANDO, PUBLICADO, RETIDO)


class PriceStatus(Base, StampMixin):
    """Onde esta cada preco-alvo de categoria ativa: a etapa, a situacao e, quando
    `retido`, o motivo (lista fechada em CONTRATOS.md, secao 5). Uma linha por preco; so a
    etapa `publicar` grava, e so regrava a linha que mudou."""

    __tablename__ = "price_status"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequencial_resultado: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    #: nome da etapa em que o preco esta ou parou (`stages.STAGE_NAMES`)
    stage: Mapped[str] = mapped_column(String(12), index=True)
    status: Mapped[str] = mapped_column(String(12), index=True)
    reason: Mapped[str | None] = mapped_column(String(60), index=True)
    detail: Mapped[str | None] = mapped_column(Text)
    #: decisao de codigo e escopo que valeu para o preco (`description_decisions`)
    description_key: Mapped[str | None] = mapped_column(String(12), index=True)
    run_id: Mapped[int | None] = mapped_column(Integer)


class ExportRow(Base, StampMixin):
    """A tabela de exportacao: uma linha por preco publicado, com as colunas do formato
    PLASEG, as do pacote de 2026-11-29 e as de controle. `exportar` so despeja esta tabela.
    Linha que deixa de valer e apagada, e o motivo fica em `price_status`."""

    __tablename__ = "export_rows"

    compra_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    numero_item: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequencial_resultado: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(40), index=True)

    # formato PLASEG (plaseg_export.COLUMNS, em snake_case)
    codigo_catalogo: Mapped[int | None] = mapped_column(Integer)
    material_ou_servico: Mapped[str | None] = mapped_column(String(10))
    tipo: Mapped[str | None] = mapped_column(Text)
    nome: Mapped[str | None] = mapped_column(Text)
    descricao_base: Mapped[str | None] = mapped_column(Text)
    descricao_especifica: Mapped[str | None] = mapped_column(Text)
    orgao: Mapped[str | None] = mapped_column(Text)
    cnpj_orgao: Mapped[str | None] = mapped_column(String(20))
    uf: Mapped[str | None] = mapped_column(String(2))
    numero_controle_pncp: Mapped[str | None] = mapped_column(String(80))
    sequencial_compra: Mapped[int | None] = mapped_column(Integer)
    sequencial_ata: Mapped[int | None] = mapped_column(Integer)
    ano: Mapped[int | None] = mapped_column(Integer)
    item: Mapped[int | None] = mapped_column(Integer)
    unidade: Mapped[str | None] = mapped_column(Text)
    quantidade: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_homologado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    valor_estimado: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    fornecedor: Mapped[str | None] = mapped_column(Text)
    data_resultado: Mapped[date | None] = mapped_column(Date)
    origem: Mapped[str | None] = mapped_column(String(10))
    fim_vigencia: Mapped[date | None] = mapped_column(Date)
    link_pdf: Mapped[str | None] = mapped_column(Text)
    outros_pdfs: Mapped[str | None] = mapped_column(Text)
    codigo_atribuido_por: Mapped[str | None] = mapped_column(String(40))

    # do pacote de 2026-11-29
    grupo_plaseg: Mapped[str | None] = mapped_column(String(40), index=True)
    tipo_item: Mapped[str | None] = mapped_column(Text)
    confianca_codigo: Mapped[str | None] = mapped_column(String(12))
    descricao_enriquecida: Mapped[str | None] = mapped_column(Text)

    # novas (as fases 5 e 6 preenchem tipo_comparacao, marca, match_confidence e price_check)
    tipo_comparacao: Mapped[str | None] = mapped_column(String(40))
    marca: Mapped[str | None] = mapped_column(Text)
    match_method: Mapped[str | None] = mapped_column(String(40))
    match_confidence: Mapped[str | None] = mapped_column(String(10))
    price_check: Mapped[str | None] = mapped_column(String(24))
    valor_unitario_pdf: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    quantidade_pdf: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    warnings: Mapped[list | None] = mapped_column(JSONB)
    documento_tipo: Mapped[str | None] = mapped_column(String(10))
    documento_id: Mapped[str | None] = mapped_column(String(80))
    sequencial_documento: Mapped[int | None] = mapped_column(Integer)
    extracted_index: Mapped[int | None] = mapped_column(Integer)
    description_key: Mapped[str | None] = mapped_column(String(12), index=True)
    run_id: Mapped[int | None] = mapped_column(Integer)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DescriptionDecision(Base, StampMixin):
    """Decisao de escopo e de codigo para uma descricao (etapa `codificar`), uma por
    `description_key`. Na fase 1 a chave e a do pacote de 2026-11-29 (`publish_rules.
    package_keys`): as decisoes de `package_reviews` entram com a propria `review_key`, e
    a descricao que o pacote nao cobre entra com o codigo da etapa automatica
    (`decided_by = catalogo_automatico`) e confianca `baixa`."""

    __tablename__ = "description_decisions"

    description_key: Mapped[str] = mapped_column(String(12), primary_key=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    #: texto do PNCP e a descricao especifica escolhida (linha do PDF, senao a do PNCP)
    descricao: Mapped[str | None] = mapped_column(Text)
    descricao_especifica: Mapped[str | None] = mapped_column(Text)
    source_text: Mapped[str | None] = mapped_column(String(6))  # pdf | pncp
    scope_final: Mapped[str] = mapped_column(String(10), index=True)  # dentro | fora
    #: o que o revisor ou a regra escreveu: o motivo do `fora`, ou uma observacao
    note: Mapped[str | None] = mapped_column(Text)
    grupo_plaseg: Mapped[str | None] = mapped_column(String(40))
    catalog_tipo: Mapped[str | None] = mapped_column(String(10))  # material | servico
    item_code: Mapped[int | None] = mapped_column(Integer)
    class_code: Mapped[int | None] = mapped_column(Integer)
    code_confidence: Mapped[str | None] = mapped_column(String(10))  # alta | media | baixa | generico
    #: como o codigo foi achado quando a decisao e da etapa automatica (plaseg_export.BY_*)
    code_source: Mapped[str | None] = mapped_column(String(40))
    item_kind: Mapped[str | None] = mapped_column(Text)
    tipo_comparacao: Mapped[str | None] = mapped_column(String(40))
    enriched_description: Mapped[str | None] = mapped_column(Text)
    attribute_check: Mapped[str | None] = mapped_column(String(60))
    #: package_reviews | catalogo_automatico | modelo:<id> | humano
    decided_by: Mapped[str] = mapped_column(String(60), index=True)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
