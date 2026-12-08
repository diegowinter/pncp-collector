-- Plano do pipeline, fase 5 (2026-12-08): casamento e preco conferidos.
--
-- Cada ligacao de `item_matches` ganha a conferencia de preco e de quantidade contra a
-- linha do PDF (`price_rules`), a confianca e, quando a ligacao ficou fraca, o motivo
-- (`match_rules.grade`). `pdf_unit_price` e o unitario que a linha do PDF da: e o que a
-- etapa `publicar` usa quando o PNCP traz o total no lugar do unitario.
--
-- Colunas novas e nulas: nao reescrevem a tabela. A etapa `casar` as preenche ao refazer
-- as regras; ligacao gravada antes fica nula ate la. Idempotente.

ALTER TABLE item_matches ADD COLUMN IF NOT EXISTS confidence varchar(8);
ALTER TABLE item_matches ADD COLUMN IF NOT EXISTS price_check varchar(24);
ALTER TABLE item_matches ADD COLUMN IF NOT EXISTS quantity_check varchar(16);
ALTER TABLE item_matches ADD COLUMN IF NOT EXISTS weak_reason varchar(32);
ALTER TABLE item_matches ADD COLUMN IF NOT EXISTS pdf_unit_price numeric(18, 4);
