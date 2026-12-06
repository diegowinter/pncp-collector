-- Plano do pipeline, fase 2 (2026-12-05): coleta incremental.
--
-- `capa_changed_at` em `atas` e `contratos`: quando a capa entrou ou chegou diferente do
-- que estava gravado, na busca por data de atualizacao. Nulo nas linhas que ja existiam
-- (iguais desde a ultima varredura completa). A etapa `casar` reve a compra cuja capa
-- mudou depois da ultima rodada de casamento.
--
-- Coluna nova e nula: nao reescreve a tabela. Idempotente.

ALTER TABLE atas ADD COLUMN IF NOT EXISTS capa_changed_at timestamptz;
ALTER TABLE contratos ADD COLUMN IF NOT EXISTS capa_changed_at timestamptz;

-- So as capas que mudaram entram no indice: a consulta e sempre "mudou depois de X".
CREATE INDEX IF NOT EXISTS ix_atas_capa_changed_at ON atas (capa_changed_at) WHERE capa_changed_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_contratos_capa_changed_at ON contratos (capa_changed_at) WHERE capa_changed_at IS NOT NULL;

-- A etapa `casar` tambem reve a compra cujo resultado foi buscado de novo.
CREATE INDEX IF NOT EXISTS ix_itens_resultados_updated_at ON itens_resultados (updated_at);
