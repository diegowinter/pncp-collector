-- Plano do pipeline, fase 4 (2026-12-07): leitura dos PDFs conferida.
--
-- `file_extractions.checks`: como o arquivo foi enviado ao Gemini (versao do pedido,
-- caminho, blocos, tipo real) e o resultado do conferidor de linha e de documento
-- (`extraction_rules`). A lista `items` nao e tocada: as marcas de cada linha ficam em
-- `checks.lines`, pela posicao.
--
-- `file_extractions.lines_changed_at`: quando mudou o conjunto de linhas que o casamento
-- pula. A etapa `casar` reve a compra cujo documento mudou depois da ultima rodada.
--
-- Colunas novas e nulas: nao reescrevem a tabela. Idempotente.

ALTER TABLE file_extractions ADD COLUMN IF NOT EXISTS checks jsonb;
ALTER TABLE file_extractions ADD COLUMN IF NOT EXISTS lines_changed_at timestamptz;

CREATE INDEX IF NOT EXISTS ix_file_extractions_lines_changed_at
    ON file_extractions (lines_changed_at) WHERE lines_changed_at IS NOT NULL;
