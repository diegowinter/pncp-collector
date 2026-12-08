# Contratos entre as fases

## Resumo para o Diego

Este arquivo é o "dicionário" do pipeline: os nomes das etapas, das tabelas novas, dos
estados de um preço e o formato do arquivo de uma categoria. Serve para que sessões
diferentes não inventem nomes diferentes para a mesma coisa. A fase 0 pôs em vigor o
arquivo de categoria e as tabelas de categorias, da lista de conferência e das migrações.
A fase 1 pôs em vigor as oito etapas, os comandos novos, o teto de gasto e as três tabelas
do caminho do preço (estado do preço, tabela de exportação e decisão por descrição). A
fase 2 pôs em vigor a busca só do que é novo no PNCP: os nomes dela estão na seção 10. A
fase 3 pôs em vigor o **escopo**: cada item ganha, além da classe, a natureza dele
(compra, locação, serviço, seguro, peça, usado). O item de locação não é descartado, fica
marcado; cada classe diz no arquivo dela qual natureza quer (seção 11). A fase 4 pôs em
vigor a **leitura conferida**: cada documento lido passa por uma conferência automática,
que marca a linha suspeita sem apagar nada, e o documento que falhou ganha um caminho de
recuperação (seção 12). O que continua como **proposta** são as colunas da fase 5 e o
comando `categoria`.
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

### 1. Etapas (`em vigor desde a fase 1`)

Ordem fixa (`stages.STAGE_NAMES`). O nome é o que `atualizar --so` e `--ate` aceitam.

| # | Nome | Lê | Grava | Por baixo |
|---|---|---|---|---|
| 1 | `capas` | API de consulta do PNCP, busca por data de atualização | `atas`, `contratos`, `compras` | `pipeline.Collector.collect_delta` (desde a fase 2; seção 10). Só o que foi incluído ou alterado nos dias que faltam. Não começa nem retoma varredura completa |
| 2 | `itens` | API de detalhe | `itens` | `Detailer._fetch_itens` e `_persist_compras`, para toda compra com `items_status` pendente ou em erro: a compra nova e a que a etapa `capas` devolveu à fila (seção 10) |
| 3 | `classificar` | `itens` | `itens.predicted_*` (categoria, interesse e, desde a fase 3, `predicted_scope` e `scope_source`) | `item_classifier.ItemClassifier.predict`; o escopo é de `scope_rules` e `scope_classifier` (seção 11) |
| 4 | `precos` | API de detalhe | `itens_resultados`, `arquivos`, `detail_status` | `Detailer.run(steps="CAD", min_interest=limiar)` |
| 5 | `pdfs` | `arquivos` | arquivos em disco, `file_extractions` (com `checks`, desde a fase 4) | `files.FileDownloader`, `ItemExtractor.submit_batches` e `collect_batches`, `ExtractionChecker` (seção 12) |
| 6 | `casar` | `itens_resultados`, `file_extractions` | `item_matches`, `item_match_status` | `matching.ItemMatcher`; `ModelMatcher._submit` e `_collect` (sem esperar o lote) |
| 7 | `codificar` | preços casados | `description_decisions` | decisões do pacote já carregadas + `publish_rules.automatic_decision` + `catalog.CatalogClassifier` (fila paga) |
| 8 | `publicar` | tudo acima | `export_rows`, `price_status` | `publish_rules.decide_all` |

Contrato de uma etapa (pacote `stages/`, um arquivo por etapa; base em `stages/base.py`):

```python
class Stage:
    name: str                      # um dos oito nomes acima
    paid: bool                     # True em pdfs, casar (parte com modelo) e codificar
    run_id: int | None             # a rodada em collection_runs (quem roda preenche)
    def pending(self, scope: Scope) -> int: ...      # quanto falta; só lê o banco
    def run(self, scope: Scope, budget: Budget) -> StageResult: ...
```

- `Scope(categories, min_interest, compra_keys=None)`: as categorias `ativa` da tabela
  `categories` e o limiar de interesse em vigor. As etapas 1 a 4 valem para tudo e só
  usam o limiar. `compra_keys` é para piloto.
- **Preço-alvo** (o recorte das etapas 5 a 8): resultado válido (`is_valid`) de item de
  interesse que é alvo de categoria ativa, decidido **por item**
  (`publish_rules.target_category`): a categoria prevista é ativa, ou o item bate no
  campo `[target]` do arquivo de uma categoria ativa. As etapas 5 a 7 chamam classes cuja
  unidade de trabalho é a compra: trabalham nas compras que têm preço-alvo (como as
  "fatias" faziam). Quem filtra por item é a `publicar`, e só preço-alvo ganha linha em
  `price_status`. Desde a fase 3, as etapas 5 a 7 só trabalham nas compras que têm
  preço-alvo **dentro do escopo** (`publish_rules.in_scope`; `stages.base.Targets.
  compra_keys`); o preço-alvo fora do escopo continua na lista só para ganhar a linha
  `retido` com o motivo (seção 11).
- `Budget(day_limit, month_limit, spent_day, spent_month)`: `remaining` é o menor dos dois
  saldos; `affordable(custo unitário)` diz quantas unidades cabem. O custo entra no
  momento do **envio**, pelo custo médio já pago da unidade (arquivo, pedido de
  casamento, descrição); o custo real aparece em `details` quando o lote volta. Sem
  saldo, a etapa não envia e devolve `stopped = "teto"`, com a estimativa do que ficou
  (`details.not_sent`).
- `StageResult`: `processed`, `waiting` (enviado em lote, esperando voltar), `failed`,
  `cost_usd`, `stopped` (`teto`, `interrompido` ou vazio), `details`. Gravado em
  `collection_runs` com `dataset = "etapa:<nome>"`, mais `pending_before`. As classes de
  baixo continuam gravando as rodadas delas com os nomes antigos.
- Etapa sem nada pendente não roda **nem deixa registro**. Etapa paga parada pelo teto
  continua pendente e deixa um registro `teto` a cada rodada.
- Etapa nunca fica esperando lote: coleta o que voltou, envia o que cabe e devolve.
- Sem estado fora do banco. Rodar duas vezes seguidas não muda nenhuma linha de dado nem
  gasta (arquivo que falhou no download é tentado de novo até `PNCP_DOWNLOAD_MAX_ATTEMPTS`).
- `casar` refaz as regras só nas compras do recorte com preço válido ainda sem situação,
  ou com algo gravado depois do início da última rodada de casamento que terminou:
  extração de arquivo e, desde a fase 2, capa de ata ou de contrato que entrou ou mudou
  (`capa_changed_at`) e resultado buscado de novo (`itens_resultados.updated_at`) e,
  desde a fase 4, documento cujas linhas puladas pelo casamento mudaram
  (`file_extractions.lines_changed_at`; seção 12).

Quem roda: `stages.run_pipeline(context, only, until)`; o banco das etapas é
`stage_db.StageRepository` (o `DetailRepository` mais as consultas novas).

### 2. Chaves

- **Preço** (a unidade do pipeline da etapa 4 em diante):
  `(compra_key, numero_item, sequencial_resultado)`, como em `itens_resultados`.
- **Documento**: `(documento_tipo, documento_id)`, com `documento_tipo` em `ata`,
  `contrato`. **Arquivo**: documento + `sequencial_documento`. **Linha do PDF**: arquivo +
  `extracted_index` (posição em `file_extractions.items`).
- **Descrição** (unidade da etapa 7): `description_key`, 12 caracteres. **Na fase 1 é a
  chave do pacote de 29/11** (`publish_rules.package_keys`), para as decisões gravadas
  continuarem valendo. São duas, e a do retrabalho vale antes:
  - `base` = 12 primeiros do md5 de `grupo|descrição do PNCP|descrição específica`;
  - `rework` = `r` + 11 primeiros do md5 de `grupo|descrição do PNCP|linha do PDF|objeto do
    documento`.

  Textos limpos por `plaseg_export.clean_text` e normalizados por
  `item_rules.normalize_descricao`; `grupo` é o nome da categoria, salvo `nao_letal` para
  `arma_nao_letal`; a descrição específica é a de `plaseg_export.specific_description`
  (linha do PDF do melhor documento, se tiver palavra em comum com o PNCP; senão o PNCP).
  Medido em 2026-12-05: 15.763 de 15.763 preços avaliados em 29/11 caem na mesma chave.
  A chave única por descrição (md5 da descrição específica + `|` + categoria) é da fase 6.

### 3. Tabelas novas (todas `em vigor`: fase 0 ou fase 1, como marcado)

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

**`price_status`** (`em vigor desde a fase 1`; ORM `models.PriceStatus`, valores em
`models.PriceState`): uma linha por preço-alvo de categoria ativa. Só a etapa `publicar`
grava, pela diferença: a linha cujo conteúdo não mudou não é tocada.

| Coluna | Conteúdo |
|---|---|
| chave do preço | três colunas |
| `category` | categoria de que o item é alvo |
| `stage` | etapa em que o preço está ou parou (nome da seção 1) |
| `status` | `andando`, `esperando` (o que falta já foi enviado em lote), `publicado`, `retido` |
| `reason` | obrigatório quando `retido`; da lista da seção 5 |
| `detail` | texto livre curto: o que o revisor escreveu, a classe do catálogo, quantos arquivos faltam |
| `description_key` | a decisão que valeu para o preço (ou a chave `base` que ele espera) |
| `run_id` | rodada (`etapa:publicar`) que gravou a linha por último |

**`export_rows`** (`em vigor desde a fase 1`; ORM `models.ExportRow`): uma linha por preço
publicado; é a tabela em formato de exportação. Valores em tipo próprio (número, data); o
texto do arquivo ("1.234,56", "dd/mm/aaaa") é montado por `plaseg_export.export_file_row`.

| Grupo | Colunas |
|---|---|
| Chave | chave do preço (pk), `category` |
| Formato PLASEG (as 25 de `plaseg_export.COLUMNS`, em snake_case) | `codigo_catalogo`, `material_ou_servico`, `tipo`, `nome`, `descricao_base`, `descricao_especifica`, `orgao`, `cnpj_orgao`, `uf`, `numero_controle_pncp`, `sequencial_compra`, `sequencial_ata`, `ano`, `item`, `unidade`, `quantidade`, `valor_homologado`, `valor_estimado`, `fornecedor`, `data_resultado`, `origem`, `fim_vigencia`, `link_pdf`, `outros_pdfs`, `codigo_atribuido_por` (`package_reviews`, ou `modelo` / `mais proximo` quando o código é da etapa automática) |
| Do pacote de 29/11 | `grupo_plaseg`, `tipo_item`, `confianca_codigo` (`alta`, `media`, `baixa`, `sem codigo`), `descricao_enriquecida` |
| Novas | `match_method`, `valor_unitario_pdf`, `quantidade_pdf`, `warnings` (lista de avisos da seção 6), `documento_tipo`, `documento_id`, `sequencial_documento`, `extracted_index`, `description_key`, `run_id`, `published_at`; e, ainda vazias, `tipo_comparacao`, `marca` (fase 6), `match_confidence`, `price_check` (fase 5) |

`exportar` (`plaseg_export.write_export`) despeja as 25 colunas do arquivo entregue em
29/11, com os títulos e a ordem dele (`DELIVERY_COLUMNS`: as 24 do formato com a
enriquecida logo depois da específica), e depois `Grupo PLASEG`, `Tipo do Item`,
`Confianca do Codigo`, `Categoria` e `Avisos`. `tipo_comparacao` e `match_confidence`
entram no arquivo quando as fases 5 e 6 as preencherem. Linha que deixa de valer é apagada
de `export_rows` e o motivo vai para `price_status`.

**`description_decisions`** (`em vigor desde a fase 1`; ORM `models.DescriptionDecision`):
decisão da etapa 7, uma por `description_key` (seção 2).

| Coluna | Conteúdo |
|---|---|
| `description_key` (pk), `category` | a chave e a categoria |
| `descricao`, `descricao_especifica`, `source_text` | o texto do PNCP, a descrição específica sobre a qual se decidiu e de onde ela veio (`pdf` ou `pncp`) |
| `scope_final`, `note` | `dentro` ou `fora`; `note` é o texto livre de quem decidiu (o motivo do `fora`, ou uma observação) |
| `grupo_plaseg` | `Viatura`, `Arma não letal`, `Munição não letal`...; nulo quando `fora` |
| `catalog_tipo`, `item_code`, `class_code` | `material` ou `servico`, o item e a classe do catálogo |
| `code_confidence`, `code_source` | `alta`, `media`, `baixa`, `generico`; `code_source` (`modelo`, `mais proximo`) só na etapa automática |
| `item_kind`, `enriched_description` | o "tipo do item" e a descrição enriquecida do pacote |
| `tipo_comparacao`, `attribute_check`, `cost_usd` | da fase 6; vazias |
| `decided_by` | `package_reviews`, `catalogo_automatico`, e na fase 6 `modelo:<id>`, `humano` |

Na fase 1 há dois tipos de linha:

- `package_reviews` (15.471): cada linha de `package_reviews`, com `description_key =
  review_key`, carregada por `avulsos/pacote_2026-11-29/carrega_decisoes.py` (pode rodar de
  novo). A enriquecida é a do passo 3 do pacote (arquivos `enriquecida_p3_*.csv`, por
  `publish_rules.enrichment_key` da descrição específica), que foi a entregue; a de
  `package_reviews.enriched_description` é a dos passos anteriores e não é usada.
- `catalogo_automatico`: a etapa `codificar` grava para a descrição casada que o pacote
  não cobre, a partir de `item_catalog_matches` (`publish_rules.automatic_decision`):
  classe de serviço em categoria de aquisição é `fora` (o descarte de 5.267 preços do
  `prepara.py`, agora com motivo); classe que não é da família da categoria é `fora`;
  sem classe, ou classe de confiança baixa, é `dentro` sem código (o preço fica retido
  por `sem_codigo`); senão `dentro`, com o item que o modelo apontou ou o mais próximo da
  classe e confiança `baixa`. Família = classes de `[catalog].classes` da categoria e das
  categorias de `target.from_categories`. Para estas decisões a regra de piso de preço e
  de unidade de locação (`[scope]`) vale **por preço**, na etapa `publicar`.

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

**`scope_labels`** (`em vigor desde a fase 3`; ORM `models.ScopeLabel`; migração 016): o
rótulo de escopo de um **item**, dado por quem decidiu com o documento na frente. É de
onde saem o treino e a medida do escopo. Chave `(compra_key, numero_item)`.

| Coluna | Conteúdo |
|---|---|
| `category` | categoria de que o item era alvo quando foi rotulado |
| `label` | `aquisicao` (compra do bem da categoria), `locacao`, `servico`, `seguro`, `peca`, `usado`, `outro_bem` (compra de um bem que não é da categoria: trator, reboque, airsoft), `preco_baixo` (fora pelo piso de preço; tipo não identificado), `vago` (compra do bem, mas a descrição não diz qual) e `duvidoso` (decisão `dentro` que o filtro de preço tirou da entrega, ou com a nota "preço atípico": não treina nem conta na medida) |
| `split` | `treino` ou `teste`. Teste = md5 da `description_key` terminando em `0`, `1` ou `2` (`GABARITO.md`, seção 3). O teste nunca treina |
| `source` | `package_reviews` ou `catalogo_automatico` (quem tinha decidido); categoria nova acrescenta a origem dela |
| `description_key`, `note` | a decisão de onde o rótulo veio e o texto do revisor |

Carga por `avulsos/fase3/carrega_rotulos_escopo.py --gravar` (pode rodar de novo: apaga e
regrava as duas origens), a partir de `price_status` ligado a `description_decisions`.
Carregada em 2026-12-06: 20.596 itens (viatura 19.617, arma não letal 978, câmera 1).
**Não dá para refazer a carga depois da primeira `publicar` com o escopo ligado**: o
preço fora do escopo passa a parar na etapa `classificar` e perde a ligação com a
decisão. Por isso os rótulos moram numa tabela própria.

**`package_reviews`** (`em vigor desde a fase 0` como ORM `models.PackageReview`; a tabela
já existia): `review_key`, `package`, `item_group`, `descricao`, `descricao_pdf`,
`decision`, `item_code`, `confidence`, `item_kind`, `reason`, `enriched_description`,
`source`, `offers` (inteiro: **quantos** preços a descrição cobre, não a lista deles),
`created_at`. Colunas não mudaram.

### 4. Colunas novas em tabelas existentes

`em vigor desde a fase 2` (migração `015_capa_alterada.sql`): `atas.capa_changed_at` e
`contratos.capa_changed_at` (data e hora; ORM em `models.DetailMixin`). Quando a capa
entrou ou chegou diferente do que estava gravado, na busca por data de atualização. Nulo
= igual desde a última varredura completa. Só a etapa `capas` grava. Índice parcial (só
as linhas preenchidas), criado pela migração, e um índice em `itens_resultados.updated_at`.

`em vigor desde a fase 3` (migração `016_escopo.sql`; só a etapa `classificar` grava):

| Tabela | Coluna | Valores |
|---|---|---|
| `itens` | `predicted_scope` | `aquisicao`, `locacao`, `servico`, `seguro`, `peca`, `usado`, `outro`, `indefinido` (`scope_rules.SCOPES`). Nulo = item ainda sem escopo (previsão anterior à fase 3) |
| `itens` | `scope_source` | `regra:inicio`, `regra:texto`, `regra:unidade`, `regra:objeto`, `regra:piso_preco`, `regra:contexto`, `regra:natureza`, `modelo:<id do modelo de escopo>`, `sem_sinal` |

`itens.predicted_model` passou a guardar o identificador da **previsão**, não só do modelo
de categorias: `<modelo de categorias>+e<modelo de escopo>-r<assinatura das regras de
escopo>-c<assinatura das regras de categoria>` (`ItemClassifier.prediction_id`; cabe nos 80
caracteres). Mudou qualquer parte, o item fica sem previsão atual.

`em vigor desde a fase 4` (migração `017_conferencia_extracao.sql`; ORM em
`models.FileExtraction`; detalhe na seção 12):

| Tabela | Coluna | Conteúdo |
|---|---|---|
| `file_extractions` | `checks` (json) | o que o envio grava (`prompt`, `route`, `route_tries`, `chunks`, `real_type`, `unreadable`, `rereading`, `reread_failed`) e o que o conferidor grava (`version`, `lines`, `flags`, `sum_vs_cover`, `sum_ratio`, `supplier`, `supplier_vs_cover`, `warnings`, `reread`) |
| `file_extractions` | `lines_changed_at` | quando mudou o conjunto de linhas que o casamento pula. A etapa `casar` revê a compra, como faz com extração nova |

As marcas de cada linha ficam em `checks.lines` (posição da linha em `items`, como texto →
lista de marcas), e **não** numa chave `flags` dentro de cada item, como estava proposto:
a lista `items` continua sendo exatamente o que o modelo devolveu, e o conferidor pode ser
refeito sem regravar a leitura.

`proposto`:

| Tabela | Coluna | Valores | Fase |
|---|---|---|---|
| `item_matches` | `confidence` | `forte`, `media`, `fraca` | 5 |
| `item_matches` | `price_check` | `igual`, `total_como_unitario`, `mensal_x_n`, `virgula_deslocada`, `diverge`, `sem_preco_no_pdf` | 5 |
| `item_matches` | `quantity_check` | `igual`, `diferente`, `sem_quantidade` | 5 |

Interesse para as etapas 4 em diante (`em vigor desde a fase 3`) = `predicted_interest >=
limiar` **e** a natureza do item é a que a categoria prevista quer (`scope_rules.accepts`;
em SQL, `db.in_scope_sql`). Item `indefinido` e item sem escopo gravado passam. Detalhe na
seção 11.

### 5. Motivos de `retido` (lista fechada)

| `reason` | Etapa | Quando |
|---|---|---|
| `documento_cancelado` | 1 | a ata ligada ao preço passou a constar como cancelada no PNCP, e nenhum outro documento casou. Acrescentado na fase 2 |
| `fora_escopo:<locacao\|servico\|seguro\|peca\|usado\|maquina\|outro\|aquisicao>` | 3, 4 ou 7 | etapa 3: a natureza do item (`predicted_scope`) não é a que a categoria quer; etapa 4: preço homologado abaixo do piso da categoria (`outro`); etapa 7: a porta final com o PDF (decisão `fora`). `aquisicao` só aparece em categoria de locação. Seção 11 |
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
| `preco_fora_da_faixa` | 8 | filtro de preço do pacote de 29/11: preço zerado, preço por unidade de medida, ou 20 vezes acima ou abaixo da mediana da classe (classe com 5 preços ou mais). Acrescentado na fase 1; as fases 5 e 6 o trocam por conferência contra o PDF e faixa por tipo de comparação |
| `alarme_qualidade` | 8 | publicação segurada pelo alarme da fase 9 |

Em uso desde a fase 1 (constantes em `publish_rules`): `fora_escopo:*`, `sem_arquivo`,
`documento_ilegivel`, `nao_casou`, `casamento_fraco`, `sem_codigo`, `preco_fora_da_faixa`.
Desde a fase 2: `documento_cancelado` (`stage = capas`; `publish_rules.resolve` tira a ata
cancelada da escolha do documento, e o motivo só aparece quando não sobra outro).
Os demais esperam a fase que os produz. Como a fase 1 preenche:

- `fora_escopo:<tipo>`: o tipo sai do texto livre da decisão por palavras-chave
  (`publish_rules.scope_reason`), nesta ordem: `seguro`, `locacao`, `usado`, `maquina`,
  `peca`, `servico`, senão `outro` ("preço abaixo de 5 mil" cai em `outro`). Decisão da
  etapa automática: classe de serviço dá `seguro`, `locacao` ou `servico`; classe de outra
  família dá `outro`. O texto original fica em `detail`. Sempre com `stage = codificar`.
  Desde a fase 3 este é o caminho da **porta final** (o preço que passou pelo escopo da
  etapa 3 e o revisor ou o catálogo disse `fora`). O `fora_escopo:*` da etapa 3 tem
  `stage = classificar` e `detail` = "natureza do item: <escopo> (<scope_source>)"; o do
  piso pelo preço homologado tem `stage = precos`. As regras de unidade de locação e de
  piso que a fase 1 aplicava na `publicar` (só para decisão automática) saíram de lá.
  Decisão automática `fora` só por classe de serviço não vale para o item que a etapa 3
  marcou `aquisicao`: o preço fica `sem_codigo` (o errado é o código).
- `sem_arquivo` (`stage = precos`): a compra não tem documento com arquivo para ler, ou o
  preço está decidido como dentro e o documento casado não tem arquivo no PNCP. Desde a
  fase 4, o contrato de fornecedor que não venceu nenhum item ativo da compra não conta
  como arquivo para ler (seção 12): a compra que só tem contratos assim cai aqui.
- `documento_ilegivel` (`stage = pdfs`): há arquivo listado, nenhum com itens extraídos, e
  nada mais por ler. Desde a fase 4, "nada mais por ler" = nenhum arquivo da compra tem
  caminho até o Gemini (`file_rules.next_route`): esgotou as tentativas e os caminhos de
  recuperação, ou é formato sem conserto.
- `nao_casou`: regras sem par (`fornecedor_ausente`, `sem_preco_igual`), o "não consta" do
  modelo, ou `casado` sem ligação única. `casamento_fraco`: situação `fraco` ou `grupo`.
- Preço ainda `andando`: em `pdfs` (arquivo da compra por baixar ou por ler), em `casar`
  (sem situação, ou em aberto para o modelo) ou em `codificar` (descrição sem decisão).

### 6. Avisos na linha publicada (`warnings`, lista fechada)

`unitario_corrigido_pelo_pdf`, `vigencia_encerrada`, `unidade_incomum`, `bem_identificado`
(placa, chassi), `codigo_generico`, `quantidade_diferente_do_pdf`, `sem_uf`,
`contrato_derivado_de_ata`, `desconto_percentual`.

A fase 1 só preenche `sem_uf` e `contrato_derivado_de_ata`; os demais são das fases 5 e 6.

### 7. Arquivo de categoria (`categories/<nome>.toml`, `em vigor desde a fase 0`)

Um arquivo por categoria, mais `outros.toml` (só `name`, `order` e `[criterion]`),
`_cover_groups.toml` (texto `includes`/`excludes` de cada grupo da capa, na ordem das
perguntas da triagem) e, desde a fase 3, `_scope.toml` (as regras gerais de escopo, que
valem para todo item). Carga e conferência no módulo `categories` (campo desconhecido no
topo ou em `[scope]`, `[exclusion]` e `[target]`, nome diferente do arquivo, `order`
repetido, grupo inexistente e regex inválida são recusados com o nome do arquivo).

O que o código **já lê**: `name`, `order`, `[criterion]`, `[sieve]`, `[rule]`,
`cover_group` (fase 0); desde a fase 1, `[target]` (quem é item-alvo), `export_group`
(coluna `grupo_plaseg` da decisão automática) e `[catalog].classes` (a família da
categoria); desde a fase 3, `[exclusion]`, `[scope]` inteiro (`nature`,
`min_estimated_price`, `starts`, `contains`) e `target.interest_pattern`. O que está
gravado e **nenhum código lê ainda**: `secondary_groups`, `[matching]` (fase 5),
`catalog.attributes`, `catalog.blocked_codes` e `[[comparison_types]]` (fase 6). Saíram
do formato na fase 3: `scope.rental_units` (virou `[units]` de `_scope.toml`),
`scope.service_field_excludes` (medido: o campo material/serviço do PNCP derrubaria 2,4%
das compras de verdade; é só entrada do modelo) e `scope.out_terms` (virou `starts` e
`contains`). `[catalog].classes` tem as 122 classes de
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

[exclusion]                      # opcional (fase 3): descrição que NÃO é da categoria mesmo quando o modelo a escolhe
starts = '(trator|reboque|triciclo)'     # no começo da descrição; "caminhao trator" continua viatura
contains = 'airsoft|spray de silicone'   # em qualquer lugar da descrição. O item vai para `outros`, sem interesse

[target]                         # opcional (fase 1): item-alvo que o classificador não pôs na categoria
extra_pattern = 'taser|incapacitante'            # descrição que bate entra, qualquer que seja a categoria prevista
from_categories = { municao = 'borracha|lacrimog' }  # só itens previstos nessa categoria que batem
interest_pattern = 'proj[eé]til.*borracha'       # fase 3: descrição que ganha interesse 1 na previsão, para chegar a ser alvo

[scope]                          # fase 3: a natureza que a categoria QUER e as regras de escopo só dela
nature = "aquisicao"             # "aquisicao" (só compra), "locacao" (só aluguel), "ambos" (os dois: camera_corporal),
                                 # "servico" (categoria que é serviço por natureza: aceita tudo)
object_nouns = 'veiculo|viatura'  # nomes do bem no objeto da compra: liga a regra geral de locação pelo objeto,
                                 # a unidade de tempo como locação e a trava do modelo (seção 11). Sem ele, nenhuma das três vale
min_estimated_price = 5000       # abaixo disso não é o bem: escopo `outro`. Vale pelo preço estimado (etapa 3) e pelo homologado (etapa 4)

[scope.starts]                   # começo da descrição que denuncia a natureza: escopo -> regex
peca = '(pneus?|baterias?|kit)\y'
[scope.contains]                 # idem, em qualquer lugar da descrição
outro = '\yplaca\W{0,3}[a-z]{3}\W?[0-9][a-z0-9][0-9]{2}\y'

[scope.context]                  # contexto exigido: sem ele o item fica `outro` (`regra:contexto`)
requires = 'polici|guarda'       # tem de aparecer na descrição do item OU no objeto da compra (texto sem acento)
when = 'capacete'                # opcional: a exigência só vale para a descrição em que isto bate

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
- `[target]` só existe em `arma_nao_letal`: é o recorte da rodada de 28 e 29/11 trazido
  como estava (o taser pelos nomes de catálogo e a munição não letal que o classificador
  põe em `municao`). A categoria prevista vale antes do texto: viatura que cita "spark"
  continua viatura. Campo desconhecido em `[target]` e regex inválida são recusados.
  Fase 3: `interest_pattern` e duas linhas novas em `from_categories` (`arma_fogo`,
  `outros`) trazem o lançador de 40 mm e o projétil não letal de borracha.
- Regex de `[exclusion]`, de `[scope]` e de `_scope.toml`: sintaxe do Postgres também
  (`\y`), mas escritas para o texto **sem acento e em minúsculas** (`scope_rules.plain`).
  "Começo da descrição" = os 60 primeiros caracteres depois de número, marcador e "item 3
  -" ou "lote 01:" (`scope_rules.start_of`). As de `[target]`, `[sieve]` e `[rule]`
  continuam valendo no texto original, sem diferenciar maiúsculas.
- Em `starts`, `contains` e `[units]` a chave é o escopo que a regra afirma: `locacao`,
  `servico`, `seguro`, `peca`, `usado` ou `outro` (nunca `aquisicao` nem `indefinido`).
- `_scope.toml`: `[units]` (escopo -> palavras inteiras da unidade de medida), `[starts]`
  e `[contains]` (escopo -> regex), para todo item de qualquer categoria. As regras da
  categoria valem antes das gerais.
- `_scope.toml`, objeto da compra: `[object_starts]` (escopo -> regex no começo do objeto,
  depois da fórmula de abertura; `{bem}` é trocado pelo `scope.object_nouns` da categoria
  do item, e a regra que cita `{bem}` não vale para a categoria que não o informa),
  `object_unless` (se bate no objeto ou na descrição, a regra do objeto não vale: compra
  mista), `object_keeps` e `object_keeps_unless` (a trava do modelo; seção 11).
- Categoria nova de outra natureza (ex.: "locação de veículo") é um arquivo com
  `nature = "locacao"`: os itens já estão marcados `locacao` no banco. O que ela ainda
  precisa é do caminho de categoria nova (fase 7), porque o classificador de categorias
  foi rotulado com "locação vai para `outros`": só a locação que ele hoje chama de
  `viatura` já está junta.
- Pasta: `categories/` na raiz, ou `PNCP_CATEGORIES_DIR` (`config.Settings.categories_dir`).

### 8. Chaves de `settings`

Em vigor: `item_interest_threshold` e, desde a fase 1, `budget_usd_day` e
`budget_usd_month` (teto de gasto das etapas pagas, em dólares; `models.BUDGET_USD_*_KEY`).
As duas nascem com o valor de `PNCP_BUDGET_USD_DAY` e `PNCP_BUDGET_USD_MONTH` do `.env`
(padrão **0**: nenhuma chamada paga) na primeira vez que o `atualizar` roda; dali em
diante o banco manda. Para mudar: `update settings set value = '5' where key =
'budget_usd_day'` (e o mesmo para o mês). O gasto contado é a soma de `cost_usd` das
rodadas `etapa:*` de `collection_runs` no dia e no mês.

Desde a fase 2: `capas_rescan_days` (`models.CAPAS_RESCAN_DAYS_KEY`; nasce com o valor de
`PNCP_CAPAS_RESCAN_DAYS`, padrão **2**): por quantos dias, depois de fechado, um dia de
atualização ainda é buscado de novo (a cauda; seção 10). Vale para atas e contratos.
Substitui o `contracts_rescan_days` (15) que estava proposto: com a busca por data de
atualização a retificação aparece no dia em que foi feita, e a cauda só cobre a página
que anda durante a leitura.

`proposto`: `atas_full_scan_every_days` (fase 9, se a conferência da fase 8 pedir),
`pilot_compras` (200), `quality_alarm_<medida>`.

### 9. Comandos

`em vigor desde a fase 1`: `atualizar [--ate ETAPA | --so ETAPA]`, `status` (o funil),
`medir`, `exportar [--saida PASTA]`. `proposto` (fase 7): `categoria <nome>
criar|rotular|treinar|catalogo|piloto|ativar`.

Os comandos de antes do pipeline (`atas`, `contratos`, `detalhar`, `limiar`, `triar`,
`triar-itens`, `treinar-itens`, `prever-itens`, `baixar-arquivos`, `extrair-itens`,
`casar-itens`, `carregar-catalogo`, `classificar-catalogo`, `exportar-plaseg`, `all`,
`reset-db`) saíram da ajuda (`hidden=True`) e **continuam funcionando**: são as peças que
as etapas chamam. Não foram para `avulsos/`. O `status` antigo virou `status-detalhe`.
Desde a fase 2, `atas` e `contratos` são a **varredura completa de manutenção** (por
vigência e por publicação, a janela inteira): o `atualizar` não as chama.

`em vigor desde a fase 3`, fora da ajuda como os de treino: `treinar-escopo [--limite
0.015]` (treina o modelo de escopo com `scope_labels`, mede no teste e salva em
`models/`). Depois dele, e depois de qualquer mudança em regra de escopo, de exclusão ou
de interesse por texto, o próximo `atualizar` refaz a previsão do banco inteiro na etapa
`classificar`. `PNCP_SCOPE_MAX_FALSE_DROP` (`config.scope_max_false_drop`, padrão 0,015) é
o limite de compras derrubadas que o treino mira na validação; não é chave de `settings`.

`init-db` (`em vigor desde a fase 0`, sem opção nova): cria as tabelas que faltam, aplica as
migrações pendentes de `migrations/NNN_nome.sql` e alinha `categories` com os TOML. Tabela
nova não pede migração; migração é para alterar tabela existente ou semear dado.

### 10. Coleta incremental (`em vigor desde a fase 2`)

Regras puras em `collect_rules.py`; execução em `pipeline.Collector` (`delta_plan`,
`collect_delta`, `_write_delta_page`); etapa em `stages/capas.py`.

**De onde vem.** Dois caminhos da API de consulta que filtram `dataAtualizacaoGlobal`
(o dia em que o registro foi incluído ou alterado): `/api/consulta/v1/atas/atualizacao` e
`/api/consulta/v1/contratos/atualizacao` (`client.iter_atas_updated_pages`,
`iter_contratos_updated_pages`). Mesmos parâmetros dos caminhos antigos.

**Nomes no controle.** `collection_days`, `collection_day_progress` e `collection_runs`
usam `dataset` = `atas_alteradas` e `contratos_alterados` (`collect_rules.DELTA_ATAS`,
`DELTA_CONTRATOS`). Em `collection_days`, `day` é o dia de atualização e `reference` é o
dia em que a rodada começou: o mesmo dia pode ter mais de uma linha (a cauda). `atas` e
`contratos` continuam sendo os nomes da varredura completa.

**Quais dias** (`collect_rules.delta_days` e `delta_start`). Do ponto de partida até
ontem (hoje ainda não acabou). Ponto de partida: o mais antigo entre o primeiro dia já
buscado e a `reference` da última varredura completa; banco vazio, hoje menos
`signature_max_age_days`. Entra o dia nunca buscado e o dia da cauda: o que ainda não foi
buscado `capas_rescan_days` dias depois de fechado, e nem hoje. Com a cauda em 2, cada dia
é buscado três vezes (D+1, D+2, D+3). Segunda rodada no mesmo dia: nenhum dia.

**O que fazer com cada capa** (`collect_rules.capa_action`), comparando o payload com o
`raw` gravado:

| Caso | O que acontece |
|---|---|
| `nova` (não está no banco e passa nos filtros locais) | gravada; `capa_changed_at` = agora; a compra é criada (`db.seed_compras`) e nasce na fila da etapa `itens` |
| `alterada` (está no banco, payload diferente) | regravada; `capa_changed_at` = agora; `detail_status` volta a `pendente` com `detailed_at` nulo, para a etapa `precos` pedir a lista de arquivos de novo |
| `igual` | não é tocada |
| `descartada` (filtros locais) | não entra. Exceção: a capa que **já está no banco** é regravada mesmo cancelada ou com assinatura fora da janela, para o cancelamento ficar gravado e a capa antiga continuar atualizada |

Para a capa `nova` ou `alterada`, a compra que já tinha itens volta para a fila da etapa
`itens` (`db.reopen_compras`: `items_status` = `pendente`) se tem item de interesse
(`predicted_interest` no limiar) ou se tinha voltado sem itens. As outras não: sem item
de interesse não há preço para mudar. Na etapa `itens`, o item que chega diferente do
gravado (`collect_rules.item_changes`): descrição nova zera `predicted_model` (a etapa
`classificar` prevê de novo); `data_atualizacao`, situação, `tem_resultado` ou descrição
diferentes, em item cujo resultado já foi buscado, zeram `results_fetched_at` (a etapa
`precos` busca de novo).

**Registro da rodada** (`collection_runs`, `etapa:capas`, em `stats.details`):
`reference`, `rescan_days`, `days_before` (dias que faltavam, por conjunto), `calls`
(chamadas de listagem da rodada) e, por conjunto, os contadores de `FilterStats`
(`fetched`, `kept`, `new`, `changed`, `unchanged`, `discarded`, `compras_reopened`,
`calls`, `failed_days`).

### 11. Escopo (`em vigor desde a fase 3`)

Regras puras em `scope_rules.py`; treino e carga do modelo em `scope_classifier.py`;
execução dentro de `ItemClassifier.predict` (etapa `classificar`); regras em
`categories/_scope.toml` e no `[scope]` de cada categoria (seção 7).

**Ideia.** O escopo é a **natureza do item**, não uma propriedade da categoria: o item de
locação não é descartado nem vira "fora" genérico, fica marcado `locacao`. Quem decide o
que entra é a categoria, pelo `scope.nature` (decisão do Diego, 2026-12-06).

| `scope.nature` | Aceita (`scope_rules.accepts`) |
|---|---|
| `aquisicao` (padrão; também vale para `outros`) | `aquisicao` |
| `locacao` | `locacao` |
| `ambos` | `aquisicao`, `locacao` |
| `servico` (categoria que é serviço por natureza) | tudo |

Em toda natureza passam também `indefinido` e o item sem escopo gravado: nada é
descartado na dúvida, e a dúvida se resolve com o PDF.

**Ordem da decisão por item** (`ScopeRules.decide`; a primeira que bate vale):

1. `regra:inicio`: começo da descrição, regras da categoria e depois as gerais.
2. `regra:texto`: qualquer lugar da descrição (`contains`).
3. `regra:unidade`: palavra inteira da unidade de medida (`[units]` de `_scope.toml`).
   A unidade de tempo ou distância só marca `locacao` na categoria que informa
   `scope.object_nouns` (bem que pode ser alugado): balaclava com unidade "KM" é erro de
   preenchimento.
3a. `regra:objeto`: começo do objeto da compra (`scope_rules.object_start` tira a fórmula
   "registro de preços para futura contratação de empresa especializada na prestação de
   serviços de"). Só é olhado quando o próprio item não disse nada, e nunca quando o
   objeto ou o item falam em aquisição (`object_unless`). `locacao` exige a locação **do
   bem da categoria** ("locação de 8 viaturas"); `seguro` vale para toda categoria.
4. `regra:piso_preco`: preço estimado maior que zero e abaixo de
   `scope.min_estimated_price` → `outro`.
4a. `regra:contexto`: a categoria tem `[scope.context]` e nem a descrição do item nem o
   objeto da compra (inteiro) trazem `requires` → `outro`. Com `when`, só para a
   descrição em que ele bate. É para a categoria cujo critério pede uso em segurança
   pública e cujo bem é comum fora dela: `bicicleta`, `vestuario_operacional`, o capacete
   de `protecao_balistica`. Só o órgão comprador não conta (não está na compra).
5. `regra:natureza`: categoria de natureza `servico` sem regra → `servico`.
6. `modelo:<id>`: só nas categorias que o modelo cobre. P(aquisicao) a partir de
   `accept_at` → `aquisicao`; abaixo de `drop_below` → a classe mais provável que não é
   compra; entre os dois → `indefinido`. Trava: se o modelo tiraria o item e o objeto
   começa por "aquisição de <bem da categoria>" sem falar de seguro, locação, peça ou
   manutenção (`object_keeps`), o item fica `indefinido` e segue para o PDF.
7. `sem_sinal` → `indefinido`.

O escopo é gravado para **todo** item com descrição, de qualquer categoria (inclusive
`outros`): as regras gerais não dependem de categoria.

**Modelo de escopo.** `models/scope_classifier.joblib` e `.json` (fora do git). TF-IDF da
descrição (palavras e caracteres) e do objeto da compra, mais categoria, unidade, faixa do
preço estimado e campo material/serviço como palavras (`scope_rules.meta_tokens`);
regressão logística. Classes: `aquisicao`, `locacao`, `servico`, `seguro`, `peca`, `usado`.
Rótulo → classe em `scope_classifier.LABEL_CLASS`: `vago` e `outro_bem` treinam como
`aquisicao` (o modelo responde só a natureza; quem tira o trator é a exclusão por texto);
`preco_baixo` e `duvidoso` não treinam. A descrição de treino que aparece no teste sai do
treino. Limiar por categoria escolhido em previsões fora da amostra (validação cruzada
agrupada pela descrição): o maior `drop_below` (teto 0,5) em que as compras de verdade
derrubadas por regra e por modelo não passam de `scope_max_false_drop`. Categoria com
menos de 300 exemplos de cada lado, ou em que o modelo derruba menos de 20% do resto,
**não é coberta** e fica só com as regras (os motivos ficam em `not_covered` do `.json`).
Em 2026-12-06 o modelo cobre só `viatura`.

**Exclusão e interesse por texto** (mexem na categoria, não no escopo; `item_rules.excluded`
e `forces_interest`, aplicados em `item_classifier.decide_prediction`): o item que bate no
`[exclusion]` da categoria que o modelo escolheu vai para `outros`, com interesse 0; o
item que bate em algum `target.interest_pattern` fica com interesse 1.

**Onde o escopo age nas etapas seguintes:**

- Etapa 4 e os recortes por compra (`db.in_scope_sql`, usado em `DetailRepository.
  _interest_item`, `select_items_for_results`, `reopen_compras` e
  `StageRepository.match_pending_compras`): item fora do escopo não tem resultado buscado,
  não entra no casamento, não puxa lista de arquivos nem PDF.
- Preço que já existia: continua em `valid_interest_prices` (sem filtro), para a
  `publicar` gravar `retido` com o motivo. `publish_rules.scope_gate` devolve (etapa,
  motivo, detalhe): `classificar` + `fora_escopo:<escopo>` quando a natureza não é aceita;
  `precos` + `fora_escopo:outro` quando o preço **homologado** está abaixo do piso. A
  porta vale antes do casamento e de qualquer decisão, inclusive a do pacote de 29/11.
- Etapas 5 a 7: só as compras com preço-alvo que passa na porta (`Targets.compra_keys`).

**Medida** (`measure.scope_measures`, tabela "Escopo" do `medir`; `GABARITO.md`, seção 3):
no `split = teste` de `scope_labels`, pelo que está gravado em `itens`.

### 12. Leitura conferida (`em vigor desde a fase 4`)

Regras puras em `extraction_rules.py` (conferidor) e em `file_rules.py` (pedido, caminhos,
blocos, contrato que não vale ler); execução em `files.py` (`ItemExtractor`,
`ExtractionChecker`) e `pdf_tools.py` (poppler, DOCX, ZIP); etapa em `stages/pdfs.py`.

**Conferidor de linha** (`extraction_rules.line_flags`). Marcas, em `checks.lines`:

| Marca | Quando |
|---|---|
| `conta_nao_fecha:<razão>` | unitário × quantidade difere do total em mais de 1% (os três presentes). Razão = (unitário × quantidade) ÷ total: `x12`, `/12` (valor mensal contra total anual), `x10`, `/10`, `x100`, `/100`, `x1000`, `/1000` (vírgula deslocada) ou `outra` |
| `nao_e_item` | texto de empenho ("valor que se empenha para...", "empenho da despesa com...", "restos a pagar"), "Item 06" ou "Lote 2" sozinhos, linha de total, número de processo |
| `sem_nome_produto` | a descrição não tem nenhuma palavra de 3 letras além de "item", "lote", "ref" (só código, só número) |
| `sem_valor` | a linha não tem unitário, total nem quantidade, num documento em que outra linha tem preço: costuma ser especificação de anexo ou lista de coberturas lida como item |
| `repetida` | linha idêntica a uma anterior do mesmo documento (número, lote, fornecedor, descrição, unitário, quantidade). A primeira fica sem marca |
| `numero_repetido` | o número do item aparece com conteúdos diferentes no mesmo lote e fornecedor. Todas as linhas do número são marcadas. O lote é comparado pelo número dele ("LOTE 01: VEÍCULOS LEVES" e "01" são o mesmo) |

Nada é apagado. O casamento **pula** as linhas `nao_e_item` e `repetida`
(`extraction_rules.MATCH_IGNORES`; `match_rules.Document.ignored`, também no pedido ao
modelo de casamento). As outras marcas são para a fase 5 (`price_check`).

**Conferidor de documento** (`extraction_rules.document_checks`), no mesmo `checks`:

| Chave | Valores |
|---|---|
| `version` | versão do conferidor (`extraction_rules.VERSION`). Extração `ok` com outra versão é conferida de novo na próxima rodada da etapa `pdfs` |
| `flags` | quantas linhas por marca (sem a razão) |
| `sum_vs_cover`, `sum_ratio` | só contrato: soma dos itens (sem as linhas puladas) ÷ valor global da capa. `igual` (até 1%), `abaixo`, `acima`, `sem_valor` |
| `supplier` | de onde o casamento tira o fornecedor: `documento`, `itens` (todos os itens trazem), `parcial`, `ausente` |
| `supplier_vs_cover` | só contrato: fornecedor do PDF contra o da capa. `igual` (ou mesma raiz de CNPJ), `diferente`, `sem_fornecedor`, `sem_capa` |
| `warnings` | `lista_parcial` (soma abaixo da capa), `itens_de_outro_fornecedor` (soma acima e há item com outro CNPJ), `soma_acima_da_capa` |
| `reread` | o documento volta ao Gemini: `sem_fornecedor` (ata com itens e fornecedor `ausente` ou `parcial`) ou `conta_nao_fecha` (30% ou mais das linhas conferíveis, com 5 ou mais). Só o documento lido com pedido anterior (`prompt` menor que `file_rules.PROMPT_VERSION`), uma vez |

A capa usada é a do momento da conferência: capa que mudar depois não refaz a conta.

**O que o envio grava em `checks`** (`files.sent_checks` e `ItemExtractor._with_results`):
`prompt` (versão do pedido; ausente = 1, o de 2026-11-19; 2 = o da fase 4), `route` e
`route_tries` (caminho da última tentativa e quantas vezes seguidas), `chunks` (em quantos
blocos foi), `real_type` (o que o modelo disse que o documento é: `ata`, `contrato`,
`nota_empenho`, `termo_aditivo`, `autorizacao_fornecimento`, `outro`; só o pedido novo
pergunta), `unreadable` (motivo do arquivo sem conserto), `rereading` (releitura em
andamento) e `reread_failed` (a releitura falhou; a leitura antiga ficou).

**Caminhos** (`file_rules.next_route`; nome em `checks.route`):

| Situação | Caminho |
|---|---|
| nunca tentado, PDF | `pdf` (inteiro, dentro do pedido); acima de 18 MB, `pdf:arquivo` (inteiro, enviado antes pela Files API do Gemini e citado no pedido); acima de 50 MB, ilegível (`grande_demais`) |
| nunca tentado, ZIP | o PDF de dentro (vários são juntados); sem PDF, o DOCX de dentro |
| nunca tentado, DOCX ou TXT | `texto` (tabela do DOCX: uma linha por linha, células separadas por ` \| `) |
| outro formato (RAR, DOC, RTF, XLSX, ODT...) | registrado como ilegível, uma vez, sem custo |
| resposta cortada (`MAX_TOKENS`) | `pdf:5` (blocos de 5 páginas), depois `pdf:2`; depois, sem caminho |
| bloqueio "recitation" | `texto` (texto do PDF pelo `pdftotext`), uma vez |
| "invalid argument" | `pdf:arquivo` (o que veio em base64 é decodificado antes), depois `texto` |
| outro erro | o mesmo caminho: o comum até `PNCP_EXTRACTION_MAX_ATTEMPTS`, o de recuperação até 2 vezes |
| lido e reprovado (`reread`) | inteiro, com o pedido novo |

Blocos (`file_rules.page_blocks`): do segundo em diante, o bloco começa **uma página
antes** (a última do bloco anterior), porque a linha de tabela atravessa a quebra (a
descrição numa página, o número e o preço na seguinte). Bloco que passa de 18 MB é partido
ao meio; teto de saída de 32 mil tokens. A chave de um bloco no lote é
`<tipo>|<documento>|<sequencial>#<parte>/<partes>`. O documento só vira `ok` quando
**todos** os blocos voltam e servem: as listas são juntadas na ordem
(`file_rules.merge_extractions`), a linha da página repetida entra uma vez só (mesmo
número e lote, sem preço que discorde, e preço igual ou começo de descrição igual; fica a
descrição mais completa), e a que escapar ganha a marca `repetida`. O pedido de um bloco
manda não listar linha sem preço e sem quantidade (especificação de anexo). Releitura que
falha não apaga a leitura antiga.

PDF em que cada página separada sai do tamanho do arquivo (as páginas compartilham os
mesmos recursos) não é dividido: fica ilegível com o motivo
`paginas_com_recurso_compartilhado`. Por isso o arquivo grande vai inteiro pela Files API,
e não em blocos. O PDF enviado para lá chama-se `pncp-pdf-...`; é apagado na primeira
rodada sem lote pendente (o Google o apaga sozinho em 48 horas).

**Arquivo sem conserto**: `status = ok`, `item_count = 0`, `empty_reason = ilegivel` e
`checks.unreadable` com o motivo (`formato_<ext>`, `sem_texto`, `grande_demais`,
`pagina_grande_demais`, `paginas_com_recurso_compartilhado`, `zip sem pdf nem docx`, erro
do poppler).

**Poppler** (`pdfinfo`, `pdfseparate`, `pdfunite`, `pdftotext`): dependência do sistema
dos caminhos de recuperação em blocos e em texto. Procurado em `PNCP_POPPLER_DIR`, no PATH e, no Windows, na
pasta do winget. Sem ele, o arquivo que precisa de bloco ou de texto **espera** (nada é
gravado, nenhuma tentativa é gasta) e o caminho comum segue.

**Contrato que não vale ler** (`file_rules.skip_contract`; `StageRepository.files_to_work`
e `winners_by_compra`): a capa do contrato diz o fornecedor e ele não é fornecedor de
nenhum preço-alvo dentro do escopo da compra. Não é baixado nem enviado, e não conta
como arquivo por ler nem como arquivo listado (`file_wait_state`). Sem fornecedor na capa,
lê-se. O contrato continua entrando no casamento só com a capa, como todo contrato sem
arquivo lido.

**Custo no teto** (`stages/pdfs.route_weight`): o envio conta o custo médio por arquivo já
pago vezes o peso do caminho: 1 (inteiro ou texto), 3 (`pdf:arquivo`), 15 (blocos depois
de resposta cortada). Registrar o ilegível não custa. O custo real aparece quando o lote
volta (`details.collected.actual_cost_usd`) e pode passar da estimativa: nos lotes de
05/12 foi US$ 5,52 contra US$ 2,41 estimados, antes de haver peso por caminho.

**Ordem da etapa `pdfs`**: recolhe o lote que voltou; baixa; confere (`ExtractionChecker`,
sem custo); envia o que cabe no teto; devolve a vez.

**Medida** (`measure.extraction_measures`, tabela "Leitura dos PDFs" do `medir`): "sem
marca" recalcula as marcas de todo documento lido e compara com `checks.lines`.
