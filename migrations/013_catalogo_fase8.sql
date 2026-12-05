-- Fase 8 (2026-11-28): classificacao no catalogo federal (CATMAT/CATSER).
-- Tabelas novas; `create_schema` (qualquer comando do CLI) tambem as cria.

CREATE TABLE IF NOT EXISTS catalog_items (
    tipo         VARCHAR(10) NOT NULL,   -- material | servico
    codigo       INTEGER NOT NULL,
    descricao    TEXT NOT NULL,
    class_code   INTEGER NOT NULL,       -- PDM (CATMAT) ou classe (CATSER)
    collected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tipo, codigo)
);
CREATE INDEX IF NOT EXISTS ix_catalog_items_class_code ON catalog_items (class_code);

CREATE TABLE IF NOT EXISTS catalog_classes (
    tipo            VARCHAR(10) NOT NULL,
    class_code      INTEGER NOT NULL,
    name            TEXT NOT NULL,
    context         TEXT,
    item_count      INTEGER NOT NULL DEFAULT 0,
    embedding       BYTEA,               -- float32 little-endian
    embedding_model VARCHAR(60),
    collected_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tipo, class_code)
);

CREATE TABLE IF NOT EXISTS item_catalog_matches (
    descricao_norm      TEXT PRIMARY KEY,   -- mesma chave de item_labels
    descricao           TEXT NOT NULL,
    material_ou_servico VARCHAR(2),
    embedding           BYTEA,
    embedding_model     VARCHAR(60),
    candidates          JSONB,
    status              VARCHAR(12) NOT NULL DEFAULT 'pendente',  -- pendente | enviado | ok | erro
    error               TEXT,
    attempts            INTEGER NOT NULL DEFAULT 0,
    batch_name          VARCHAR(120),
    catalog_tipo        VARCHAR(10),
    class_code          INTEGER,
    class_name          TEXT,
    item_code           INTEGER,
    confidence          VARCHAR(10),
    model               VARCHAR(60),
    input_tokens        INTEGER,
    output_tokens       INTEGER,
    cost_usd            NUMERIC(12, 6),
    raw                 JSONB,
    collected_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_item_catalog_matches_status ON item_catalog_matches (status);
CREATE INDEX IF NOT EXISTS ix_item_catalog_matches_batch_name ON item_catalog_matches (batch_name);
CREATE INDEX IF NOT EXISTS ix_item_catalog_matches_class_code ON item_catalog_matches (class_code);
CREATE INDEX IF NOT EXISTS ix_item_catalog_matches_item_code ON item_catalog_matches (item_code);
CREATE INDEX IF NOT EXISTS ix_item_catalog_matches_confidence ON item_catalog_matches (confidence);

-- Categoria do projeto por classe do catalogo (2026-11-29). Carga: docs/catalogo_classes_categorias.csv
ALTER TABLE catalog_classes ADD COLUMN IF NOT EXISTS category VARCHAR(40);            -- categoria de item_rules ou outros; nulo = nao avaliada
ALTER TABLE catalog_classes ADD COLUMN IF NOT EXISTS category_confidence VARCHAR(10); -- alta | media
ALTER TABLE catalog_classes ADD COLUMN IF NOT EXISTS category_source VARCHAR(40);     -- claude-sonnet-subagente
