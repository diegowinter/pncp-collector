# Contratos entre as fases

## Resumo para o Diego

Este arquivo é o "dicionário" do pipeline: os nomes das etapas, das tabelas novas, dos
estados de um preço e o formato do arquivo de uma categoria. Serve para que sessões
diferentes não inventem nomes diferentes para a mesma coisa. Hoje é uma **proposta**: os
nomes passam a valer quando a fase 0 e a fase 1 os criarem no código. Você não precisa
ler o resto, a não ser que queira opinar em algum nome.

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

### 3. Tabelas novas (`proposto`)

**`categories`**: `name` (pk), `status` (`rascunho`, `rotulada`, `treinada`, `piloto`,
`ativa`, `pausada`), `config_hash` (md5 do TOML carregado), `activated_at`, carimbos.
A definição mora no TOML; a tabela guarda só o estado.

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

**`audit_verdicts`**: lista de conferência (ver `GABARITO.md`): `audit` (`B`, `A`, `C`,
ou `piloto:<categoria>`), `row_id`, chave do preço ou do arquivo, `stratum`, `weight`,
uma coluna por quesito (`escopo`, `casamento`, `preco`, `codigo`, `enriquecida`, `linha`),
`obs`, `judged_by`, `judged_at`.

**`package_reviews`**: já existe no banco (colunas: `review_key`, `package`, `item_group`,
`descricao`, `descricao_pdf`, `decision`, `item_code`, `confidence`, `item_kind`,
`reason`, `enriched_description`, `source`, `offers`, `created_at`). A fase 0 só a
registra em `models.py`; não muda colunas.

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

### 7. Arquivo de categoria (`categories/<nome>.toml`, `proposto`)

```toml
name = "viatura"                 # igual ao nome do arquivo e ao valor em predicted_category
export_group = "Viatura"         # coluna grupo_plaseg
cover_group = "viaturas"         # grupo de triage_rules.GRUPOS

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
nature = "aquisicao"             # ou "servico" (categoria que é serviço por natureza)
min_estimated_price = 5000       # abaixo disso não é o bem
rental_units = ["mes", "hora", "km", "diaria"]
service_field_excludes = true    # material_ou_servico = S derruba
out_terms = { seguro = ["seguro", "apolice"], usado = ["leilao", "inservivel"], peca = ["pneu", "bateria"] }

[matching]                       # atributos que têm de bater entre PNCP e PDF quando os dois trazem
must_agree = []                  # em não letal: ["calibre", "agente", "ativo_inerte", "capacidade"]

[catalog]
classes = []                     # códigos de classe da família (hoje catalog_classes.category)
attributes = ["tracao", "combustivel", "lugares", "cilindrada", "potencia", "carroceria", "ano"]
blocked_codes = [320118]         # códigos que afirmam o que quase nunca vale

[[comparison_types]]             # tipo_comparacao; uma tabela por tipo
name = "sedan"
classes = []
terms = ["sedan", "seda"]
```

Carga por `categories.load()`; os dicionários de `item_rules` e `triage_rules` passam a
ser montados a partir dela. `munição não letal` é `export_group` secundário de
`arma_nao_letal` (campo `secondary_groups`), decidido na etapa 7.

### 8. Chaves de `settings` (`proposto`, fora `item_interest_threshold`, que existe)

`item_interest_threshold`, `budget_usd_day`, `budget_usd_month`, `contracts_rescan_days`
(15), `atas_full_scan_every_days`, `pilot_compras` (200), `quality_alarm_<medida>`.

### 9. Comandos (`proposto`)

`atualizar [--ate ETAPA | --so ETAPA]`, `status`, `medir`, `exportar`,
`categoria <nome> criar|rotular|treinar|catalogo|piloto|ativar`. Comandos antigos saem da
ajuda no fim da fase 1 e ficam acessíveis em `avulsos/`.
