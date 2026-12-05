-- Fase 7 (2026-11-28): casamento item da compra x documento.
-- Tabelas novas; `create_schema` (qualquer comando do CLI) tambem as cria.

CREATE TABLE IF NOT EXISTS item_matches (
    id                    BIGSERIAL PRIMARY KEY,
    compra_key            VARCHAR(80) NOT NULL,
    numero_item           INTEGER NOT NULL,
    sequencial_resultado  INTEGER NOT NULL,
    documento_tipo        VARCHAR(10) NOT NULL,
    documento_id          VARCHAR(80) NOT NULL,
    sequencial_documento  INTEGER NOT NULL,      -- 0 = contrato ligado so pela capa
    extracted_index       INTEGER,               -- posicao em file_extractions.items
    method                VARCHAR(40) NOT NULL,  -- regra que decidiu
    kind                  VARCHAR(10) NOT NULL,  -- unico | grupo | fraco
    stage                 VARCHAR(12) NOT NULL,  -- regra | llm_texto | llm_pdf
    collected_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_item_matches_item ON item_matches (compra_key, numero_item);
CREATE INDEX IF NOT EXISTS ix_item_matches_documento ON item_matches (documento_tipo, documento_id);
CREATE INDEX IF NOT EXISTS ix_item_matches_method ON item_matches (method);
CREATE INDEX IF NOT EXISTS ix_item_matches_kind ON item_matches (kind);
CREATE INDEX IF NOT EXISTS ix_item_matches_stage ON item_matches (stage);

CREATE TABLE IF NOT EXISTS item_match_status (
    compra_key            VARCHAR(80) NOT NULL,
    numero_item           INTEGER NOT NULL,
    sequencial_resultado  INTEGER NOT NULL,
    status                VARCHAR(12) NOT NULL,  -- casado | grupo | fraco | pendente
    reason                VARCHAR(40),           -- so com pendente
    stage                 VARCHAR(12) NOT NULL,
    match_count           INTEGER NOT NULL DEFAULT 0,
    collected_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (compra_key, numero_item, sequencial_resultado)
);
CREATE INDEX IF NOT EXISTS ix_item_match_status_status ON item_match_status (status);
CREATE INDEX IF NOT EXISTS ix_item_match_status_reason ON item_match_status (reason);
CREATE INDEX IF NOT EXISTS ix_item_match_status_stage ON item_match_status (stage);

-- Etapa com modelo: um pedido por compra (ou parte dela) com preco em aberto.
CREATE TABLE IF NOT EXISTS item_match_requests (
    compra_key     VARCHAR(80) NOT NULL,
    part           INTEGER NOT NULL,
    stage          VARCHAR(12) NOT NULL,
    status         VARCHAR(12) NOT NULL,      -- enviado | ok | erro
    error          TEXT,
    attempts       INTEGER NOT NULL DEFAULT 0,
    batch_name     VARCHAR(120),
    request_map    JSONB NOT NULL,
    model          VARCHAR(60),
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    thought_tokens INTEGER,
    cost_usd       NUMERIC(12, 6),
    raw            JSONB,
    collected_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (compra_key, part)
);
CREATE INDEX IF NOT EXISTS ix_item_match_requests_stage ON item_match_requests (stage);
CREATE INDEX IF NOT EXISTS ix_item_match_requests_status ON item_match_requests (status);
CREATE INDEX IF NOT EXISTS ix_item_match_requests_batch_name ON item_match_requests (batch_name);
