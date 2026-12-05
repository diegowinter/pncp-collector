-- Plano do pipeline, fase 0 (2026-12-05): estado inicial das categorias.
--
-- A tabela `categories` (criada pelo create_all) guarda so o ESTADO de cada categoria; a
-- definicao mora em `categories/<nome>.toml`. Entram como `ativa` as tres que ja tem as
-- etapas pagas rodando (viatura, arma_nao_letal, camera_corporal). As outras doze ja tem
-- rotulos e estao no classificador: `treinada`. `outros` nao e categoria de interesse e
-- nao entra. Categoria criada depois nasce `rascunho` (o `init-db` insere a partir do TOML).
--
-- Idempotente: linha que ja existe fica como esta.

INSERT INTO categories (name, status, activated_at) VALUES
    ('viatura',                    'ativa',    now()),
    ('arma_nao_letal',             'ativa',    now()),
    ('camera_corporal',            'ativa',    now()),
    ('arma_fogo',                  'treinada', NULL),
    ('municao',                    'treinada', NULL),
    ('protecao_balistica',         'treinada', NULL),
    ('equip_ti',                   'treinada', NULL),
    ('equip_comunicacao',          'treinada', NULL),
    ('bicicleta',                  'treinada', NULL),
    ('drone_rpas',                 'treinada', NULL),
    ('vestuario_operacional',      'treinada', NULL),
    ('servico_selecao',            'treinada', NULL),
    ('servico_seguranca',          'treinada', NULL),
    ('testes_proficiencia',        'treinada', NULL),
    ('manutencao_controle_acesso', 'treinada', NULL)
ON CONFLICT (name) DO NOTHING;
