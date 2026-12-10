# Mapa do código

## Resumo para o Diego

Este arquivo diz onde cada parte do sistema mora e para onde vai no pipeline novo. Serve
para uma sessão nova não perder tempo procurando. Também lista os "remendos" feitos na
entrega de 29/11: desde a fase 1 todos estão dentro do sistema, com teste, e as fases 3 a 6
os trocam por regra de verdade. Nada aqui pede decisão sua.

## Detalhe (para o agente)

Retrato de 2026-12-08, com a fase 7 (os números de linhas das tabelas são de
2026-12-06, depois da recuperação do atraso da fase 2). Se o código tiver mudado, o código
vence: corrija este arquivo na seção "Para encerrar" da fase.

### 1. Módulos (`src/pncp_collector/`, 19 mil linhas)

| Módulo | O que faz | Etapa nova | Destino |
|---|---|---|---|
| `cli.py` | Na ajuda: `init-db`, `atualizar`, `status`, `medir`, `exportar` e, desde a fase 7, `categoria`. Os 16 comandos de antes continuam funcionando, escondidos (`hidden=True`); o `status` antigo é `status-detalhe` | todas | fica |
| `category_rules.py` (fase 7) | regras puras do comando `categoria`: ordem e trava dos passos (`blocked`, `advanced`, `next_step`), arquivo-modelo (`template`, `unfilled`, `next_order`), modelo ou regra (`decider`), trava do treino (`train_gate`), proposta de catálogo (`rank_classes`, `propose_attributes`, `propose_types`, `catalog_toml`), sorteio e arquivos do piloto (`pick`, `funnel`, `pilot_lines`, `read_verdicts`, `pilot_rates`, `activation_block`) | `categoria` | fica |
| `category_flow.py` (fase 7) | `CategoryFlow`: um método por passo; chama `ItemLabeler`, `ItemClassifier` e as etapas `pdfs`, `casar`, `codificar`; `class_votes` (classe do catálogo mais parecida, TF-IDF), `attribute_shares`, `pilot_estimate` | `categoria` | fica |
| `config.py` | `Settings` lido do `.env` (prefixo `PNCP_`) | todas | fica |
| `client.py` | HTTP do PNCP: consulta e detalhe, retry, limite de taxa. Desde a fase 2, também a busca por data de atualização (`iter_atas_updated_pages`, `iter_contratos_updated_pages`) e o contador `list_calls` | 1, 2, 4 | fica |
| `pipeline.py` | `Collector`: varredura dia a dia, retomada por dia e página. Desde a fase 2, a coleta incremental (`delta_plan`, `collect_delta`, `_write_delta_page`); a varredura completa (`collect_atas`, `collect_contratos`) ficou como manutenção | 1 | fica. Apesar do nome, **não** é o pipeline novo |
| `collect_rules.py` (fase 2) | regras puras da coleta incremental: quais dias buscar (`delta_days`, `delta_start`), o que fazer com cada capa (`capa_action`), o que um item baixado de novo reabre (`item_changes`) | 1 e 2 | fica |
| `filters.py`, `schemas.py`, `ids.py` | filtro local, payload → linha, chaves e URLs | 1, 2, 4 | ficam |
| `detail.py`, `detail_rules.py` | `Detailer`: passos A (arquivos), B (itens), C (resultados), D (status) | 2 e 4 | fica; B vira etapa 2, C+A+D viram etapa 4 |
| `categories.py` | carga e conferência de `categories/*.toml`; monta os dicionários de `item_rules` e `triage_rules`. Fase 3: confere `[scope]`, `[exclusion]` e `target.interest_pattern`, e `scope()` monta as regras de escopo (`_scope.toml` + o `[scope]` de cada categoria). Fase 5: confere `[matching]`; `must_agree()` (categoria prevista → atributos que têm de bater) e `price_bands()` (faixa fora da qual o preço só sai conferido). Fase 6: confere o resto de `[catalog]` e `[[comparison_types]]`; `code_rules_for()` (tudo o que o conferidor lê da categoria), `family_classes()`, `comparison_types()`, `blocked_codes()` | todas | fica |
| `scope_rules.py` (fase 3) | regras puras do escopo: os valores (`SCOPES`), a ordem da decisão (`ScopeRules.rule` e `decide`), o que cada natureza de categoria aceita (`accepts`, e `accepted_sql` para o banco), os campos como palavras para o modelo (`meta_tokens`) | 3 | fica; categoria nova só mexe nos arquivos TOML |
| `scope_classifier.py` (fase 3) | modelo de escopo: treino com `scope_labels` (`train_scope`), escolha do limiar por categoria (`choose_threshold`), a decisão em lote (`scopes_for`), a medida (`scope_report`, `cascade`), gravar e carregar de `models/` | 3 e `treinar-escopo` | fica; a fase 7 acrescenta rótulos da categoria nova |
| `migrations.py` | descobre e aplica `migrations/NNN_*.sql`; `init_database` é o que o `init-db` chama | — | fica (fase 0) |
| `triage.py`, `triage_rules.py` | triagem da capa pelo Jev (fase 3 antiga) | nenhuma | sai do caminho principal; `GRUPOS` já vem do TOML |
| `decisions.py` | cliente do endpoint de decisões (Jev) | `categoria rotular` | fica |
| `item_rules.py` | perguntas ao Jev, `rule_category`, normalização; `CATEGORIAS`, `SIEVE_PATTERN` e `CATEGORY_RULES` vêm do TOML. Fase 3: `excluded` (exclusão por texto da categoria) e `forces_interest` (interesse por texto) | 3 e `categoria` | fica |
| `item_labeling.py` | `ItemLabeler`: semear e rotular descrições | `categoria rotular` | fica |
| `item_classifier.py` | TF-IDF + regressão logística; `decide_prediction` aplica a regra de categoria pequena e, desde a fase 3, a exclusão e o interesse por texto; `predict` grava também o escopo; `prediction_id` é o identificador da previsão (modelo de categorias + modelo de escopo + regras); `train_scope` | 3 | fica |
| `file_rules.py`, `files.py` | quais arquivos ler (cascata), download, extração avulsa e em lote. Fase 4: em `file_rules`, o pedido novo (`PROMPT_VERSION` 2, com `tipo`), o caminho de cada arquivo (`next_route`, `Route`), os blocos de páginas, `merge_extractions` e `skip_contract`; em `files`, `ItemExtractor` monta os pedidos pelo caminho (`_prepare`, `_payloads`), junta os blocos na volta (`_with_results`) e `ExtractionChecker` passa o conferidor | 5 | fica |
| `extraction_rules.py` (fase 4) | regras puras do conferidor da leitura: marcas de linha (`line_flags`), conferência do documento (`document_checks`), quando reler (`reread_reason`), o que o casamento pula (`ignored_indexes`) | 5 e 6 | fica; a fase 5 lê as marcas no `price_check` |
| `pdf_tools.py` (fase 4) | poppler por subprocesso (`Poppler`: páginas, dividir, juntar, texto), texto de DOCX, PDF de dentro de ZIP | 5 | fica |
| `gemini.py` | cliente do Gemini (PDF → JSON, lote). Fase 4: `read_text` (pedido só de texto, avulso) | 5, 6, 7 | fica |
| `match_rules.py` | regras puras do casamento (`match_compra`). Fase 4: `Document.ignored`, as linhas que o conferidor mandou pular. Fase 5: `grade` (confere preço e quantidade de cada ligação, dá a confiança e rebaixa a que não tem base, com o motivo), `confidence`, `describes` (o contrato descreve o item?), `twins` e `_share_twins` (itens gêmeos dividem a linha), `one_line_one_item` | 6 | fica |
| `price_rules.py` (fase 5) | regras puras da conferência de preço: `check_price` (igual, total como unitário, mensal × N, vírgula deslocada, diverge, sem preço no PDF) e `quantity_check` | 6 e 8 | fica |
| `attribute_rules.py` (fase 5) | regras puras dos atributos que têm de bater entre o PNCP e a linha do PDF: o que cada texto afirma (`EXTRACTORS`: calibre, agente, ativo ou inerte, capacidade, lugares) e `conflicts` | 6 | fica; a fase 6 acrescenta os atributos do conferidor de código |
| `code_rules.py` (fase 6) | regras puras do código do catálogo: o que um texto afirma (`ATTRIBUTES`), os campos do item do catálogo (`item_fields`, `item_claims`, `item_minimums`, `fixed_old_year`, `is_generic`), o conferidor (`clashes`, `check_code`), o tipo de comparação (`ComparisonType`, `comparison_type`, `types_agree`), a família já lida e a escolha (`Family.choose` → `CodeChoice`) e a trava da enriquecida (`invented`) | 8 | fica; a escolha por modelo (proposta) passa pelo mesmo conferidor |
| `code_prompt.py` (fase 6) | escolha do código por modelo, partes sem rede: catálogo compacto da família (`catalog_text`), pedido com várias descrições (`build_prompt`), leitura da resposta (`parse_answer`). Hoje só a medição (`avulsos/fase6/mede_modelo.py`) o usa | 7 (proposto) | vira a fila paga da `codificar` se a medição aprovar |
| `matching.py`, `match_prompt.py` | `ItemMatcher` (regras), `ModelMatcher` (modelo de texto em lote). Fase 5: `match_prompt.can_confirm` (só vai ao modelo o preço que algum documento pode confirmar), a resposta passa por `grade` e por `one_line_one_item`, e `ModelMatcher._submit` grava o preço pulado e reaproveita a parte do pedido com erro | 6 | ficam |
| `catalog.py`, `catalog_rules.py` | carga do CATMAT/CATSER, vetores, escolha de classe e item | 7 | base da etapa 7; a escolha de item é refeita (fase 6) |
| `plaseg_export.py` | formatos do arquivo, escolha do documento (`_best`), descrição específica; o export antigo (`export`, comando `exportar-plaseg`); desde a fase 1, `export_file_row` e `write_export` (despejo de `export_rows`) | 8 e `exportar` | fica |
| `stages/` (fase 1) | uma etapa por arquivo (`capas`, `itens`, `classificar`, `precos`, `pdfs`, `casar`, `codificar`, `publicar`), finas; `base.py` tem `Stage`, `Scope`, `Budget`, `StageResult`, `Targets`; `__init__.py` tem a ordem e o `run_pipeline`. Fase 2: `capas.py` passou a ser a coleta incremental e `itens.py` reabre o item que mudou | todas | cada fase mexe na etapa dela |
| `publish_rules.py` (fase 1) | regras puras de `codificar` e `publicar`: item-alvo, chave do pacote, decisão automática, destino do preço (`decide`), linha de exportação, filtro de preço. É onde moram os remendos da seção 4. Fase 3: `scope_gate` e `in_scope` (a porta de escopo, que só **lê** o que a etapa 3 gravou); as regras de unidade e de piso saíram daqui. Fase 5: `best_link` e `ranked_links` (escolha do documento por critério escrito), `resolve` com a decisão herdada de outro documento do mesmo preço, `_weak` (motivo da ligação fraca), `_monthly`, `_outside_band`, `_warnings` e o corte de não vencedor. Fase 6: `_checked_code` (o código que contradiz a descrição cai para o genérico do tipo; tipo de comparação), `_locked_enriched`, `one_code_per_description`, a marca da linha do PDF | 7 e 8 | a escolha do código por modelo ainda é proposta |
| `publish.py` (fase 1) | lê do banco os preços-alvo (`load_targets`) e o contexto de `decide` (`load_context`); desde a fase 6, a família de cada categoria no catálogo (`load_families`) | 5 a 8, `medir` | fica |
| `stage_db.py` (fase 1) | `StageRepository` = `DetailRepository` + consultas das etapas, do `status` e do `exportar`; grava `price_status` e `export_rows` pela diferença | todas | consultas novas do pipeline entram aqui |
| `measure.py` (fase 1) | `medir`: taxas da auditoria B (com peso), os casos da seção 4 do `GABARITO.md`, pontos de partida e metas. Fase 8: `final_check` (tabela "Conferência final": taxas de B sobre as linhas novas de `B2` e as medidas de `A2`) e `still_to_check` (linhas de B mudadas ainda sem veredito novo). Fase 2: `collection_report` (a tabela "Coleta" do `medir`). Fase 3: `scope_measures` e `scope_outcomes` (a tabela "Escopo"). Fase 4: `extraction_measures`. Fase 5: `match_measures` (a tabela "Casamento e preço") e as linhas certas que saíram com e sem peso. Fase 6: `code_measures` (a tabela "Código do catálogo e descrição") e, em `b_report`, a linha que só mudou de código (`code_changed`) | `medir` | cada fase acrescenta a medida dela |
| `db.py` | engine, upsert em lote, `sync_categories`, `DetailRepository` (100 funções; a fase 1 só acrescentou `files_to_read_by_compra`). Fase 2: as funções da coleta incremental, soltas, ao lado das do controle da varredura (`load_delta_days`, `stored_capas`, `derivation_keys`, `mark_capas_changed`, `seed_compras`, `reopen_compras`) | todas | fica |
| `models.py` | ORM das tabelas (fase 0: `CategoryRow`, `PackageReview`, `AuditVerdict`, `SchemaMigration`; fase 1: `PriceStatus`, `ExportRow`, `DescriptionDecision`; fase 3: `ScopeLabel` e as colunas `Item.predicted_scope` e `scope_source`; fase 4: `FileExtraction.checks`; fase 5: as cinco colunas de conferência de `ItemMatch` e `MATCH_REQUEST_SKIPPED`) | todas | fica |
| `memory.py` | `malloc_trim` para a TV box | 1 | fica |

`catalog_openrouter.py` e `openrouter.py` (temporários de 28/11) saíram de `src/` na fase 1:
estão em `avulsos/temporarios_openrouter/`, como registro.

Na raiz, desde a fase 0: `categories/` (um TOML por categoria, `outros.toml`,
`_cover_groups.toml` e, desde a fase 3, `_scope.toml`), `migrations/` (001 a 019) e
`avulsos/` (o pontual, com LEIAME). A pasta `scripts/` ficou vazia na fase 1.

### 2. Tabelas (linhas em 2026-12-06, depois da recuperação do atraso)

| Tabela | Linhas | Etapa que grava |
|---|---|---|
| `atas`, `contratos`, `compras` | 561 mil, 2,34 milhões, 843 mil | 1 |
| `collection_days`, `collection_day_progress`, `collection_runs` | controle da coleta; `collection_runs` 313 | 1 e registro de rodada (`etapa:<nome>` desde a fase 1) |
| `itens` | 10,9 milhões (`predicted_*` da etapa 3, com `predicted_scope` e `scope_source` desde a fase 3) | 2 e 3 |
| `item_labels` | 110 mil rótulos do Jev | `categoria rotular` |
| `itens_resultados` | 157 mil (`is_valid`, `is_winner`) | 4 |
| `arquivos` | 347 mil links | 4 |
| `file_extractions` | 29.441 (`items` json: `n, lote, desc, marca, un, qtd, vu, vt, forn`; desde a fase 4, `checks` com o caminho do envio e o resultado do conferidor, e `lines_changed_at`) | 5 |
| `item_matches`, `item_match_status`, `item_match_requests` | 63.919, 34.396, 1.580 (desde a fase 5, `item_matches` leva `confidence`, `price_check`, `quantity_check`, `weak_reason` e `pdf_unit_price`, e `item_match_requests` tem o registro `pulado`) | 6 |
| `catalog_items`, `catalog_classes` | 251 mil, 15.265 (`category` em 122 classes) | carga do catálogo |
| `item_catalog_matches` | 26.141 | 7 (etapa automática antiga) |
| `package_reviews` | 15.471 | subagentes, 29/11 |
| `settings` | 4 (`item_interest_threshold` = 0,5; `budget_usd_day` = 5; `budget_usd_month` = 20; `capas_rescan_days` = 2) | — |
| `description_decisions` | 20.520 (15.471 `package_reviews`, as demais `catalogo_automatico`) | 7 e `carrega_decisoes.py` (fase 1) |
| `scope_labels` | 20.596 (treino 16.784, teste 3.812; viatura 19.617, arma não letal 978) | `avulsos/fase3/carrega_rotulos_escopo.py` (fase 3) |
| `price_status` | uma linha por preço-alvo (34 mil em 2026-12-07); a contagem por estado sai do `status` | 8 (fase 1) |
| `export_rows` | as linhas publicadas (o `medir` imprime quantas) | 8 (fase 1) |
| `categories` | 15 (3 `ativa`, 12 `treinada`); desde a fase 7, `progress` (o que cada passo fechou) | migração 014, `init-db` (fase 0) e o comando `categoria` (fase 7) |
| `audit_verdicts` | 905 (B 817, A 48, C 40) | `avulsos/auditoria/carrega_vereditos.py` (fase 0) |
| `schema_migrations` | 18 (13 `base`, 5 `aplicada`) | `init-db` |

A tabela `tmp_pred_before_20261205` (previsões de antes da rodada da câmera corporal) não
existe mais: já não estava no banco no começo da fase 0. `avulsos/auditoria/build.py` a
consulta e não roda sem ela.

`item_match_status.status`: `casado` 23.760, `fraco` 4.987, `pendente` 3.804, `sem_par`
1.645 (o "não consta" do modelo), `grupo` 200 (a fase 1 casou pelas regras as 866 compras
que entraram no recorte depois da previsão de 05/12). `item_matches.method`: os de regra
(`fornecedor+preco+numero`, `+descricao`, `+quantidade`, `+item_unico`, `+grupo`,
`fornecedor+numero`, `fornecedor+lote`, `preco+numero`, `preco+descricao`,
`fornecedor+preco:sem_sinal` e, desde a fase 5, `fornecedor+preco+gemeos`), os de capa (`contrato:fornecedor`, `contrato:soma`,
`contrato:parcial`, `contrato:total_item`) e os do modelo (`modelo:alta|media|baixa`, com
sufixo `+preco` ou `+descricao`).

### 3. Fora de `src/`

| Onde | O que é | Destino |
|---|---|---|
| `avulsos/fatias/` | `fatia_viatura_nao_letal.py`, `fatia_camera_corporal.py`: montavam a lista de compras e chamavam as etapas com `compra_keys` | substituídos pela categoria ativa (fase 1) e pelo passo `piloto` (fase 7); registro |
| `avulsos/pilotos/`, `avulsos/utilitarios/` | `piloto_*.py`; `copiar_banco.py`, `patch_ni_fornecedor.py`, `memprobe.py`, `baixar_itens.py` (era `scripts/`; virou a etapa `itens`) | ficam como registro |
| `avulsos/pacote_2026-11-29/` | os scripts do pacote de 29/11: `prepara.py`, `retrabalho_prepara.py`, `passo1_lotes.py`, `decisoes.py`, `monta_pacote.py`, `entrega.py`, `confere_*.py`; e `carrega_decisoes.py` (fase 1: `package_reviews` + enriquecida do passo 3 → `description_decisions`) | registro; os remendos da seção 4 saíram daqui para `publish_rules.py` |
| `avulsos/fase1/confere_entrega.py` | compara `export_rows` com a entrega de 29/11 e grava `data/export/fase1/diferencas.csv` | registro da meta da fase 1 |
| `avulsos/temporarios_openrouter/` | `catalog_openrouter.py`, `openrouter.py` (eram de `src/`) | registro |
| `data/export/pacote_dados/` | os **dados** do pacote: lotes e decisões em CSV, catálogos compactos | ficam; os catálogos compactos são reaproveitados na fase 6 |
| `data/export/entrega/` | o arquivo entregue (9.091 linhas) | fica; é a referência da meta da fase 1. Cópia de segurança em `data/export/entrega_referencia_2026-11-29/` |
| `data/export/itens_plaseg.xlsx` e `.csv` | o que o `exportar` grava (despejo de `export_rows`) | regravado a cada `exportar` |
| `avulsos/auditoria/` | scripts da auditoria de 05/12 e `carrega_vereditos.py` | ficam como registro |
| `data/export/auditoria_2026-12-05/` | os **dados** da auditoria: lotes, instruções, vereditos `out_*.csv`, `*_keymap.pkl`, `scripts/rows.pkl` | ficam; os vereditos já estão em `audit_verdicts` |
| `migrations/` | 001 a 013 (os antigos `docs/MIGRACAO_*.sql`, sem alteração de conteúdo), 014 (estado inicial das categorias), 015 (fase 2: `capa_changed_at` em `atas` e `contratos`), 016 (fase 3: `predicted_scope` e `scope_source` em `itens`, tabela `scope_labels`), 017 (fase 4: `checks` e `lines_changed_at` em `file_extractions`) e 018 (fase 5: conferência de preço e confiança em `item_matches`) | aplicadas pelo `init-db` |
| `avulsos/fase3/` | `carrega_rotulos_escopo.py` (decisões → `scope_labels`), `despeja_rotulos.py`, `explora_regras.py` e `lista_rotulos.py` (medir regra candidata só no treino), `treina_offline.py` (ensaio do treino em arquivo, com a lista de erros do teste), `simula.py` (efeito do escopo nas linhas publicadas e na auditoria B, antes de regravar o banco), `explora_objeto.py` e `passam_no_treino.py` (regra do objeto da compra e exclusão, medidas no treino), `amostra_conferencia.py` e `confere_respostas.py` (conferência em lote por subagentes Sonnet, de todas as categorias), `amostra_classes.py` e `confere_classes.py` (o mesmo para o que segue em frente nas classes fora de viatura; `--regras` testa regra nova antes de reaplicar no banco), `recupera_amostra.py` (refaz chave e lotes a partir dos registros dos subagentes), consultas `.sql` | registro; `simula.py` é o que se roda antes de mudar regra de escopo |
| `data/export/fase3/` | `rotulos.jsonl` (os rótulos com os campos do item), `erros_teste.txt`, `simulacao.json`, os registros da aplicação (`aplica*_*.log`, `medir_depois*.log`), `conferencia/` (lotes, chave, instruções e respostas dos subagentes de 2026-12-07; `piloto/` é o primeiro lote, antes de amarrar a regra do objeto ao bem), `conferencia_classes/` e `conferencia_classes2/` (as duas amostras das outras classes, com `erros.txt`) | ficam |
| `avulsos/fase4/` | `recolhe.py` (recolhe lote já pago, sem enviar), `confere.py` (passa o conferidor), `plano_envio.py` (o que a etapa `pdfs` enviaria e quanto custa, sem enviar; `--montar` abre os arquivos), `amostra_marcas.py` (linhas marcadas, por marca), `teste_pequeno.py` (entrega 7: blocos em 3 PDFs longos e releitura dos documentos de A com erro; pago, só com `--rodar`), `sorteia_a2.py` (os 40 PDFs longos da fase 8), `explora.py` e consultas `.sql` | registro; `plano_envio.py` é o que se roda antes de liberar o teto |
| `data/export/fase4/` | `medir_*.log`, `teste_pequeno.json`, `a2_lista.csv` (os 40 PDFs longos para a auditoria `A2` da fase 8) | ficam |
| `avulsos/fase5/` | `ensaio.py` (roda a parte sem custo da `casar` e a `publicar` numa transação, mede e desfaz; `--base` com as regras antigas; `--gravar` confirma), `despeja_b.py` (linhas de B e C com os dois lados do casamento, em `data/export/fase5/`), `estuda_b.py`, `estuda_atributos.py`, `estuda_sinais.py`, `estuda_sem_fornecedor.py`, `ve.py`, `ve_c.py` e `sobra.py` (regra candidata contra o veredito da auditoria, sem banco), `tres_sinais.py` (preços não casados com fornecedor, preço e descrição batendo), consultas `.sql` | registro; `ensaio.py` é o que se roda antes de mudar regra de casamento ou de preço |
| `data/export/fase5/` | `b_linhas.jsonl` e `c_linhas.jsonl`, os registros dos ensaios (`ensaio_base.log`, `ensaio_novo.log`, `ensaio_novo_b_que_sairam.txt`, `ensaio_novo_chaves.json`), `medir_*.log`, `tres_sinais_*.log` | ficam |
| `avulsos/fase6/` | `despeja.py` (linhas publicadas, linhas de B e a família do catálogo, em `data/export/fase6/`), `calibra.py` (o conferidor contra o veredito `codigo` de B; `perdidas` e `acusadas` listam os casos), `calibra_enriquecida.py` (a trava contra o veredito `enriquecida`), `escolhe.py` (o que `Family.choose` faz com cada linha, sem banco), `ensaio.py` (o que a `publicar` gravaria, sem gravar; `--base` desliga a fase 6) | registro; `calibra.py` e `ensaio.py` são o que se roda antes de mudar atributo ou tipo |
| `data/export/fase6/` | `linhas.jsonl`, `b.jsonl`, `catalogo.jsonl`, `ensaio_base.log`, `ensaio_novo.log`, `medir_antes.log`, `medir_depois.log`, `aplica_publicar.log` | ficam |
| `avulsos/fase7/` | `retrato.py` (categorias, previsão, rótulos e linhas por categoria, antes de mexer), `mede_previsao_curta.py` (entrega 3: o modelo de antes da câmera corporal contra o de depois, numa amostra do banco; só leitura) | registro |
| `data/export/fase7/` | `retrato_antes.json`, `previsao_curta.log` | ficam |
| `avulsos/fase8/` | Conferência final. Lotes para subagente: `lote_piloto.py` (piloto de categoria, com a linha do PDF), `lote_a2.py` (PDFs; `pdftotext` marca as páginas com valores), `lote_fora.py` (preços de fora), `lote_b2.py` (B2). Carga e conta: `junta_vereditos.py` (vereditos do piloto na planilha `linhas_conferencia_ajudante.csv`), `carrega_a2.py`, `carrega_b2.py`, `conta_fora.py`, `compara_a_a2.py`, `releitura.py`. Ensaios ao vivo: `rodadas.py`, `progresso_capas.py`, `enviados_desde.py`, `foto_enviados.py` (retomada sem reenvio), `foto_resultado.py` (rodada repetida: contagem, `updated_at` e md5). Medições: `tamanho_categorias.py`, `mede_atas_30d.py` (cópia da fase 2), `valor_minusculo.py` e `_raw.py`, `virgula.py`, `csv_classes.py`. Correções (2026-12-09): `reprocessa_expoente.py`, `lanca_rodada_645.py`, `invalida_regra.py` (refaz a previsão das compras de categoria por regra), `refaz_virgula.py` e `refaz_lotes.py` (refazem o casamento sem custo), `efeito_exclusoes.py` e `_2.py`, `caso_fora.py`, `itens_doc.py`, `fornecedor_ausente.py`, `nao_casou_numero_preco.py`, `fora_outra_familia.py`; `lote_b3.py` e `carrega_b3.py` (B3: linhas que uma correção mudou, por `export_rows.run_id`). Sessão 3: `custo_releitura.py`, `custo_rodada_completa.py` (custo do que falta), `releitura_teste.py` (releitura de uma amostra só com os documentos dela: escolher, enviar, coletar, comparar), `restaura_leitura.py`, `compara_linhas.py`, `olha_saidas.py`, `codigo_contraditorio.py`, `genericos_familia.py`, `efeito_conferidor.py` (regra nova × antiga do conferidor de código nas linhas publicadas), `olha_alcance.py`, `conta_genericos.py`; vestuário: `vestuario_classes.py`, `vestuario_decisoes.py`, `vestuario_conta.py`, `vestuario_apaga_decisoes.py`, `exclusao_na_linha_pdf.py` (linhas publicadas de decisão automática cuja linha do PDF cai na exclusão), `vestuario_apaga_excluidas.py`, `vestuario_por_que_ficou.py`, `vestuario_chave_da_linha.py` (chave e decisão que uma linha do piloto usa), `retidos_linha_excluida.py` (preços retidos pela linha do PDF na exclusão); fornecedor trocado: `fornecedor_trocado.py` (os casos de mesmo número e preço com outro fornecedor), `refaz_fornecedor_outro.py` (refaz as regras sem custo), `marca_pulados_casar.py` (parte sem custo da etapa com modelo: devolve o "pulado" que refazer regras apaga), `olha_fornecedor_outro.py`, `mudou_na_ultima_publicacao.py` | registro; `foto_resultado.py`, `lote_b3.py` e `carrega_b3.py` servem para a próxima conferência de linhas mudadas |
| `data/export/fase8/` | `medir_antes.log`, `medir_depois.log`, `rodada_<n>.log`, `piloto_<cat>_<n>.log`, `catalogo_<cat>.log`, `conferencia/` (instr_P.md, lotes e vereditos dos pilotos), `a2/` (instr_A2.md, lotes, `out_A2-*`), `fora/` (instr_F.md, `vereditos.csv`), `b2/` (instr_B2.md, lotes, `out_B2-*`), `b3/` (lote e `out_B3-01.csv`, julgado com instr_B2.md), `atas30/` | ficam |
| `data/export/categorias/<nome>/` | o que os passos do comando `categoria` gravam: exemplos da peneira, rótulos para ler, exemplos do treino, funil e linhas do piloto | ficam; `linhas_conferencia.csv` preenchido é o que `piloto --ler` carrega |
| `avulsos/fase2/` | medições que decidiram a coleta incremental (`sonda_api.py`, `mede_atas.py`, `confere_igual.py`, consultas) | registro; `mede_atas.py` é o que a fase 8 repete em 30 dias |
| `data/export/fase2/` | as páginas baixadas pela medição e o resultado (`medicao_atas.json`) | ficam |
| `categories/` | definição de cada categoria | fonte única; ver `CONTRATOS.md`, seção 7 |
| `docs/catalogo_classes_categorias.csv` | as 122 classes com categoria, com o nome de cada classe | registro de 29/11; a fonte é `[catalog].classes` dos TOML (um teste exige que batam) |
| `models/` | classificador de categorias (`item_classifier.*`), modelo de escopo (`scope_classifier.*`, fase 3) e cópias anteriores (`backup-<model_id>`) | fica (fora do git) |

### 4. Remendos de 29/11 que precisam virar regra

Nasceram em `avulsos/pacote_2026-11-29/`. A fase 1 os trouxe para dentro como estavam
(coluna "Onde está hoje"; tudo em `publish_rules.py`, salvo indicação, com teste em
`tests/test_publish_rules.py`); as fases 3 a 6 os substituem. Para as descrições que o
pacote decidiu, o resultado de cada remendo já está gravado na decisão
(`description_decisions`, `decided_by = package_reviews`) e não é recalculado.

| Remendo | Onde nasceu | Onde está hoje (fase 1) | Vira | Fase |
|---|---|---|---|---|
| Descartar sem revisão o preço cuja classe (etapa de catálogo) é de serviço: 5.267 | `prepara.py` | `automatic_decision`: decisão `fora` gravada, motivo `fora_escopo:seguro\|locacao\|servico` | escopo na etapa 3 | 3 |
| Fora se preço abaixo de R$ 5 mil | `passo1_lotes.py` (decidido por regra antes de ir ao subagente; `source = regra`) | **feito na fase 3**: `scope.min_estimated_price` de `viatura.toml`; pelo preço estimado na etapa 3 (`regra:piso_preco`) e pelo homologado na porta da etapa 4 (`publish_rules.scope_gate`) | — | 3 |
| Fora se unidade de locação (mês, hora, km) | idem | **feito na fase 3**: `[units]` de `_scope.toml`, etapa 3 (`regra:unidade`); o item fica marcado `locacao` | — | 3 |
| Fora por tipo que o piloto escreveu (trator, retroescavadeira...) | `decisoes.py` | **feito na fase 3**: `[exclusion]` de `viatura.toml` e de `arma_nao_letal.toml` (o item vai para `outros`); para as decisões gravadas, `scope_reason` continua pondo o texto na gaveta `fora_escopo:<tipo>` | — | 3 |
| Sai o preço sem arquivo de ata ou contrato | `monta_pacote.py` | `decide`: motivo `sem_arquivo` | feito | 1 |
| Recorte da fatia: taser pelo nome e munição não letal classificada como `municao` | `fatia_viatura_nao_letal.py`, `prepara.py` | `target_category`, lendo `[target]` de `arma_nao_letal.toml`; por item. Fase 3: `interest_pattern` e `from_categories` de `arma_fogo` e `outros` (lançador de 40 mm, projétil de borracha). Continua sendo regra de texto: virar classificação pede rótulo novo | categoria nova ou retreino | 7 |
| Link do contrato casado só pela capa = arquivo principal dele | `monta_pacote.py` (`cover_link`) | `Context.cover_link` (`stage_db.publish_inputs`). **Fase 5**: o casamento pela capa só vale quando o objeto ou a lista do contrato descrevem o item (`match_rules.describes`); senão o preço fica retido com `documento_nao_descreve_item` (pergunta 2 do painel, padrão) | — | 5 |
| Um documento por preço, por ordem fixa | `plaseg_export._best` | **feito na fase 5**: `publish_rules.best_link` (confiança, preço conferido e, como desempate, a ordem antiga). O `_best` ficou só no export antigo (`exportar-plaseg`) | — | 5 |
| Decisão do retrabalho substitui a da descrição antiga | `monta_pacote.py` (linhas 47 em diante) | `package_keys` (chave `rework` antes da `base`) e `resolve` | uma decisão por `description_key` | 6 |
| Enriquecida do passo 3 substitui a dos passos 2 e 2rw | `monta_pacote.py` (linha 179 em diante) | `carrega_decisoes.py` grava a do passo 3 na decisão (`enrichment_key`) | uma enriquecida por decisão | 6 |
| Filtro de preço: fora se 20 vezes acima ou abaixo da mediana da classe, em classe com 5 preços ou mais | `monta_pacote.py` (`PRICE_FACTOR`, `MIN_CLASS`) | `price_band_removals`: motivo `preco_fora_da_faixa`. **Fase 5**: a conferência contra o PDF entrou ao lado dele (`price_check` em toda ligação; faixa da categoria em `[matching]`); a mediana da classe continua | faixa por tipo de comparação | 6 |
| Descrição específica = "PDF, senão PNCP" | `plaseg_export.specific_description` | a mesma função, chamada por `package_keys` | escolha entre as duas | 6 |
| Código do pacote com atributo que contradiz a descrição (19% das linhas) | CSVs `decisoes_*` → `package_reviews` | **feito na fase 6, em parte**: a decisão continua gravada como estava e a `publicar` troca o código pelo genérico do tipo (`publish_rules._checked_code`) | código novo escolhido por modelo | 6 |
| Código e escopo decididos por subagente numa conversa | CSVs `decisoes_*`, `enriquecida_*` → `package_reviews` | `description_decisions` (`decided_by = package_reviews`); descrição nova entra pela etapa automática, com confiança `baixa` | etapa 7 | 6 |

### 5. Armadilhas conhecidas

- Compra com milhares de itens estoura os 65.535 parâmetros do Postgres: use
  `db.upsert`, que grava em lotes.
- `pg_dump` dentro do Bash do Claude já perdeu permissão no disco externo; pelo PowerShell
  funciona.
- A API do PNCP não devolve CATMAT nos itens.
- Leitura de PDF com páginas falha sem o poppler (`pdftoppm`); subagente lê só o começo de
  arquivo grande se não for instruído a ler em partes.
- Resposta do Gemini cortada no teto de tokens é paga. Desde a fase 4 ela não é mais
  repetida com teto maior (as três tentativas de um documento chegaram a custar US$ 0,08
  cada, sem resultado): vai direto em blocos de 5 páginas (`file_rules.next_route`).
- "Recitation" do Gemini repete nas novas tentativas: por isso a fase 4 manda o texto do
  PDF, uma vez. PDF só de imagem não tem texto e fica ilegível (`sem_texto`).
- Dividir PDF em páginas (`pdfseparate`) não serve para o arquivo grande: num contrato de
  22 MB e 116 páginas, cada página separada saiu com 22 MB (as páginas compartilham os
  recursos) e a divisão levou minutos e 2,5 GB de disco temporário. O arquivo acima de
  18 MB vai inteiro pela Files API (`pdf:arquivo`), e o envio em blocos recusa o PDF de
  páginas pesadas antes de separar (`paginas_com_recurso_compartilhado`).
- Leitura em blocos sem página repetida perde item: a linha de tabela atravessa a quebra
  (descrição numa página, número e preço na outra). E bloco sem contexto lê como item a
  especificação de anexo, sem preço. As duas coisas foram medidas e corrigidas em
  2026-12-07 (`page_blocks` com uma página repetida; pedido do bloco; marca `sem_valor`).
  Ao mexer no pedido do bloco, repita `avulsos/fase4/teste_pequeno.py --rodar --so-longos`.
- O mesmo lote vem escrito de formas diferentes em blocos vizinhos ("LOTE 01: VEÍCULOS
  LEVES" e "01"): compare pelo número (`file_rules.lot_key`).
- O PNCP serve alguns PDFs em base64 (o arquivo começa por `JVBERi0`): o Gemini responde
  "invalid argument". `file_rules.pdf_bytes` decodifica antes de enviar.
- O custo estimado no envio de um lote pode ficar bem abaixo do real: os lotes de 05/12
  foram estimados em US$ 2,41 e custaram US$ 5,52, por causa dos documentos longos
  repetidos com teto maior. Desde a fase 4 o envio pesa o caminho (`stages/pdfs.ROUTE_WEIGHT`).
- Script que abre muitos PDFs com o poppler: rode com `python -u` e a saída num arquivo.
  Com a saída num `| Select-Object -Last`, nada aparece até o fim e não dá para ver onde
  travou.
- `prever-itens` e a etapa `classificar` refazem o banco inteiro quando o identificador da
  previsão muda. Desde a fase 3 ele muda também quando se treina o escopo ou se edita
  qualquer regra de escopo, de exclusão ou de interesse por texto nos arquivos de
  categoria (`ItemClassifier.prediction_id`). Antes de editar regra, rode
  `avulsos/fase3/simula.py` (só leitura) e veja o efeito nas linhas publicadas.
- Regra nova de classe: testar com `amostra_classes.py --regras` (sorteia o que sairia
  e o que ficaria, com as regras do disco) e subagentes, antes de reaplicar no banco
  (1 h 10). Começo de descrição engana: "Processador Intel i7..." abre a descrição de um
  notebook, e "(drone)" entre parênteses aparece no nome do próprio drone.
- O cartucho de dardos do dispositivo elétrico está em `municao` de propósito: é alvo
  de `arma_nao_letal` (`[target.from_categories]`). Não marcar como peça.
- O objeto da compra engana quando não fala do bem do item: "calça tática" em compra de
  "locação de imóvel", "munição" em "locação de estande". Por isso a regra de locação
  pelo objeto exige o nome do bem da categoria (`scope.object_nouns`). A fórmula de
  abertura do objeto (`scope_rules._OBJECT_LEADING`) é frágil: ao mexer nela, conferir
  com os testes e com `avulsos/fase3/explora_objeto.py`.
- Os rótulos de escopo (`scope_labels`) nasceram de `price_status` ligado às decisões. Não
  dá para refazer a carga depois que a `publicar` rodou com o escopo ligado: a tabela é a
  fonte, e está no backup do banco.
- Rótulo `aquisicao` de `scope_labels` tem ruído: o revisor de 29/11 viu a descrição e
  disse "veículo" para locação mensal e seguro (o filtro de preço os tirou da entrega).
  Os que dá para reconhecer estão como `duvidoso`. Ao ler "compra derrubada" no teste,
  confira o objeto da compra antes de concluir que a regra errou.
- Regra de escopo pela unidade "serviço" e exclusão pelo objeto da compra foram tentadas
  e retiradas (derrubavam ônibus com a unidade preenchida errado e bastão em compra que
  também tinha airsoft). O modelo de escopo com classe própria para "outro bem" também
  (derrubava "carro elétrico" e "caminhão pipa").
- Script passado ao Bash do Claude por heredoc perde barra invertida também dentro de
  texto Python (`\y`, `\b`, `\s`): edição de arquivo com regex se faz com a ferramenta de
  arquivo.
- Arquivo SQL inteiro pelo SQLAlchemy (`exec_driver_sql`) falha no primeiro `%`: o psycopg
  o lê como marcador. `migrations.py` usa o cursor do psycopg direto, sem parâmetros.
- Qualquer comando da CLI chama o `create_all` e cria tabela nova vazia. Por isso "tabela
  existe" não prova nada sobre o estado do banco (ver a regra de `schema_migrations`).
- O poppler foi instalado pelo winget (26.09.0); terminal aberto antes da instalação não
  enxerga o `pdftoppm` até ser reaberto.
- O casamento por regras é refeito para a compra inteira quando ela ganha um preço novo, e
  a linha do PDF de um preço já casado pode mudar (visto na fase 1: 1 linha da entrega
  trocou de "caminhão tanque" para "caminhão basculante" depois que a compra ganhou dois
  preços). A chave da decisão depende da linha do PDF, então a decisão do pacote deixa de
  valer para esse preço.
- `python - <<EOF` e scripts passados por heredoc no Bash do Claude perdem uma barra
  invertida de cada par: arquivo com regex se escreve com a ferramenta de arquivo.
- O `status` recalcula o que falta em cada etapa e leva cerca de 1 minuto (o `publicar`
  refaz a decisão dos 30 mil preços para dizer quantas linhas mudariam).
- A API de consulta leva cerca de 15 segundos por página de 500 registros (medido em
  2026-12-05, nas buscas por atualização e por vigência). Chamadas em paralelo ajudam; o
  coletor paraleliza por dia (`PNCP_LIST_CONCURRENCY`), não por página.
- Na coleta incremental o primeiro dia buscado define de onde ela parte nas rodadas
  seguintes (junto com a referência da última varredura completa). Não rode a busca por
  atualização de um dia solto, no meio do período, num banco de verdade.
- A página de um dia de atualização anda enquanto é lida (registro alterado de novo sai
  do dia). Por isso a retomada por página só vale no mesmo dia de calendário e cada dia é
  buscado de novo na cauda (`capas_rescan_days`).
- Antes de mudar regra de casamento ou de preço, rode `avulsos/fase5/ensaio.py` (cerca de
  100 s, nada gravado) e leia "Linhas de B que saíram": a regra que parece óbvia derruba
  linha certa. Três armadilhas medidas em 2026-12-08: (1) trocar o documento escolhido
  muda a chave da decisão e o preço volta para a fila do código (por isso `resolve` herda a
  decisão de outro documento do mesmo preço); (2) o contrato junta dois itens gêmeos numa
  linha com a quantidade somada, e "uma linha, um item" sem a exceção dos gêmeos tirava
  linhas certas; (3) "um terço dos termos em comum" falha por arredondamento em
  "Projétil não letal" (1 de 3 = 0,33): no documento sem fornecedor vale também um termo
  do produto em comum.
- No ensaio, as sessões dividem uma conexão e o `commit` só fecha um savepoint
  (`join_transaction_mode="create_savepoint"`). Sem o registro da rodada (o ensaio não o
  grava), as compras com leitura de PDF mais nova que a última rodada de casamento
  continuam aparecendo como pendentes: é esperado.
- O PNCP usa o nome da classe do catálogo como descrição do item ("Granada" para um
  cartucho calibre 12): número, preço e quantidade batem e o texto não. A auditoria julgou
  esses casos ora como certos, ora como errados. O casamento só os recusa quando o
  documento não diz o fornecedor (`sem_fornecedor_nem_descricao`); descrever o produto
  pelo PDF nesses casos é da fase 6.
- Script com `\n` ou regex passado por heredoc ao Bash do Claude: a barra some em alguns
  casos e em outros não. Texto com barra invertida se grava com a ferramenta de arquivo.
- O resultado homologado (passo C) só é buscado para itens de interesse; o documento lista
  todos os itens do fornecedor. Essa assimetria é a origem de casamento errado por
  "preço igual" (ver `OBSTACULOS_CICLO_2026-11-29.md`, seção 1.1).
- Antes de mexer em atributo do conferidor ou em tipo de comparação, rode
  `avulsos/fase6/despeja.py`, `calibra.py` e `ensaio.py` (só leitura). Quatro armadilhas
  medidas em 2026-12-08: (1) escolher por regra "o item sem contradição com mais atributos
  confirmados" dá código absurdo (ambulância → "veículo transporte animal"; híbrido →
  elétrico): código específico novo é do modelo, nunca da regra; (2) "POTÊNCIA: MÍNIMA
  65 CV" no catálogo não contradiz um carro de 75 cv: sem o tratamento de mínimo o
  conferidor acusava o dobro de linhas que a auditoria julgou certas; (3) o padrão do tipo
  precisa do radical inteiro (`caminh(ao|oes)`): `caminh` casava "caminhonete ... caçamba"
  como caminhão basculante; (4) a classe AUTOMÓVEL do catálogo tem picape e SUV ("MODELO:
  PICK-UP"): o tipo do item sai do texto dele, e só depois da classe.
- O texto do item do catálogo traz número sem unidade ("POTÊNCIA: 85", "CILINDRADA: 2,5
  CM3" querendo dizer 2.5 litros): `item_claims` lê o campo pelo nome quando o texto livre
  não acha. "2,800 CM3" é 2.800 cc.
- Rodar a etapa `publicar` com um recorte (`Scope` com `compra_keys`, ou só a categoria
  nova) **apaga** de `export_rows` e de `price_status` tudo o que não está no recorte: a
  gravação é pela diferença contra a tabela inteira. Por isso o `piloto` não chama a
  `publicar`: calcula os destinos em memória (`PublicarStage.outcomes`).
- Uma rodada da `casar` registrada em `collection_runs` vira a "última rodada de
  casamento" (`last_match_start`): rodada de recorte registrada com `stopped` vazio
  esconderia das categorias ativas as leituras de PDF que chegaram antes dela. O piloto
  registra com `stopped = piloto:<categoria>`.
- Arquivo de categoria novo muda a assinatura das regras (`rules_signature` lista toda
  categoria, mesmo sem regra): o próximo `atualizar` refaz a previsão do banco inteiro.
- A proposta de atributos do passo `catalogo` engana fora de viatura e não letal:
  `capacidade` (ml e g do espargidor) lê o peso do drone. Por isso o corte de 30%.
- Rodada paga que cai entre a fila e o envio (chave recusada, rede) deixa a descrição na
  fila do catálogo como `pendente` sem lote: desde 2026-12-08 a `codificar` a reenvia
  (`catalog_unsent`). Lote do Gemini e arquivo enviado ficam presos à chave (ao projeto)
  que os criou: trocar a chave com lote em andamento pode impedir de recolher.
- O classificador de permissões do Claude Code barrou `categoria <nome> treinar` em
  2026-12-08 (o passo pode regravar `itens.predicted_*`): pedir ao Diego antes.
- Editar `[catalog]` ou `[[comparison_types]]` de um arquivo de categoria **não** refaz a
  previsão dos itens (o identificador da previsão só olha escopo, exclusão e interesse);
  conferido em 2026-12-08.

