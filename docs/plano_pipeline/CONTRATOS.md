# Contratos entre as fases

## Resumo para o Diego

Este arquivo é o "dicionário" do pipeline: os nomes das etapas, das tabelas novas, dos
estados de um preço e o formato do arquivo de uma categoria. Serve para que sessões
diferentes não inventem nomes diferentes para a mesma coisa. A fase 0 já pôs em vigor uma
parte: o arquivo de categoria e as tabelas de categorias, da lista de conferência e das
migrações. O resto ainda é **proposta** e passa a valer quando a fase 1 criar no código.
Você não precisa ler o resto, a não ser que queira opinar em algum nome.

## Detalhe (para o agente)

**Regra de uso.** Antes de criar tabela, coluna, estado, motivo ou campo de categoria,
procure aqui. Se não existir, acrescente aqui **no mesmo commit** e anote em `ESTADO.md`
("Contratos alterados"). Cada item traz a situação: `proposto` (ainda não existe no
código) ou `em vigor desde a fase N`. Se o código divergir deste arquivo, o código em vigor
vence e este arquivo é corrigido.

Convenção de nomes (de `CLAUDE.md`): identificadores em inglês; campos do PNCP em
snake_case original; **valores** de estado e classificação em português, minúsculos, sem
acento, com `_`.

### 1. Etapas (`proposto`)

Ordem fixa. O nome é o que `atualizar --so` e `--ate` aceitam.

| # | Nome | Lê | Grava | Por baixo, hoje |
|---|---|---|---|---|
| 1 | `capas` | API de consulta do PNCP | `atas`, `contratos`, `compras` | `pipeline.Collector` |
| 2 | `itens` | API de detalhe | `itens` | `detail.Detailer` passo B, `scripts/baixar_itens.py` |
| 3 | `classificar` | `itens` | `itens.predicted_*` | `item_classifier.ItemClassifier` |
| 4 | `precos` | API de detalhe | `itens_resultados`, `arquivos`, `detail_status` | `Detailer` passos C, A, D |
| 5 | `pdfs` | `arquivos` | arquivos em disco, `file_extractions` | `files.FileDownloader`, `files.ItemExtractor` |
| 6 | `casar` | `itens_resultados`, `file_extractions` | `item_matches`, `item_match_status` | `matching.ItemMatcher`, `ModelMatcher` |
| 7 | `codificar` | linhas casadas | `description_decisions` | `catalog.CatalogClassifier` + o que os subagentes fizeram |
| 8 | `publicar` | tudo acima | `export_rows`, `price_status` | `plaseg_export`, `monta_pacote.py` |

Contrato de uma etapa (módulo `stages/`, um arquivo por etapa):

```python
class Stage(Protocol):
    name: str                      # um dos oito nomes acima
    paid: bool                     # True nas etapas 5, 6 (parte com modelo) e 7
    def pending(self, scope: Scope) -> int: ...      # quanto falta; só lê o banco
    def run(self, scope: Scope, budget: Budget) -> StageResult: ...
```

- `Scope`: lista de categorias ativas (etapas 5 a 8) ou "tudo" (etapas 1 a 4). Nenhum
  outro filtro entra por parâmetro; piloto usa `Scope` com lista de `compra_key`.
- `Budget`: teto em dólar restante no dia e no mês (de `settings`). Etapa que esgota para
  limpo e devolve `StageResult.stopped = "teto"`.
- `StageResult`: `processed`, `waiting` (lote enviado, esperando voltar), `failed`,
  `cost_usd`, `stopped`. Gravado em `collection_runs` com `dataset = "etapa:<nome>"`.
- Etapa nunca fica esperando lote: envia, grava `waiting` e devolve.
- Sem estado fora do banco. Rodar duas vezes seguidas não muda nada nem gasta.

### 2. Chaves

- **Preço** (a unidade do pipeline da etapa 4 em diante):
  `(compra_key, numero_item, sequencial_resultado)`, como em `itens_resultados`.
- **Documento**: `(documento_tipo, documento_id)`, com `documento_tipo` em `ata`,
  `contrato`. **Arquivo**: documento + `sequencial_documento`. **Linha do PDF**: arquivo +
  `extracted_index` (posição em `file_extractions.items`).
- **Descrição** (unidade da etapa 7): `description_key` = md5 do texto normalizado por
  `item_rules.normalize_descricao` da descrição específica escolhida + `|` + categoria.

### 3. Tabelas novas (`proposto`, salvo as marcadas `em vigor`)

**`categories`** (`em vigor desde a fase 0`; ORM `models.CategoryRow`, valores em
`models.CategoryStatus`): `name` (pk), `status` (`rascunho`, `rotulada`, `treinada`,
`piloto`, `ativa`, `pausada`), `config_hash` (md5 do TOML carregado), `activated_at`,
carimbos. A definição mora no TOML; a tabela guarda só o estado. `outros` não entra.
Estado inicial pela migração `014_categorias_iniciais.sql`: `ativa` em `viatura`,
`arma_nao_letal` e `camera_corporal`; `treinada` nas outras doze. O `init-db` chama
`db.sync_categories`: categoria com arquivo e sem linha entra como `rascunho`, e o
`config_hash` é atualizado; o estado nunca é mexido por ele.

**`schema_migrations`** (`em vigor desde a fase 0`; ORM `models.SchemaMigration`):
`version` (pk, o número do arquivo de `migrations/`), `name`, `how` (`aplicada`, ou `base`
= já estava no banco quando o controle começou), `applied_at`. Regras no módulo
`migrations`: controle = tabela **com registro** (tabela vazia não conta, porque qualquer
comando chama o `create_all`); banco novo roda todas; banco antigo sem controle registra
001 a 013 como `base` sem rodar, se a coluna `catalog_classes.category_source` existe, e
para com instrução se não existe.

**`price_status`**: uma linha por preço-alvo de categoria ativa.

| Coluna | Conteúdo |
|---|---|
| chave do preço | três colunas |
| `category` | categoria do item |
| `stage` | etapa em que o preço está (nome da seção 1) |
| `status` | `andando`, `esperando`, `publicado`, `retido` |
| `reason` | obrigatório quando `retido`; da lista da seção 5 |
| `detail` | texto livre curto (ex.: "PNCP 36000 = PDF 3000 x 12") |
| `run_id` | rodada que gravou por último |

**`export_rows`**: uma linha por preço publicado; é a tabela em formato de exportação.

| Grupo | Colunas |
|---|---|
| Chave | chave do preço (pk), `category` |
| Formato PLASEG (as 25 de `plaseg_export.COLUMNS`, em snake_case) | `codigo_catalogo`, `material_ou_servico`, `tipo`, `nome`, `descricao_base`, `descricao_especifica`, `orgao`, `cnpj_orgao`, `uf`, `numero_controle_pncp`, `sequencial_compra`, `sequencial_ata`, `ano`, `item`, `unidade`, `quantidade`, `valor_homologado`, `valor_estimado`, `fornecedor`, `data_resultado`, `origem`, `fim_vigencia`, `link_pdf`, `outros_pdfs`, `codigo_atribuido_por` |
| Do pacote de 29/11 | `grupo_plaseg`, `tipo_item`, `confianca_codigo`, `descricao_enriquecida` |
| Novas | `tipo_comparacao`, `marca`, `match_method`, `match_confidence`, `price_check`, `valor_unitario_pdf`, `quantidade_pdf`, `warnings` (lista de avisos da seção 6), `documento_tipo`, `documento_id`, `sequencial_documento`, `extracted_index`, `description_key`, `run_id`, `published_at` |

`exportar` despeja as colunas do formato PLASEG + pacote + `tipo_comparacao`,
`match_confidence` e `warnings`, com os títulos de coluna do arquivo entregue em 29/11.
Linha que deixa de valer é apagada de `export_rows` e o motivo vai para `price_status`.

**`description_decisions`**: decisão da etapa 7, uma por `description_key`:
`category`, `descricao_especifica`, `source_text` (`pdf` ou `pncp`), `scope_final`,
`grupo_plaseg`, `item_code`, `class_code`, `code_confidence` (`alta`, `media`, `baixa`,
`generico`), `tipo_comparacao`, `enriched_description`, `attribute_check` (`ok`,
`contradiz:<atributo>`), `decided_by` (`modelo:<id>`, `package_reviews`, `humano`),
`cost_usd`, carimbos. As 15.471 linhas de `package_reviews` entram aqui como
`decided_by = package_reviews` na fase 1.

**`audit_verdicts`** (`em vigor desde a fase 0`; ORM `models.AuditVerdict`): lista de
conferência (ver `GABARITO.md`). Chave `(audit, row_id)`, com `audit` em `B`, `A`, `C`,
depois `B2`, `B3`... ou `piloto:<categoria>`.

| Coluna | Conteúdo |
|---|---|
| `compra_key`, `numero_item`, `sequencial_resultado` | chave do preço; preenchida em B e C, nula em A |
| `documento_tipo`, `documento_id`, `sequencial_documento`, `extracted_index` | arquivo e linha do PDF; em C `sequencial_documento` = 0 e `extracted_index` nulo (casado pela capa); em A só o arquivo |
| `stratum`, `weight` | B: estrato de `tallyB.strat` e peso = população ÷ amostra do estrato (os pesos somam 8.209). C: `stratum` = método do casamento, sem peso. A: nulos |
| `escopo`, `casamento`, `preco`, `codigo`, `enriquecida`, `linha` | os seis quesitos, em minúsculas; só B |
| `obs` | texto do revisor |
| `details` (json) | o que não é quesito. B: `grupo_plaseg`, `codigo_catalogo`. A: as colunas do CSV do documento (`tipo_real`, `paginas`, `itens_no_pdf`, `itens_extraidos`, `faltando`, `inventados`, `erros_valor`, `erros_qtd`, `erros_desc`, `erros_numero`, `fornecedor`, `valor_global`; contagens como número) e `itens` (lista dos erros por item: `indice`, `campo`, `extraido`, `correto`, `obs`). C: `veredito`, `tipo_real`, `lista_itens`, `preco_unitario_no_pdf`, `qtd_no_pdf`, `extracao` |
| `judged_by`, `judged_at` | quem julgou (`claude-sonnet-subagente`) e quando |

Carga de 05/12 por `avulsos/auditoria/carrega_vereditos.py` (idempotente): B 817, A 48, C 40.

**`package_reviews`** (`em vigor desde a fase 0` como ORM `models.PackageReview`; a tabela
já existia): `review_key`, `package`, `item_group`, `descricao`, `descricao_pdf`,
`decision`, `item_code`, `confidence`, `item_kind`, `reason`, `enriched_description`,
`source`, `offers` (inteiro: **quantos** preços a descrição cobre, não a lista deles),
`created_at`. Colunas não mudaram.

### 4. Colunas novas em tabelas existentes (`proposto`)

| Tabela | Coluna | Valores | Fase |
|---|---|---|---|
| `itens` | `predicted_scope` | `aquisicao`, `servico`, `locacao`, `peca`, `usado`, `indefinido` | 3 |
| `itens` | `scope_source` | `regra:<nome>`, `modelo` | 3 |
| `file_extractions` | `checks` (json) | por documento: `sum_vs_cover`, `supplier_vs_cover`, `real_type`, `chunks` | 4 |
| `file_extractions.items[]` | chave `flags` em cada item | lista: `conta_nao_fecha:<razao>`, `nao_e_item`, `sem_nome_produto`, `repetida`, `numero_repetido` | 4 |
| `item_matches` | `confidence` | `forte`, `media`, `fraca` | 5 |
| `item_matches` | `price_check` | `igual`, `total_como_unitario`, `mensal_x_n`, `virgula_deslocada`, `diverge`, `sem_preco_no_pdf` | 5 |
| `item_matches` | `quantity_check` | `igual`, `diferente`, `sem_quantidade` | 5 |

Interesse para as etapas 4 em diante = `predicted_interest >= limiar` **e**
`predicted_scope` em (`aquisicao`, `indefinido`), salvo categoria com
`scope.nature = "servico"`.

### 5. Motivos de `retido` (lista fechada)

| `reason` | Etapa | Quando |
|---|---|---|
| `fora_escopo:<locacao\|servico\|seguro\|peca\|usado\|maquina\|outro>` | 3 ou 7 | regra, modelo ou a porta final com o PDF |
| `sem_preco_valido` | 4 | item sem resultado `Informado` com preço > 0 |
| `nao_vencedor` | 4 | resultado de fornecedor que não venceu |
| `sem_arquivo` | 4 | nenhum documento da compra com arquivo para ler |
| `documento_ilegivel` | 5 | não é PDF, bloqueado, grande demais, sem conserto |
| `documento_sem_itens` | 5 | só valor global, e a capa não basta |
| `nao_casou` | 6 | documentos lidos e nenhuma linha compatível |
| `casamento_fraco` | 6 | só ligação de confiança `fraca` |
| `documento_nao_descreve_item` | 6 | casado só pela capa, sem descrição do item |
| `preco_diverge` | 6 | `price_check` = `diverge` ou `virgula_deslocada` sem conserto |
| `sem_descricao_de_produto` | 7 | nem PDF nem PNCP nomeiam o produto |
| `sem_codigo` | 7 | nenhuma classe do catálogo serve |
| `alarme_qualidade` | 8 | publicação segurada pelo alarme da fase 8 |

### 6. Avisos na linha publicada (`warnings`, lista fechada)

`unitario_corrigido_pelo_pdf`, `vigencia_encerrada`, `unidade_incomum`, `bem_identificado`
(placa, chassi), `codigo_generico`, `quantidade_diferente_do_pdf`, `sem_uf`,
`contrato_derivado_de_ata`, `desconto_percentual`.

### 7. Arquivo de categoria (`categories/<nome>.toml`, `em vigor desde a fase 0`)

Um arquivo por categoria, mais `outros.toml` (só `name`, `order` e `[criterion]`) e
`_cover_groups.toml` (texto `includes`/`excludes` de cada grupo da capa, na ordem das
perguntas da triagem). Carga e conferência no módulo `categories` (campo desconhecido no
topo, nome diferente do arquivo, `order` repetido, grupo inexistente e regex inválida são
recusados com o nome do arquivo).

O que o código **já lê**: `name`, `order`, `[criterion]`, `[sieve]`, `[rule]`,
`cover_group`. O que está gravado e **nenhum código lê ainda**: `export_group`,
`secondary_groups`, `[scope]` (fase 3), `[matching]` (fase 5), `[catalog]` e
`[[comparison_types]]` (fase 6). `[catalog].classes` tem as 122 classes de
`docs/catalogo_classes_categorias.csv` (um teste exige que os dois batam); a coluna
`catalog_classes.category` do banco continua carregada como estava.

```toml
name = "viatura"                 # igual ao nome do arquivo e ao valor em predicted_category
order = 8                        # posição na lista que o rotulador lê; `outros` tem o maior
export_group = "Viatura"         # coluna grupo_plaseg
secondary_groups = []            # em arma_nao_letal: ["Munição não letal"], decidido na etapa 7
cover_group = "viaturas"         # grupo de _cover_groups.toml (triage_rules.GRUPOS)

[criterion]                      # o texto que o rotulador lê (hoje item_rules.CATEGORIAS)
includes = "Veículo motorizado completo: carro, picape, van, moto, caminhão, ônibus, ambulância."
excludes = "Seguro, locação, manutenção, peça, máquina (trator, retroescavadeira), reboque avulso."
neighbors = ["outros"]           # categorias cujo critério precisa apontar para esta

[sieve]                          # entra em item_rules.SIEVE_PATTERN
patterns = ["viatura", "ve[ií]culo", "caminhonete", "motocicleta"]

[rule]                           # opcional; só categoria pequena (item_rules.CATEGORY_RULES)
name = ""                        # regex do nome inequívoco
accessory = ""                   # começo de descrição que denuncia acessório
generic = ""                     # começo genérico que vale se o objeto da compra traz o nome

[scope]
nature = "aquisicao"             # ou "servico" (serviço por natureza) ou "ambos" (camera_corporal: compra e locação)
min_estimated_price = 5000       # abaixo disso não é o bem
rental_units = ["mes", "hora", "km", "diaria"]
service_field_excludes = true    # material_ou_servico = S derruba
out_terms = { seguro = ["seguro", "apolice"], usado = ["leilao", "inservivel"], peca = ["pneu", "bateria"] }

[matching]                       # atributos que têm de bater entre PNCP e PDF quando os dois trazem
must_agree = []                  # em não letal: ["calibre", "agente", "ativo_inerte", "capacidade"]

[catalog]
classes = [                      # classes da família (hoje também em catalog_classes.category)
    { tipo = "material", class_code = 123, confidence = "alta" },
]
attributes = ["tracao", "combustivel", "lugares", "cilindrada", "potencia", "carroceria", "ano"]
blocked_codes = [320118]         # códigos que afirmam o que quase nunca vale

[[comparison_types]]             # tipo_comparacao; uma tabela por tipo
name = "sedan"
classes = []
terms = ["sedan", "seda"]
```

Carga por `categories.load()` (devolve `Category` na ordem de `order`). Os dicionários do
código são montados dela: `item_rules.CATEGORIAS` = `categories.criteria()`,
`SIEVE_PATTERN` = `categories.sieve_pattern()`, `CATEGORY_RULES` =
`categories.category_rules()`, `triage_rules.GRUPOS` = `categories.cover_groups()`.

- O critério que o rotulador lê é `includes` + `" NAO ENTRA: "` + `excludes` (só
  `includes` quando `excludes` é vazio). O texto enviado ao Jev ficou idêntico ao de antes.
- A peneira é a união, por `|`, dos `sieve.patterns` de todas as categorias, na ordem de
  `order`. São as mesmas 90 alternativas de antes em outra ordem (o resultado de
  `descricao ~* pattern` não depende da ordem). Termo que serve a duas categorias fica numa
  só (ex.: `controle de acesso` em `manutencao_controle_acesso`).
- Padrões em regex do Postgres (`\y` = fronteira de palavra), em aspas simples no TOML.
- A lista de categorias de um grupo da capa sai na ordem de `order`.
- `munição não letal` é `export_group` secundário de `arma_nao_letal` (campo
  `secondary_groups`), decidido na etapa 7.
- Pasta: `categories/` na raiz, ou `PNCP_CATEGORIES_DIR` (`config.Settings.categories_dir`).

### 8. Chaves de `settings` (`proposto`, fora `item_interest_threshold`, que existe)

`item_interest_threshold`, `budget_usd_day`, `budget_usd_month`, `contracts_rescan_days`
(15), `atas_full_scan_every_days`, `pilot_compras` (200), `quality_alarm_<medida>`.

### 9. Comandos (`proposto`)

`atualizar [--ate ETAPA | --so ETAPA]`, `status`, `medir`, `exportar`,
`categoria <nome> criar|rotular|treinar|catalogo|piloto|ativar`. Comandos antigos saem da
ajuda no fim da fase 1 e ficam acessíveis em `avulsos/`.

`init-db` (`em vigor desde a fase 0`, sem opção nova): cria as tabelas que faltam, aplica as
migrações pendentes de `migrations/NNN_nome.sql` e alinha `categories` com os TOML. Tabela
nova não pede migração; migração é para alterar tabela existente ou semear dado.
