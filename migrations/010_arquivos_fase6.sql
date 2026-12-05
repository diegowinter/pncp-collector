-- Fase 6: download dos arquivos e extracao de itens pelo LLM.
--
-- `arquivos` ganha o estado do download. `storage_key` e relativa
-- (`contrato/<cnpj>/<resto do id>/0001.pdf`): no disco fica em PNCP_FILES_DIR/<chave>
-- e num bucket e o nome do objeto, entao subir para a nuvem nao mexe no banco.
-- ADD COLUMN sem default (ou com default constante) e instantaneo.
--
-- `file_extractions` guarda, 1:1 com o arquivo, os itens que o LLM listou e a
-- resposta inteira (`raw`), para reprocessar sem pagar de novo.
--
-- Idempotente. Em banco novo o `create_schema` ja cria tudo.

ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS download_status VARCHAR(12);
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS download_error TEXT;
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS download_attempts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS downloaded_at TIMESTAMPTZ;
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS storage_key TEXT;
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS file_ext VARCHAR(10);
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS content_type VARCHAR(160);
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS size_bytes BIGINT;
ALTER TABLE arquivos ADD COLUMN IF NOT EXISTS sha256 VARCHAR(64);
CREATE INDEX IF NOT EXISTS ix_arquivos_download_status ON arquivos (download_status);

CREATE TABLE IF NOT EXISTS file_extractions (
    documento_tipo VARCHAR(10) NOT NULL,
    documento_id VARCHAR(80) NOT NULL,
    sequencial_documento INTEGER NOT NULL,
    status VARCHAR(12) NOT NULL,
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    model VARCHAR(60),
    supplier_ni TEXT,
    items JSONB,
    item_count INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    thought_tokens INTEGER,
    cost_usd NUMERIC(12, 6),
    extracted_at TIMESTAMPTZ,
    raw JSONB,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (documento_tipo, documento_id, sequencial_documento)
);
CREATE INDEX IF NOT EXISTS ix_file_extractions_status ON file_extractions (status);

-- Modo de lote do Gemini (2026-11-21): lote em que o arquivo foi enviado. Enquanto a
-- resposta nao e coletada, `status` fica 'enviado'.
ALTER TABLE file_extractions ADD COLUMN IF NOT EXISTS batch_name VARCHAR(120);
CREATE INDEX IF NOT EXISTS ix_file_extractions_batch_name ON file_extractions (batch_name);

-- Motivo do documento sem itens (2026-11-28): quando `item_count` = 0, o modelo diz se
-- o arquivo so traz o valor global, se nao e o instrumento ou se esta ilegivel, e o
-- valor total que o documento cita. Extracao anterior a esta data fica com NULL.
ALTER TABLE file_extractions ADD COLUMN IF NOT EXISTS empty_reason VARCHAR(20);
ALTER TABLE file_extractions ADD COLUMN IF NOT EXISTS global_value NUMERIC(18, 2);
CREATE INDEX IF NOT EXISTS ix_file_extractions_empty_reason ON file_extractions (empty_reason);
