"""Configuracao da aplicação, carregada de variáveis de ambiente / .env."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="PNCP_", extra="ignore"
    )

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/pncp",
        description="URL SQLAlchemy do Postgres.",
    )

    base_url: str = "https://pncp.gov.br"

    # Janelas de varredura (em dias), conforme a regra de coleta.
    atas_days_back: int = 364
    atas_days_ahead: int = 90
    contratos_days_back: int = 400

    # Coleta incremental (etapa `capas`, plano fase 2): quantos dias, depois de fechado,
    # um dia de atualização ainda é buscado de novo. Só semeia o banco na primeira vez: o
    # valor em vigor fica na tabela `settings` (capas_rescan_days).
    capas_rescan_days: int = Field(default=2, ge=0, le=60)

    # Corte de atualidade do preço: assinatura nos últimos N dias.
    signature_max_age_days: int = 365

    # Contrato derivado de ata ja coletada: por padrao e mantido e apenas
    # marcado (derived_from_ata). Ligue para descarta-lo da amostra.
    discard_derived_contracts: bool = False

    # Vigência acima disso marca o registro como suspeito (não descarta).
    suspicious_validity_days: int = 730

    # A API rejeita tamanhoPagina fora de [10, 500].
    page_size: int = Field(default=100, ge=10, le=500)
    # Intervalo mínimo entre o início de duas requisições de consulta. Com
    # concorrência > 1 ele é o teto global (compartilhado entre as threads),
    # não um delay por thread.
    request_delay: float = 0.5  # segundos entre requisições
    timeout: float = 60.0
    # Tentativas por requisicao em 429/5xx/transporte; None = sem limite.
    max_retries: int | None = Field(default=None, ge=1)
    max_backoff: float = 60.0

    # Dias buscados em paralelo na fase 1. A API de consulta e rapida mas
    # devolve 429 com frequencia (docs/API_DETALHE.md, § 1.6), entao aqui a
    # concorrencia serve para esconder latencia, nao para multiplicar o ritmo:
    # `request_delay` continua limitando a taxa global.
    list_concurrency: int = Field(default=1, ge=1, le=16)

    # Fase 2 (detalhamento). A API de detalhe e lenta (~8 s por chamada) mas
    # nao limita taxa como a de consulta; ver docs/API_DETALHE.md, § 1.6.
    detail_request_delay: float | None = None  # None = request_delay
    detail_page_size: int = Field(default=500, ge=10, le=500)  # /itens

    # Tipos de arquivo (tipoDocumentoNome) marcados como principais em
    # arquivos.is_target_type, separados por virgula; vazio = todo arquivo. O status
    # sem_arquivo nao depende disto (cascata de file_rules). Os defaults vem
    # da medicao em docs/API_DETALHE.md, § 1.2: as atas do orgao amostrado
    # sao 100% "Outros Documentos", e contrato-por-empenho so tem a nota.
    target_file_types_ata: str = ""
    target_file_types_contrato: str = "Contrato,Nota de Empenho"

    # Documento/compra em erro deixa de ser revisitado apos N tentativas;
    # None = revisitado em toda execucao.
    detail_max_attempts: int | None = Field(default=None, ge=1)

    # Threads nas chamadas de detalhe (a latencia e do servidor, nao throttling).
    detail_concurrency: int = Field(default=1, ge=1, le=8)

    @property
    def effective_detail_delay(self) -> float:
        if self.detail_request_delay is None:
            return self.request_delay
        return self.detail_request_delay

    # Fase 3 (triagem por objeto). Endpoint de decisoes do OpenRouter; a chave
    # NUNCA vai no codigo nem no repositorio.
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai"
    triage_model: str = "typesafe/jev-1.14"
    # Chamadas em paralelo. O endpoint e rapido (~0,6 s) e sem throttling
    # observado ate 8.
    triage_concurrency: int = Field(default=8, ge=1, le=32)
    # Probabilidade minima de "potencial" para a compra ir para a fase 2.
    # 0,45 vem da validacao humana de 2026-11-13 (docs/validacao): pega 8 dos 9
    # "sim" contra 6 com 0,5, e so 2% a mais de compras entram.
    triage_potential_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    # Probabilidade minima para um grupo entrar na lista de sugeridos.
    triage_group_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    # Compra em erro deixa de ser revisitada apos N tentativas; None = sempre.
    triage_max_attempts: int | None = Field(default=None, ge=1)
    # Teto de gasto por execucao, em dolares; None = sem teto.
    triage_max_cost_usd: float | None = Field(default=None, ge=0.0)

    # Fase 5 (classificador local de itens). O modelo e derivado de item_labels e do
    # codigo: nao vai no repositorio; qualquer maquina com o banco o refaz em minutos.
    models_dir: str = "models"
    # Gabarito humano: essas descricoes ficam fora do treino e medem o resultado.
    item_validation_csv: str = "docs/validacao/amostra_itens_2026-11-14_claude.csv"
    # "balanced" favorece recall nas classes raras (filtro do passo C); "none" favorece
    # precisao. Medido em 2026-11-14: balanced P=0,83 R=0,98; none P=0,91 R=0,96.
    item_class_weight: str = "balanced"
    # Probabilidade minima de "e de interesse" (1 - P(outros)) para o item contar.
    # So semeia o banco na primeira vez: o valor em vigor fica na tabela `settings`
    # (comando `limiar`), para valer em toda maquina e poder mudar por painel.
    item_interest_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    # Fase 3 do plano: quanto das compras de verdade o escopo (regras + modelo) pode
    # derrubar na validacao do treino. A meta da fase e 2% no teste; o treino mira menos
    # para sobrar folga. So vale no `treinar-escopo`.
    scope_max_false_drop: float = Field(default=0.015, ge=0.0, le=0.2)

    # Fase 6 (arquivos). Raiz local dos arquivos baixados; o banco guarda so a
    # chave relativa (`arquivos.storage_key`), a mesma que nomeia o objeto num bucket.
    files_dir: str = "data/arquivos"
    # Onde o export no formato PLASEG grava os arquivos (`plaseg_export`).
    export_dir: str = "data/export"
    # Arquivo em erro deixa de ser tentado apos N vezes; None = sempre.
    download_max_attempts: int | None = Field(default=3, ge=1)
    # Pasta dos executaveis do poppler (pdfseparate, pdftotext...), para dividir o PDF
    # longo e tirar o texto do bloqueado (fase 4 do plano). Vazio = procura no PATH.
    poppler_dir: str | None = None
    # Extracao de itens pelo Gemini. A chave NUNCA vai no codigo nem no repositorio.
    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    gemini_model: str = "gemini-3.5-flash-lite"
    # Tokens por pagina (Gemini 3 e 4): low ~280, medium ~560 (padrao da API), high ~1120.
    gemini_resolution: str | None = None
    # "Pensamento" e cobrado como saida. `minimal` vale nos flash-lite 3.x; o
    # 2.5-flash-lite ja vem desligado e nao aceita o campo (deixe vazio).
    gemini_thinking_level: str | None = "minimal"
    gemini_max_output_tokens: int | None = Field(default=16000, ge=256)
    extraction_concurrency: int = Field(default=4, ge=1, le=32)
    extraction_max_attempts: int | None = Field(default=3, ge=1)
    # Teto de gasto por execucao, em dolares; None = sem teto.
    extraction_max_cost_usd: float | None = Field(default=None, ge=0.0)
    # Modo de lote: cada lote e um arquivo JSONL com os PDFs dentro (limite do Gemini:
    # 2 GB por arquivo; o base64 aumenta o PDF em 1/3). O JSONL sobe de uma vez, da memoria.
    extraction_batch_max_files: int = Field(default=500, ge=1)
    # --coletar pergunta pelos lotes de tempos em tempos ate todos voltarem
    extraction_batch_poll_seconds: float = Field(default=120.0, ge=1.0)
    #: fase 8 (catalogo): modelo e tamanho dos vetores. Os do catalogo e os das descricoes
    #: tem de vir do mesmo modelo; trocar aqui recalcula os dois. A escolha usa gemini_model.
    catalog_embedding_model: str = "gemini-embedding-2"
    catalog_embedding_dims: int = Field(default=768, ge=128, le=3072)
    extraction_batch_max_bytes: int = Field(default=300_000_000, ge=1_000_000)

    # Teto de gasto das etapas pagas do `atualizar` (leitura de PDF, casamento com modelo,
    # catalogo), em dolares por dia e por mes. So semeia o banco na primeira vez: o valor
    # em vigor fica na tabela `settings` (budget_usd_day, budget_usd_month). 0 = nao gasta.
    budget_usd_day: float = Field(default=0.0, ge=0.0)
    budget_usd_month: float = Field(default=0.0, ge=0.0)

    # Pasta dos arquivos de categoria (`categories/<nome>.toml`). Vazio = a pasta
    # `categories/` na raiz do repositorio.
    categories_dir: str = ""

    # Recortes opcionais da consulta.
    cnpj: str | None = None
    codigo_unidade_administrativa: str | None = None


settings = Settings()
