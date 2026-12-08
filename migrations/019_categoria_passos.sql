-- Plano do pipeline, fase 7 (2026-12-08): categoria nova por comando.
--
-- `categories.progress` guarda o que cada passo do comando `categoria` fechou (quando,
-- com que numeros, as compras do piloto, o custo). O ESTADO continua em `status`.
-- Coluna nova com valor padrao: nao reescreve a tabela (15 linhas). Idempotente.

ALTER TABLE categories ADD COLUMN IF NOT EXISTS progress jsonb NOT NULL DEFAULT '{}'::jsonb;
