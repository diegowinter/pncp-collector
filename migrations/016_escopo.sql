-- Plano do pipeline, fase 3 (2026-12-06): classificacao com escopo.
--
-- `itens.predicted_scope`: a natureza do item (aquisicao, locacao, servico, seguro, peca,
-- usado, outro, indefinido), ao lado da categoria. `itens.scope_source`: quem decidiu
-- (`regra:<nome>`, `modelo:<id>`, `sem_sinal`). So a etapa `classificar` grava.
-- Nulo = item ainda sem escopo (previsao anterior a fase 3): passa como se fosse do escopo.
--
-- `scope_labels`: os rotulos de escopo por item, com a separacao treino/teste gravada.
-- Nasce das decisoes do pacote de 2026-11-29; categoria nova acrescenta os dela.
--
-- Colunas novas e nulas: nao reescrevem a tabela. Idempotente.

ALTER TABLE itens ADD COLUMN IF NOT EXISTS predicted_scope varchar(20);
ALTER TABLE itens ADD COLUMN IF NOT EXISTS scope_source varchar(60);

CREATE TABLE IF NOT EXISTS scope_labels (
    compra_key varchar(80) NOT NULL,
    numero_item integer NOT NULL,
    category varchar(40) NOT NULL,
    label varchar(20) NOT NULL,
    split varchar(10) NOT NULL,
    source varchar(40) NOT NULL,
    description_key varchar(12),
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (compra_key, numero_item)
);
CREATE INDEX IF NOT EXISTS ix_scope_labels_category ON scope_labels (category, split);
