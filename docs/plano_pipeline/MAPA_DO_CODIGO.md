# Mapa do código

## Resumo para o Diego

Este arquivo diz onde cada parte do sistema mora hoje e para onde vai no pipeline novo.
Serve para uma sessão nova não perder tempo procurando. Também lista os "remendos" feitos
na entrega de 29/11, que precisam virar regra de verdade. Nada aqui pede decisão sua.

## Detalhe (para o agente)

Retrato de 2026-12-05 (commit `51c82bf` mais alterações sem commit). Se o código tiver
mudado, o código vence: corrija este arquivo na seção "Para encerrar" da fase.

### 1. Módulos (`src/pncp_collector/`, 11,7 mil linhas)

| Módulo | O que faz | Etapa nova | Destino |
|---|---|---|---|
| `cli.py` | 18 comandos typer, cerca de 60 opções | todas | encolhe para 5 comandos (fase 1) |
| `config.py` | `Settings` lido do `.env` (prefixo `PNCP_`) | todas | fica |
| `client.py` | HTTP do PNCP: consulta e detalhe, retry, limite de taxa | 1, 2, 4 | fica |
| `pipeline.py` | `Collector`: varredura dia a dia, retomada por dia e página | 1 | fica; ganha a diferença (fase 2). Apesar do nome, **não** é o pipeline novo |
| `filters.py`, `schemas.py`, `ids.py` | filtro local, payload → linha, chaves e URLs | 1, 2, 4 | ficam |
| `detail.py`, `detail_rules.py` | `Detailer`: passos A (arquivos), B (itens), C (resultados), D (status) | 2 e 4 | fica; B vira etapa 2, C+A+D viram etapa 4 |
| `triage.py`, `triage_rules.py` | triagem da capa pelo Jev (fase 3 antiga) | nenhuma | sai do caminho principal; `GRUPOS` passa a vir do TOML |
| `decisions.py` | cliente do endpoint de decisões (Jev) | `categoria rotular` | fica |
| `item_rules.py` | categorias, peneira, regra de categoria pequena, perguntas ao Jev | 3 e `categoria` | dicionários passam a vir do TOML (fase 0) |
| `item_labeling.py` | `ItemLabeler`: semear e rotular descrições | `categoria rotular` | fica |
| `item_classifier.py` | TF-IDF + regressão logística; `decide_prediction` aplica a regra de categoria pequena | 3 | fica; ganha escopo (fase 3) |
| `file_rules.py`, `files.py` | quais arquivos ler (cascata), download, extração avulsa e em lote | 5 | fica; ganha validadores (fase 4) |
| `gemini.py` | cliente do Gemini (PDF → JSON, lote) | 5, 6, 7 | fica |
| `match_rules.py` | regras puras do casamento (`match_compra`) | 6 | fica; fase 5 mexe aqui |
| `matching.py`, `match_prompt.py` | `ItemMatcher` (regras), `ModelMatcher` (modelo de texto em lote) | 6 | ficam |
| `catalog.py`, `catalog_rules.py` | carga do CATMAT/CATSER, vetores, escolha de classe e item | 7 | base da etapa 7; a escolha de item é refeita (fase 6) |
| `catalog_openrouter.py`, `openrouter.py` | TEMPORÁRIOS de 28/11 (Gemini sem crédito) | — | `avulsos/` |
| `plaseg_export.py` | export antigo em arquivo; define as 25 colunas | 8 | vira a etapa `publicar` + `exportar` |
| `db.py` | engine, upsert em lote, `DetailRepository` (99 funções) | todas | fica; consultas novas entram aqui |
| `models.py` | ORM das tabelas | todas | ganha as tabelas de `CONTRATOS.md` |
| `memory.py` | `malloc_trim` para a TV box | 1 | fica |

Pasta nova proposta: `src/pncp_collector/stages/` (uma etapa por arquivo, fina, chamando
as classes acima) e `src/pncp_collector/categories.py` (carga dos TOML).

### 2. Tabelas (linhas em 2026-12-05)

| Tabela | Linhas | Etapa que grava |
|---|---|---|
| `atas`, `contratos`, `compras` | 527 mil, 1,93 milhão, 724 mil | 1 |
| `collection_days`, `collection_day_progress`, `collection_runs` | controle da varredura; `collection_runs` 261 | 1 e registro de rodada |
| `itens` | 9,87 milhões (`predicted_*` da etapa 3) | 2 e 3 |
| `item_labels` | 110 mil rótulos do Jev | `categoria rotular` |
| `itens_resultados` | 139 mil (`is_valid`, `is_winner`) | 4 |
| `arquivos` | 295 mil links | 4 |
| `file_extractions` | 27.645 (`items` json: `n, lote, desc, marca, un, qtd, vu, vt, forn`) | 5 |
| `item_matches`, `item_match_status`, `item_match_requests` | 60.503, 32.115, 1.326 | 6 |
| `catalog_items`, `catalog_classes` | 251 mil, 15.265 (`category` em 122 classes) | carga do catálogo |
| `item_catalog_matches` | 26.103 | 7 (etapa automática antiga) |
| `package_reviews` | 15.471 (sem ORM) | subagentes, 29/11 |
| `settings` | 1 (`item_interest_threshold` = 0,5) | — |
| `tmp_pred_before_20261205` | previsões antes da rodada da câmera corporal | outra sessão; não apagar |

`item_match_status.status`: `casado` 22.879, `fraco` 4.302, `pendente` 3.109, `sem_par`
1.645 (o "não consta" do modelo), `grupo` 180. `item_matches.method`: os de regra
(`fornecedor+preco+numero`, `+descricao`, `+quantidade`, `+item_unico`, `+grupo`,
`fornecedor+numero`, `fornecedor+lote`, `preco+numero`, `preco+descricao`,
`fornecedor+preco:sem_sinal`), os de capa (`contrato:fornecedor`, `contrato:soma`,
`contrato:parcial`, `contrato:total_item`) e os do modelo (`modelo:alta|media|baixa`, com
sufixo `+preco` ou `+descricao`).

### 3. Fora de `src/`

| Onde | O que é | Destino |
|---|---|---|
| `scripts/baixar_itens.py` | passo B para todas as compras (retomável, grava em lotes) | lógica vai para a etapa 2; script para `avulsos/` |
| `scripts/fatia_viatura_nao_letal.py`, `fatia_camera_corporal.py` | montam a lista de compras e chamam as etapas com `compra_keys` | `avulsos/`; substituídos por categoria ativa |
| `scripts/piloto_*.py`, `copiar_banco.py`, `patch_ni_fornecedor.py`, `memprobe.py` | pilotos e utilitários pontuais | `avulsos/` |
| `data/export/pacote_dados/` | o pacote de 29/11: `prepara.py`, `retrabalho_prepara.py`, `decisoes.py`, `monta_pacote.py`, `entrega.py`, `confere_*.py`, lotes e decisões em CSV, catálogos compactos | scripts para `avulsos/pacote_2026-11-29/`; os catálogos compactos são reaproveitados na fase 6 |
| `data/export/entrega/` | o arquivo entregue (9.091 linhas) | fica; é a referência da meta da fase 1 |
| `data/export/auditoria_2026-12-05/` | lotes, instruções, vereditos e scripts da auditoria | vereditos vão para o banco; resto para `avulsos/auditoria/` |
| `docs/MIGRACAO_*.sql` | 13 migrações soltas | `migrations/`, numeradas |
| `docs/catalogo_classes_categorias.csv` | as 122 classes com categoria | fonte do campo `catalog.classes` dos TOML |
| `models/` | classificador atual e cópias anteriores | fica (fora do git) |

### 4. Remendos de 29/11 que precisam virar regra

Todos vivem em `data/export/pacote_dados/` e não em `src/`. A fase 1 os traz para dentro
como estão; as fases 3 a 6 os substituem.

| Remendo | Onde está | Vira | Fase |
|---|---|---|---|
| Descartar sem revisão o preço cuja classe (etapa de catálogo) é de serviço: 5.267 | `prepara.py` | escopo na etapa 3, com motivo gravado | 3 |
| Fora se preço abaixo de R$ 5 mil | `passo1_lotes.py` (decidido por regra antes de ir ao subagente; `source = regra`) | `scope.min_estimated_price` do TOML | 3 |
| Fora se unidade de locação (mês, hora, km) | idem | `scope.rental_units` | 3 |
| Fora por tipo que o piloto escreveu (trator, retroescavadeira...) | `decisoes.py` | critério da categoria + modelo de escopo | 3 |
| Sai o preço sem arquivo de ata ou contrato | `monta_pacote.py` | motivo `sem_arquivo` | 1 |
| Um documento por preço, por ordem fixa | `plaseg_export._best` | critério escrito de escolha | 5 |
| Decisão do retrabalho substitui a da descrição antiga | `monta_pacote.py` (linhas 47 em diante) | uma decisão por `description_key` | 6 |
| Enriquecida do passo 3 substitui a dos passos 2 e 2rw | `monta_pacote.py` (linha 179 em diante) | uma enriquecida por decisão | 6 |
| Filtro de preço: fora se 20 vezes acima ou abaixo da mediana da classe, em classe com 5 preços ou mais | `monta_pacote.py` (`PRICE_FACTOR`, `MIN_CLASS`) | conferência de preço contra o PDF + faixa por tipo de comparação | 5 e 6 |
| Descrição específica = "PDF, senão PNCP" | `plaseg_export.specific_description` | escolha entre as duas | 6 |
| Código e escopo decididos por subagente numa conversa | CSVs `decisoes_*`, `enriquecida_*` → `package_reviews` | etapa 7 | 6 |

### 5. Armadilhas conhecidas

- Compra com milhares de itens estoura os 65.535 parâmetros do Postgres: use
  `db.upsert`, que grava em lotes.
- `pg_dump` dentro do Bash do Claude já perdeu permissão no disco externo; pelo PowerShell
  funciona.
- A API do PNCP não devolve CATMAT nos itens.
- Leitura de PDF com páginas falha sem o poppler (`pdftoppm`); subagente lê só o começo de
  arquivo grande se não for instruído a ler em partes.
- Resposta do Gemini cortada no teto de tokens é paga e hoje é descartada (fase 4).
- "Recitation" do Gemini repete nas novas tentativas.
- `prever-itens` refaz o banco inteiro quando o identificador do modelo muda (cerca de 1 h).
- O resultado homologado (passo C) só é buscado para itens de interesse; o documento lista
  todos os itens do fornecedor. Essa assimetria é a origem de casamento errado por
  "preço igual" (ver `OBSTACULOS_CICLO_2026-11-29.md`, seção 1.1).
