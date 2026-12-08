# pncp-collector

Coletor de **atas de registro de preços** e **contratos** do PNCP para pesquisa de preços,
com janela de 1 ano de assinatura. Persiste em Postgres, mostra progresso com `rich`.

Duas fases, independentes: a **fase 1** varre a API de consulta e grava as capas (atas e
contratos); a **fase 2** lê as capas do banco e busca, na API de detalhe, os arquivos, os
itens da compra e o resultado (preço homologado e fornecedor) de cada item.

## Instalação

```bash
uv sync
cp .env.example .env   # ajuste PNCP_DATABASE_URL
uv run pncp-collector init-db
```

O `init-db` cria as tabelas que faltam, aplica as migrações pendentes de `migrations/`
(arquivos `NNN_nome.sql`, registrados na tabela `schema_migrations`) e alinha a tabela
`categories` com os arquivos de `categories/`. Pode rodar sempre: o que já foi feito não se
repete. Em banco anterior a esse controle, as migrações 001 a 013 (os antigos
`docs/MIGRACAO_*.sql`, aplicados à mão) são só registradas, sem rodar de novo. Tabela nova
não precisa de migração (o `create_all` cria); migração é para alterar tabela existente ou
semear dado, sempre idempotente.

O que foi pontual (pilotos, fatias, a montagem manual do pacote de 29/11, a auditoria de
05/12) está em `avulsos/`, com um LEIAME.

## Uso

O caminho principal são quatro comandos (plano em `docs/plano_pipeline/`):

```bash
uv run pncp-collector atualizar              # roda as oito etapas, em ordem, fazendo só o que falta
uv run pncp-collector atualizar --ate precos # da primeira etapa até a indicada
uv run pncp-collector atualizar --so publicar  # só uma etapa
uv run pncp-collector status                 # o funil: o que falta por etapa e onde está cada preço
uv run pncp-collector medir                  # as metas do plano contra a lista de conferência
uv run pncp-collector exportar               # despeja a tabela de exportação em XLSX e CSV
```

As etapas, na ordem: `capas`, `itens`, `classificar`, `precos` (valem para tudo, sem custo)
e `pdfs`, `casar`, `codificar`, `publicar` (só para as categorias `ativa` na tabela
`categories`). Cada uma olha o banco, faz o que falta e pode ser interrompida. As etapas
pagas respeitam o teto de gasto guardado na tabela `settings` (`budget_usd_day` e
`budget_usd_month`, em dólares; nascem em 0, isto é, nenhuma chamada paga) e nunca ficam
esperando lote do Gemini: enviam, e a rodada seguinte coleta. Todo preço das categorias
ativas tem uma linha em `price_status` (etapa, situação e, quando parou, o motivo); os
publicados estão em `export_rows`, que é o que o `exportar` despeja.

A etapa `capas` busca só o que é novo (fase 2 do plano): pergunta ao PNCP o que foi
incluído ou alterado em cada dia que falta, do último dia já buscado até ontem, e refaz
uma cauda curta (`settings.capas_rescan_days`, padrão 2 dias). A capa nova cria a compra,
que entra na fila da etapa `itens`; a capa alterada reabre o que depende dela (lista de
arquivos, itens, casamento); a ata cancelada tira o preço da tabela de exportação, com o
motivo `documento_cancelado`. A varredura completa (`atas` e `contratos`, abaixo) ficou
como manutenção: o `atualizar` não a chama.

### Comandos de antes do pipeline

Continuam funcionando, fora da lista do `--help`. São as peças que as etapas chamam:

```bash
uv run pncp-collector atas          # varredura completa por vigência (manutenção; leva semanas)
uv run pncp-collector contratos     # varredura completa por publicação (manutenção)
uv run pncp-collector triar --origem ata   # fase 3: triagem pelo objeto (modelo de decisões), só compras de atas
uv run python avulsos/utilitarios/baixar_itens.py   # passo B fora do `detalhar` (hoje e a etapa `itens`)
uv run pncp-collector triar-itens          # fase 4: rotula descrições de item para treinar o classificador local
uv run pncp-collector treinar-itens        # fase 5: treina o classificador local com item_labels (modelo em models/)
uv run pncp-collector prever-itens         # fase 5: grava categoria prevista, confiança e interesse em cada item
uv run pncp-collector detalhar --triagem potencial   # fase 2 só nas compras que a triagem apontou
uv run pncp-collector detalhar      # fase 2: arquivos, itens e resultados das capas no banco
uv run pncp-collector detalhar --only-step C   # resultado homologado só dos itens de interesse (filtro do classificador)
uv run pncp-collector limiar        # mostra o limiar de interesse do passo C (guardado no banco)
uv run pncp-collector limiar 0.4    # muda o limiar e mostra quantos itens passam a entrar
uv run pncp-collector baixar-arquivos   # fase 6: baixa os arquivos das atas e contratos do recorte
uv run pncp-collector extrair-itens --limit 20 --amostra   # fase 6: Gemini lista os itens de cada PDF (custa dinheiro)
uv run pncp-collector status-detalhe   # o status antigo: documentos e compras por estado
uv run pncp-collector all           # atas → contratos → detalhar (a ordem importa)
uv run pncp-collector all --reference 2026-09-08 --skip-detail -v
```

`all` roda as atas primeiro de propósito: o descarte de contrato derivado de ata
consulta as atas já persistidas. `--skip-detail` para só a fase 1.

Opções de `detalhar`:

| Opção | Efeito |
|---|---|
| `--tipo ata\|contrato\|all` | Só um dos datasets (padrão `all`). |
| `--status pendente,erro,...` | Sobrescreve a política de revisita. |
| `--limit N` | No máximo N documentos (passo A) e N compras (passos B e C). |
| `--refresh` | Revisita também documentos `ok` e refaz itens e resultados. |
| `--revisit-sem-arquivo` | Revisita documentos `sem_arquivo`. |
| `--only-step A\|B\|C\|D` | Executa só os passos indicados (`BC`, `D`...). |
| `--triagem potencial[,indefinido]` | Só capas cuja compra está nesses `triage_status` (fase 3). Sem a opção, todas, como antes. |
| `--todos-os-itens` | Desliga o filtro do classificador (ver abaixo). Passo C volta a consultar todo item homologado de compra com documento pendente: milhões de chamadas. |

**Filtro do classificador (padrão).** Baixar itens é 1 chamada por compra; buscar resultado é 1
chamada por item. Por isso `detalhar` só busca resultado dos itens que o classificador local
(fase 5) previu como de interesse: `predicted_interest >=` limiar (0,5; guardado no banco, ver
"O limiar mora no banco" na fase 5), `Homologado` e com `temResultado`. Com o filtro:

- o passo C não depende de documento nem do passo A: vale para qualquer compra com itens
  baixados (inclusive as da etapa `itens`);
- o passo A só toca as capas de compras em que algum item de interesse fechou com preço
  válido (`is_valid`), e o D fecha esses documentos. Compra de interesse sem nenhum preço
  válido não gasta chamada de arquivos;
- como esse recorte sai do resultado do passo C, a ordem passa a ser C, A, B, D (rodar
  `--only-step A` antes do C não acha nada);
- cada item guarda `results_fetched_at`; item consultado não é consultado de novo (só com
  `--refresh`), e uma previsão nova que marque outro item traz a compra de volta sozinha;
- `results_status = ok` na compra passa a dizer "itens de interesse buscados".

Item sem previsão (`prever-itens` ainda não rodou nele) não entra. `status` mostra quantos
itens de interesse já têm resultado buscado e quantos faltam.

Opções de `triar`:

| Opção | Efeito |
|---|---|
| `--status pendente,erro,...` | Quais `triage_status` (re)triar (padrão `pendente,erro`). |
| `--limit N` | No máximo N compras nesta execução. |
| `--no-seed` / `--only-seed` | Pula, ou faz só, a criação das compras a partir das capas. |
| `--origem ata\|contrato` | Só compras cujo objeto veio desse tipo de capa. Comece por `ata` (~144 mil compras, ~US$ 11); contratos são o dobro e ainda estão sendo coletados. |

## Regra de coleta

Uma chamada por dia, com `dataInicial == dataFinal`, paginando de 100 em 100.

| Dataset | Endpoint | Filtro da API | Janela |
| --- | --- | --- | --- |
| Atas | `/api/consulta/v1/atas` | vigência | `hoje-364 … hoje` e `hoje+1 … hoje+90` |
| Contratos | `/api/consulta/v1/contratos` | publicação | `hoje-400 … hoje` |

- **Atas**: dedup obrigatório por `numeroControlePNCPAta` — a mesma ata volta em todos
  os dias cobertos pela vigência.
- **Contratos**: sem dedup entre dias; cada contrato aparece só no dia da publicação.
- `204 No Content` = dia sem registros, não é erro.
- `totalPaginas` da primeira página define até onde paginar.
- Sem autenticação; header `accept: */*`.
- Delay entre requisições (padrão 0,5s) e retry com backoff exponencial em 429/5xx
  (`PNCP_REQUEST_DELAY`, `PNCP_MAX_RETRIES`, `PNCP_MAX_BACKOFF`). A API limita taxa com
  frequência: um dia de contratos (83 páginas) leva alguns minutos. Sem `PNCP_MAX_RETRIES`
  as tentativas são infinitas; com ele, um dia que esgota as tentativas é registrado em
  `failed_days` e a varredura continua.
- **Gravação por página:** cada thread busca um dia (`LIST_CONCURRENCY` dias em paralelo) e
  entrega página a página numa fila limitada; só a thread principal, com uma única conexão,
  filtra e grava. Se a gravação atrasa, quem baixa espera, então a memória fica em poucas
  páginas, não em dias inteiros.
- **Memória:** a cada 20 páginas gravadas (e a cada lote da fase 2) o coletor chama
  `malloc_trim(0)` da glibc. Sem isso, no Linux, o RSS sobe ~0,4 MB por página até o OOM
  killer, mesmo com o heap do Python estável: as threads alocam e liberam blocos grandes em
  arenas diferentes e a glibc não devolve as páginas livres ao kernel. Medido na TV box de
  1 GB: 90 MB estáveis contra mais de 600 MB. `avulsos/utilitarios/memprobe.py` roda a CLI com uma sonda
  que loga RSS, pymalloc e glibc, para medir de novo se precisar.
- **Conexão com o banco:** cada commit (página, fim de dia, execução) é uma transação curta
  e própria; não há sessão aberta durante a varredura inteira. Isso importa com Postgres
  remoto: a thread principal passa minutos sem tocar o banco enquanto espera a API, e um
  NAT/firewall derruba conexão ociosa sem avisar (`could not receive data from server:
  Connection timed out`). O engine ainda liga keepalive TCP (sonda a cada 60 s) e recicla
  conexões a cada 30 min; se mesmo assim a conexão cair, a transação é repetida com backoff
  até 8 vezes antes de abortar. Como os upserts são idempotentes, repetir é seguro.
- **Retomada:** cada commit leva os registros da página e a última página gravada do dia
  (`collection_day_progress`); dia completo vai para `collection_days`. Sem `--reference`,
  `atas`, `contratos` e `all` retomam a última varredura incompleta: pulam os dias feitos e
  continuam os dias em andamento da página seguinte. Dias com falha ficam para a próxima
  execução. Rodar a fase 1 de novo não mexe no estado da fase 2 das capas.
- **Ctrl+C** encerra na hora: as chamadas em retry desistem, em vez de esperar os dias (ou
  o bloco da fase 2) que estavam em andamento.
- O progresso tem duas barras: **dias** (total fixo, a janela) e **páginas** (total parcial —
  quantas páginas um dia tem só se sabe ao ler a primeira, via `totalPaginas`, então o total
  cresce conforme os dias começam). A segunda existe porque um único dia pode ter dezenas de
  páginas, e sem ela a barra de dias parece travada.
- `PNCP_LIST_CONCURRENCY` (1–16, padrão 1) busca vários **dias** em paralelo. O ganho é
  esconder a latência, não acelerar o ritmo: `REQUEST_DELAY` passa a valer como intervalo
  mínimo entre chamadas somando todas as threads, e um 429 freia o grupo inteiro pelo
  `Retry-After` — sem isso, N threads só multiplicariam os 429. Os dias são entregues na
  ordem da janela, então dedup, gravação e estatísticas não dependem de quem respondeu
  primeiro, e o banco continua sendo escrito por uma thread só.
- `tamanhoPagina` precisa ficar entre 10 e 500 — a API devolve 400 fora disso.

## Filtros locais (antes de persistir)

O endpoint não filtra por assinatura, então o corte que define a amostra é local:

1. **Mantém se `dataAssinatura >= hoje - 365`**; descarta caso contrário. O critério é a
   data de assinatura, nunca `vigenciaFim` — vigência longa não torna o preço atual.
2. Registro **sem `dataAssinatura` é descartado**: sem ela não há como atestar a
   atualidade do preço.
3. Descarta `cancelado == true` ou `dataCancelamento` preenchida.
4. Contrato derivado de ata já coletada (por `numeroControlePncpAta` ou pela compra em
   comum): por padrão é **mantido e marcado**, não descartado. A marcação fica em
   `derived_from_ata` e `derivation_match` (`ata` = link explícito, `compra` = fallback).
   Para descartá-lo da amostra, `PNCP_DISCARD_DERIVED_CONTRACTS=true`.

Nas atas o descarte é pesado (o filtro da API é por vigência, então voltam atas
assinadas há 2–3 anos ainda vigentes). Nos contratos é menor, mas existe pela
defasagem entre assinatura e publicação — daí a janela de 400 dias.

**Suspeitos** (marcados em `suspicious` / `suspicious_reasons`, não descartados):
`vigenciaFim - vigenciaInicio > 730 dias` ou `vigenciaInicio < dataAssinatura`.

## Detalhamento (fase 2)

Lê as capas **do banco**, nunca da API, e roda em quatro passos sequenciais, cada um com
progresso e commit em lote — qualquer um pode ser interrompido e retomado:

| Passo | Unidade | O que faz |
|---|---|---|
| A | documento | Resolve a compra (`numero_controle_pncp_compra`; contrato sem ele usa `GET /orgaos/{cnpj}/contratos/{ano}/{seq}` como fallback), lista os arquivos e decide `sem_identificacao` / `sem_arquivo`. |
| B | compra | `GET .../compras/{ano}/{seq}/itens` (paginado; o default da API é 10, então pede 500). Grava **todos** os itens com a situação que vieram. |
| C | item `Homologado` com `temResultado` | `GET .../itens/{n}/resultados`. Grava **todos** os resultados, com o payload inteiro em `raw`. Marca os que valem como preço (`is_valid`: situação `Informado` e valor unitário > 0; cancelado e reserva sem preço ficam de fora) e, entre eles, o vencedor (`is_winner`): menor `ordem_classificacao_srp`, empate pelo menor `sequencial_resultado`. Commit por compra: se cair no meio, a próxima execução refaz só os itens que faltaram. |
| D | só banco | Fecha o `detail_status` dos documentos a partir do estado da compra. |

A unidade dos passos B e C é a **compra**, não o documento: as N atas e contratos de um mesmo
pregão consultam itens e resultados uma vez só. Nada de PDF é baixado — só os identificadores
dos arquivos.

**Máquina de estados do documento** (`detail_status`), nesta ordem de precedência:

| Status | Quando |
|---|---|
| `sem_identificacao` | número de controle fora do formato, ou contrato sem compra mesmo após o fallback |
| `sem_arquivo` | o documento não tem arquivo para ler pela cascata da fase 6 (inclui 404 = documento removido) |
| `erro` | falha de rede/5xx esgotou as tentativas em qualquer chamada |
| `sem_homologado` | a compra não tem item `Homologado` (inclui compra sem itens) |
| `ok` | ≥ 1 item `Homologado` e resultados buscados |
| `pendente` | ainda não passou pelo passo A, ou a compra ainda não fechou (`results_status = parcial`) |

**Arquivo para ler:** o status segue a mesma cascata que escolhe os arquivos da fase 6
(`file_rules.READ_TIERS`). Ata: a ata, senão `Outros Documentos`. Contrato: `Contrato`,
senão `Nota de Empenho` (o instrumento do contrato-por-empenho), senão `Outros Documentos`
(contrato cadastrado no tipo errado, autorização de fornecimento). Documento só com termo
aditivo, apostilamento, rescisão ou relatório final fica `sem_arquivo`. Até 2026-11-23 o
contrato só com `Outros Documentos` fechava `sem_arquivo` mesmo sendo lido pela fase 6;
`migrations/011_sem_arquivo_cascata.sql` corrige o que já estava gravado.
`PNCP_TARGET_FILE_TYPES_ATA` / `_CONTRATO` só marcam a coluna `arquivos.is_target_type`
(arquivo do tipo principal) e não decidem o status.

**Política de revisita** (o que `detalhar` volta a olhar sem flag):

| Status | Revisita? | Por quê |
|---|---|---|
| `pendente` | sim | ainda não foi, ou a compra não fechou |
| `erro` | sempre, ou até `PNCP_DETAIL_MAX_ATTEMPTS` se definido | transitório |
| `sem_homologado` | sim | a homologação pode ter saído depois; a compra é reconsultada |
| `sem_arquivo` | só com `--revisit-sem-arquivo` | raro mudar |
| `sem_identificacao` | não | a capa não muda sem nova fase 1 |
| `ok` | só com `--refresh` | já tem tudo |

**Custo e ritmo.** A API de detalhe é lenta (~8 s por chamada) mas não limita taxa — o oposto
da de consulta. Chamadas ≈ documentos (arquivos) + compras distintas (itens) + itens
homologados com resultado. Para a base medida (891 capas, 752 compras): ~6.450 chamadas,
~15 h em sequência ou ~2 h com `PNCP_DETAIL_CONCURRENCY=8`. Números e payloads reais em
[docs/API_DETALHE.md](docs/API_DETALHE.md); queries de leitura em
[docs/CONSULTAS.md](docs/CONSULTAS.md).

## Triagem por objeto (fase 3)

O lake tem centenas de milhares de atas, a maioria de saúde, merenda e obras. Detalhar tudo
(fase 2) é caro, então antes se decide **pela capa** quais compras valem a pena. A unidade é a
compra: as N atas de um mesmo pregão trazem o mesmo objeto, e a fase 2 já é por compra.

Dois passos, ambos retomáveis:

| Passo | O que faz |
|---|---|
| semear | Cria a linha em `compras` a partir das capas, com **preenchimento parcial**: só a chave (e o que se deriva dela) e o `objeto`, copiado da ata ou do contrato (`objeto_source`). Nenhum outro campo da capa é copiado, porque podem divergir entre documentos da mesma compra. Compra que já existia (da fase 2) só ganha o objeto. Sem API. |
| triar | Uma chamada por compra pendente ao **endpoint de decisões** do OpenRouter (`POST /api/alpha/decisions`, modelo `typesafe/jev-1.14`). Não é chat: vão perguntas tipadas e voltam probabilidades. |

Perguntas feitas (definidas em `triage_rules.py`, mesmas regras de "entra / não entra" do
classificador de itens do pesquisa-de-precos-pncp):

- `clareza` (`claro` / `generico` / `remete_ao_edital`): o objeto nomeia o que é fornecido?
- `potencial` (probabilidade): pode haver item de interesse para a pesquisa de preços de
  segurança pública? Pergunta pela **possibilidade**: objeto amplo conta como possível.
- um `noul` por grupo: `armamento`, `vestuario_operacional`, `viaturas`, `ti_comunicacao`,
  `drone_bicicleta`, `servicos`. Cada grupo agrupa categorias de item (ex.: `armamento` =
  `arma_fogo`, `arma_nao_letal`, `municao`, `protecao_balistica`).

Decisão (`triage_status`), em ordem:

1. `potencial` ≥ `PNCP_TRIAGE_POTENTIAL_THRESHOLD` (0,45) **ou algum grupo** ≥
   `PNCP_TRIAGE_GROUP_THRESHOLD` (0,5) → **`potencial`**, mesmo com objeto genérico: a fase 2
   vai dizer o que há dentro.
2. objeto `generico` ou `remete_ao_edital` → **`indefinido`**: não dá para decidir pela capa.
   Fica na fila para classificar pelos PDFs (OCR dos arquivos; a fazer).
3. senão → **`fora_por_ora`**.

Nada é descartado. As probabilidades (`triage_potential`, `triage_groups`) e a resposta crua
(`triage_raw`) ficam na linha, então dá para reclassificar mudando o limiar sem nova chamada,
ou retriar com outro modelo (`triar --status fora_por_ora,indefinido,potencial`). Contrato
derivado de ata herda a decisão: ela é da compra, não do documento.

O critério da capa é **recall**: "equipamentos de informática" pode ser notebook ou toner, e
só o item diz. Por isso em dúvida a compra vai para `potencial` e o corte fino continua no
classificador de itens.

Medido em 2026-11-13 (amostra de 200 compras + 40 pares ata/contrato): ~US$ 0,000045 e 0,6 s
por compra com 8 chamadas em paralelo; o lote de 125 mil compras vigentes sai por ~US$ 6 em
~3 h. `PNCP_TRIAGE_MAX_COST_USD` põe um teto por execução.

Validação humana (2026-11-13, 200 compras rotuladas + 40 pares ata/contrato, ver
[docs/validacao/](docs/validacao/)): 9 dos 9 "sim" viram `potencial`, 17 dos 17 "talvez" viram
`potencial` ou `indefinido`, e 3 dos 174 "não" entram como `potencial` (EPI, "colete"
refletivo e um serviço administrativo em 0,50). Nos 40 pares, ata e contrato receberam a mesma
decisão em todos. A regra do "ou" com os grupos veio daí: a pergunta global se dilui em objetos
mistos ("móveis, informática e playground" deu 0,15), e a do grupo enxerga o item escondido.

## Rotulagem de itens (fase 4)

A capa decide a **ordem** da fila, mas não revela o que a compra tem dentro: na sondagem de
2026-11-14, o que escapa como `fora_por_ora` é sempre um item solto numa compra mista ("um
tablet entre 31 eletrodomésticos"). O corte certo é pelo **item**, e classificar 2,5 milhões de
itens com o modelo pago não compensa. Esta fase fabrica o **conjunto de treino** de um
classificador local: o modelo de decisões vira rotulador, e o classificador treinado é quem
roda nos itens todos.

Unidade: a **descrição distinta** do item (minúsculas, espaços colapsados), não a linha de
`itens`: "Pneu veículo automotivo" aparece em centenas de compras e ganha um rótulo só
(`item_count` diz quantas linhas ele cobre). Tabela `item_labels`.

Dois passos, ambos retomáveis (`triar-itens`):

| Passo | O que faz |
|---|---|
| semear | Escolhe as descrições da amostra em três fatias (`sample_slice`): **peneira** (toda descrição que bate na regex de palavras-chave `item_rules.SIEVE_PATTERN`, de propósito larga: pistola de cola e calibre de cateter entram e viram negativos difíceis), **reserva** (fora da peneira, mas de compra `potencial`: mede o que a peneira perde) e **aleatório** (fora da peneira, sorteada: o "não" comum). Os sorteios são por `md5` da descrição, estáveis entre execuções; `--sample-reserva` e `--sample-aleatorio` são tamanhos alvo (padrão 10 mil e 40 mil), e a semeadura só completa o que falta. Sem API. |
| rotular | Uma chamada por descrição pendente ao endpoint de decisões, com a descrição, unidade, valor estimado e o objeto da compra como contexto. Perguntas (`item_rules.build_item_questions`): `categoria` (`choice` entre as 15 categorias de interesse, 14 do pesquisa-de-precos-pncp mais `camera_corporal`, e `outros`) e `interesse` (probabilidade de ser produto-fim de uma das 15). Grava `label_category`, `label_confidence`, `label_interest`, `label_probabilities` e a resposta crua. Mesmo teto `PNCP_TRIAGE_MAX_COST_USD`. |

Não há limiar: o rótulo é a escolha do modelo e as probabilidades ficam na linha para o treino
decidir o que fazer com a faixa de dúvida. Rotular tudo de novo com outro modelo é `triar-itens
--status ok`.

Medido em 2026-11-14 nas 56.570 compras de ata detalhadas (potenciais, indefinidas e 30 mil
`fora_por_ora`): 2.470.697 itens, 1.656.271 descrições distintas, 38.477 na peneira. O
conjunto de treino inteiro (~88 mil descrições) custa US$ 7 a 11 ao preço medido na fase 3.

### Acrescentar uma categoria

Feito pela primeira vez em 2026-12-05 com `camera_corporal` (câmera corporal, comprada ou
locada), pedida porque o item aparece nos planos do PLASEG. O caminho, do começo ao fim:

Desde a fase 0 do plano (2026-12-05) a categoria é definida num arquivo só,
`categories/<nome>.toml` (formato em `docs/plano_pipeline/CONTRATOS.md`, seção 7; o módulo
`categories` carrega e confere). `item_rules.CATEGORIAS`, `SIEVE_PATTERN`, `CATEGORY_RULES` e
`triage_rules.GRUPOS` são montados desses arquivos e não se editam no código. O estado da
categoria (`rascunho` ... `ativa`) fica na tabela `categories`; o `init-db` insere como
`rascunho` a que tem arquivo e ainda não tem linha.

1. **Critério.** No arquivo da categoria, `[criterion]`: o que entra (`includes`) e o que
   não entra (`excludes`), e `order` antes de `outros`. Ajustar o critério das categorias
   vizinhas para apontarem para a nova (ali, `equip_ti`, `equip_comunicacao`,
   `servico_seguranca` e `outros`).
2. **Peneira.** Os nomes do item em `[sieve] patterns`, com plural e apelidos, e a
   vizinhança que confunde (ali, câmera de ação e câmera portátil), que vira negativo difícil.
3. **Capa.** `cover_group` com um dos grupos de `categories/_cover_groups.toml`; a carga
   recusa categoria sem grupo. Não é preciso triar de novo: a capa só prioriza.
4. **Rótulos.** `triar-itens --padrao '<regex>'` rotula só a vizinhança: as descrições de
   `itens` que batem na regex e não estão em `item_labels` entram na fatia `ativo`, e as que
   já tinham rótulo são rotuladas de novo, porque o rótulo antigo foi dado sem a categoria
   existir. Não semeia a peneira inteira (em 2026-11-23 eram 97 mil descrições sem rótulo).
   Ler os rótulos da categoria nova antes de treinar: são poucos.
5. **Regra por texto, se a categoria for pequena.** Com poucos exemplos o classificador erra
   para os dois lados. Na câmera corporal, com 20 descrições: em validação cruzada ele
   reconheceu 9 de 19 que não tinha visto; e, pelo peso que `class_weight=balanced` dá à
   classe rara, marcou 47 itens à toa no banco ("body" de enxoval de bebê, câmera de CFTV,
   dock station). Rotular mil vizinhos como negativo baixou para 12, não para zero.
   Por isso a categoria pequena é decidida **só** pela regra de texto (tabela `[rule]` do
   arquivo dela, que vira `item_rules.CATEGORY_RULES`): o nome inequívoco do item, o começo de descrição que
   denuncia acessório ("estação base para câmeras corporais") e o começo de descrição
   genérica ("Câmera Vídeo"), que vale quando o objeto da compra traz o nome. Na previsão
   (`item_classifier.decide_prediction`): se a regra bate, grava a categoria, interesse 1 e,
   como confiança, a chance que o modelo deu a ela; se não bate, o modelo não pode escolher
   essa categoria, e a chance que ele deu a ela é repartida entre as outras. Medir a regra
   contra todos os rótulos antes de ligar (na câmera: 20 de 20, sem falso, em 110 mil
   rótulos). Quando a categoria tiver exemplos bastantes para o modelo aprender, basta tirar
   a tabela `[rule]` do arquivo.
6. **Treino e previsão.** Copiar `models/` para `models/backup-<model_id>`, depois
   `treinar-itens` e `prever-itens`. O modelo muda de identificador, então a previsão refaz
   o banco inteiro (63 min para 9,9 milhões de itens); comparar o interesse antes e depois
   e **ler os itens que caíram na categoria nova** antes de seguir: foi essa leitura que
   mostrou os 47 falsos.
7. **Coleta.** `detalhar` (passos C, A e D) pega sozinho os itens que passaram a ter
   interesse; as fases 6 a 8 seguem a fila normal.
8. **Escopo (desde 2026-12-06).** No `[scope]` do arquivo, dizer a natureza que a categoria
   quer: `nature = "aquisicao"` (só compra), `"locacao"` (só aluguel), `"ambos"` ou
   `"servico"` (categoria que é serviço por natureza). O item nunca é descartado por ser
   locação, seguro ou peça: fica marcado em `itens.predicted_scope`, e a categoria só
   leva adiante a natureza que quer. As regras gerais (unidade "mês", descrição que começa
   por "seguro", "locação", "serviço de") já valem para toda categoria
   (`categories/_scope.toml`); no arquivo da categoria entram só as dela: piso de preço
   (`min_estimated_price`), os nomes do bem no título da compra (`object_nouns`: liga a
   regra "locação de <bem>" pelo objeto e a unidade de tempo como locação; só para bem que
   pode ser alugado), começos de descrição que denunciam peça ou acessório
   (`[scope.starts]`), o contexto exigido quando o bem é comum fora da segurança pública
   (`[scope.context]`: bicicleta, uniforme, capacete) e o que não é da categoria mesmo
   quando o modelo a escolhe (`[exclusion]`). Medir cada regra nos rótulos antes de ligar e rodar
   `avulsos/fase3/simula.py` (só lê) para ver o efeito. O modelo de escopo só vale para
   categoria com ao menos 300 exemplos rotulados de cada lado (`scope_labels`); hoje,
   só `viatura`. Mudar regra refaz a previsão do banco inteiro no próximo `atualizar`.
   Formato em `docs/plano_pipeline/CONTRATOS.md`, seções 7 e 11.

Na câmera corporal: 1.330 descrições rotuladas por US$ 0,17 (219 da vizinhança do nome e
1.111 de "body", "câmera", "câmera vídeo" e dock station), 20 delas da categoria. Cinco
rótulos foram corrigidos à mão: o Jev marcou `outros` numa bodycam descrita com o nome de
catálogo "câmera PTZ" e marcou câmera corporal em quatro descrições curtas ("câmera wbc",
"camera vhd"). Em categoria nova, os rótulos dela se leem um a um.

## Classificador local de itens (fase 5)

O rotulador pago (fase 4) ensina; quem classifica os milhões de itens é um modelo local, de
graça, treinado em `item_labels`. Dois comandos, só banco e disco:

| Comando | O que faz |
|---|---|
| `treinar-itens` | Lê os rótulos `ok` de `item_labels`, **exclui** o gabarito humano (`PNCP_ITEM_VALIDATION_CSV`, as 300 descrições de [docs/validacao/](docs/validacao/)), separa 10% para holdout, treina e mede nos dois. Salva `models/item_classifier.joblib` e um JSON com métricas, versão do scikit-learn e `model_id`; registra em `collection_runs` (`treino_itens`). |
| `prever-itens` | Carrega o modelo e grava em cada linha de `itens`: `predicted_category`, `predicted_confidence` (maior probabilidade), `predicted_interest` (1 − P(outros)), `predicted_model`, `predicted_at`. Retomável: só itens sem previsão do modelo atual; `--refresh` refaz. |

Modelo: TF-IDF da descrição em palavras (1-2 gramas) e caracteres (3-5), mais o objeto da
compra em palavras como contexto (desambigua "colete" da Guarda Municipal do colete de agente
de saúde), e regressão logística. `PNCP_ITEM_CLASS_WEIGHT=balanced` (padrão) favorece recall
nas classes raras, que é o que o filtro do passo C precisa; `none` favorece precisão.

As técnicas usadas aqui (destilação, limiar de decisão, cascata, aprendizado ativo) são
conhecidas; o mapa com as referências está em
[docs/METODO_CLASSIFICACAO.md](docs/METODO_CLASSIFICACAO.md).

### Rótulo, confiança e interesse: por que o corte é 0,5 se todo item tem rótulo

Para cada item o modelo calcula a chance de cada uma das 16 categorias (somam 100%) e grava
três números. Eles respondem a perguntas diferentes:

| Coluna | O que é | Para que serve |
|---|---|---|
| `predicted_category` | a categoria campeã, a de maior chance sozinha | dizer **qual** é o item |
| `predicted_confidence` | a chance dessa campeã | medir a certeza do rótulo; **não** entra no filtro |
| `predicted_interest` | 1 − chance de `outros`, isto é, a **soma** das 15 categorias de interesse | decidir **se** vale buscar o resultado (passo C) |

O filtro do passo C usa só o interesse: `predicted_interest >=` limiar (hoje 0,5).
Três casos mostram a diferença:

| Caso | `outros` | Categorias de interesse | Rótulo | Confiança | Interesse | Entra no passo C? |
|---|---|---|---|---|---|---|
| Claro | 5% | viatura 95% | `viatura` | 0,95 | 0,95 | sim |
| Campeã fraca | 25% | A 40%, B 35% | `A` | 0,40 | 0,75 | **sim**: o corte olha os 75%, não os 40% |
| Repartido | 32% | 68% espalhados, nenhuma acima de 32% | `outros` | 0,32 | 0,68 | **sim**, mesmo rotulado `outros` |

Duas consequências:

- **Todo item com rótulo diferente de `outros` passa no corte de 0,5.** Para uma categoria de
  interesse vencer, `outros` tem de ter menos que ela, logo menos de 50%. Não existe item
  "não-outros" abaixo de 0,5.
- **O contrário não vale.** Quando o interesse se reparte entre várias categorias, nenhuma
  vence `outros` sozinha, mas a soma vence. O modelo acha que é coisa de segurança e só não
  sabe de que tipo. Exemplos reais: "CANELEIRA ANTITUMULTO" (`outros` 32%, interesse 68%) e
  "CONTROLADORA DE ACESSO - RECONHECIMENTO FACIAL" (39% e 61%).

Na prática o corte de 0,5 quer dizer "todos os não-outros, mais os repartidos". Medido em
2026-11-18 nos itens homologados com resultado (os que o passo C consulta):

| Grupo | Itens |
|---|---|
| Rótulo de interesse (dos quais 1.527 com campeã abaixo de 50%) | 94.094 |
| Rótulo `outros` com interesse >= 0,5 (os repartidos) | 1.953 |
| **Passo C** | **96.047** |
| Abaixo de 0,5 (todos `outros`; 96% deles abaixo de 0,1) | 6.793.961 |

Os repartidos trazem ruído junto ("guarda-chuva" e "cloreto férrico" a 50-54%), mas são poucos,
e errar para mais custa uma chamada; errar para menos perde o preço. O limiar também é um
botão que o rótulo não dá: 0,4 acrescenta 11.966 itens ao passo C e 0,3 acrescenta 29.975.

**O que o limiar divide.** Com limiar L o item entra quando `outros` tem no máximo 1 − L. Em
0,5 isso é "`outros` não passa da metade sozinho", e o limiar separa exatamente os itens
rotulados `outros` em repartidos (entram) e `outros` de verdade (ficam de fora). Abaixo de 0,5
todo rótulo de interesse continua entrando e só cresce o grupo dos repartidos (em 0,4, entra
item com `outros` até 60%). Acima de 0,5 o limiar passa a cortar também itens com rótulo de
interesse (em 0,7, um item `viatura` 40% / `equip_ti` 25% / `outros` 35% fica de fora).

### O limiar mora no banco

O limiar em vigor fica na tabela `settings` (chave `item_interest_threshold`), não no `.env`:
vale para toda máquina que usa o mesmo banco, muda sem deploy e pode ser editado por um painel.
`detalhar` e `status` leem dali a cada execução.

- `uv run pncp-collector limiar` mostra o valor e desde quando; `limiar 0.4` grava e mostra
  quantos itens entram no passo C antes e depois.
- `PNCP_ITEM_INTEREST_THRESHOLD` só semeia o banco na primeira leitura; depois disso é ignorada.
- Cada execução de `detalhar` grava o limiar que usou em `collection_runs.stats.min_interest`.
- Mudar o limiar não exige nenhum passo extra. O controle do passo C é por item
  (`results_fetched_at`): baixar o limiar só acrescenta itens a buscar na próxima execução;
  subir não apaga resultado já gravado, só deixa de buscar os que ficaram abaixo.

### Possibilidades futuras: tira-teima dos casos de dúvida

Decisão de 2026-11-18: seguir só com a regra do limiar. O Jev (modelo fechado, pago) fica
restrito a **gerar rótulos de treino**; o dia a dia do pipeline roda só no classificador local,
para não depender de modelo fechado na operação. Ficam registradas, sem compromisso:

- **Tira-teima pelo Jev.** Mandar para a fatia `ativo` de `item_labels` (aprendizado ativo, já
  existe) as descrições em que o classificador fica em dúvida: rótulo `outros` com interesse
  >= limiar (1.953 itens homologados com resultado), rótulo de interesse com campeã abaixo de
  50% (1.527) e, como segunda chance, a faixa logo abaixo do limiar (29.975 entre 0,3 e 0,5).
  Custo estimado: menos de US$ 5. Compatível com a decisão acima se o rótulo for usado só para
  **retreinar** o classificador, que aí encolhe a zona de dúvida sozinho.
- **Categoria final por item.** Hoje o item repartido entra no passo C com rótulo `outros` e
  nada decide depois de que tipo ele é. Faltaria uma regra (rótulo conferido vence a previsão)
  e um lugar para gravá-la.
- **Conferência humana** só do que continuar em dúvida depois do retreino.

O binário **não vai no repositório** (`models/` está no `.gitignore`): é derivado de
`item_labels` + código + versão do scikit-learn, e qualquer máquina com o banco o refaz em
poucos minutos. Para levar o processo a outro PC: dump do banco, clone, `.env`, `uv sync`,
`treinar-itens`.

Medido em 2026-11-14 (101.774 rótulos, holdout 10%, gabarito de 300): com `balanced`, acerto
0,96 no gabarito, interesse P=0,83 R=0,98; sem peso, acerto 0,973, P=0,91 R=0,96. Treino em
~4 min e previsão de 1,66 milhão de descrições em ~9 min na CPU (Core Ultra 5, 14 núcleos).
Nos 2,47 milhões de itens das 56 mil compras de ata então detalhadas: 58 mil itens de
interesse (2,3%); das compras `fora_por_ora`, 5,8% escondiam item de interesse.

## Arquivos e extração de itens (fase 6)

O PNCP não liga o item da compra à ata ou ao contrato, e a descrição do item na API
costuma ser pobre. O arquivo anexado é o único apoio para as duas coisas. A fase 6
baixa os arquivos do recorte de interesse (compra com preço válido em item de
interesse, o mesmo do passo A) e pede a um LLM a **lista de itens** de cada um, em
formato curto, para o casamento com os itens da compra ser feito depois.

É a única etapa de operação que usa modelo fechado. Foi uma exceção assumida em
2026-11-19 à regra "Jev só para treino": ler PDF é tarefa de LLM.

### Quais arquivos são lidos

Uma cascata por documento (`file_rules.READ_TIERS`): usa-se o melhor tipo que o
documento tiver, e os mais fracos só entram quando falta o melhor.

| Documento | Situação | O que ler | Arquivos | Documentos |
|---|---|---|---|---|
| Ata | tem `Ata de Registro de Preços` | só esse tipo | 59.431 | 54.695 |
| Ata | só tem `Outros Documentos` | os `Outros Documentos` | 949 | 597 |
| Contrato | tem `Contrato` | só esse tipo | 100.396 | 97.719 |
| Contrato | sem `Contrato`, com `Nota de Empenho` | as notas | 12.446 | 12.021 |
| Contrato | sem os dois, com `Outros Documentos` | os `Outros Documentos` | 3.712 | 3.070 |

Total em 2026-11-19: 176.934 arquivos (o passo A listou 266.633). O que fica de fora
e por quê, medido abrindo amostras de cada cenário:

- **`Outros Documentos` de ata que já tem a ata** (77.363 arquivos): 97% são
  "Manifestação do Órgão Participante" de dois consórcios (CINCATARINA e CONDER), uma
  página por município que aderiu, sem item nem preço; uma ata chega a ter 620. O resto
  é extrato, apostilamento e aditivo.
- **`Nota de Empenho` de contrato que já tem o contrato** (1.676 arquivos).
- **`Termo Aditivo`, `Termo de Apostilamento`, `Termo de Rescisão`, `Relatório Final de
  Contrato`**, sempre.

O que entra além da regra do projeto antigo (que lia só `Contrato` e a ata):

- **Atas só com `Outros Documentos`**: em 30 abertas, 23 tinham valores e 24
  quantidades. É a ata cadastrada no tipo errado.
- **Contratos só com `Nota de Empenho`**: 11.795 dos 12.021 são do tipo "Empenho", a
  nota é o instrumento. Em 14 lidas, 6 listavam itens com preço unitário, 4 só o valor
  total, 2 eram ilegíveis como texto e 2 eram o documento errado.
- **`Outros Documentos` de contrato sem arquivo alvo**: autorização de fornecimento e
  contrato no tipo errado; em 20, 9 traziam "valor unitário".

### Onde os arquivos ficam

`baixar-arquivos` grava em `PNCP_FILES_DIR` (padrão `data/arquivos`, fora do git) e o
banco guarda só a chave relativa, em `arquivos.storage_key`:

```
contrato/00394429000100/2-001074_2025/0001.pdf
<tipo>/<cnpj>/<resto do número de controle, com / trocada por _>/<sequencial>.<ext>
```

A chave sai da chave primária do arquivo, então é estável e refazível. No disco o
arquivo é `PNCP_FILES_DIR/<storage_key>`; num bucket, a mesma chave é o nome do
objeto. Subir para a nuvem é copiar a pasta e trocar `files.local_path`, sem mexer no
banco. `arquivos` guarda também `download_status`, `file_ext` (detectada pelo
conteúdo), `size_bytes` e `sha256`. Tamanho previsto: ~170 GB no total (ata 1,3 MB e contrato 0,9 MB por arquivo, na amostra de 2026-11-19).

### O que se pede ao LLM

`extrair-itens` manda cada PDF baixado ao Gemini (`gemini.py`) com um pedido único
(`file_rules.EXTRACTION_PROMPT`) e grava em `file_extractions`, 1:1 com o arquivo:

- `items`: lista com chaves curtas — `n` (número), `lote`, `desc` (descrição como
  está no documento), `marca`, `un`, `qtd`, `vu` (valor unitário), `vt`, `forn`;
- `supplier_ni`: fornecedor do documento, quando único;
- `input_tokens`, `output_tokens`, `thought_tokens`, `cost_usd`;
- `raw`: a resposta inteira, para reprocessar sem pagar de novo.

A entrada custa caro (cada página é um número fixo de tokens, ~560 na resolução padrão
dos Gemini 3 e 4), então a saída é só a lista de itens: nada de texto corrido.
Documento sem lista de itens volta com `items` vazio. Arquivo que não é PDF não é
enviado. A resposta é pedida compacta (JSON em uma linha, sem os campos vazios): a
saída é mais da metade do custo.

O teto de saída é 16 mil tokens na primeira tentativa: o teto baixo limita o prejuízo
quando o modelo dispara a repetir texto. O documento com centenas de itens, cortado na
primeira, **não** é repetido com teto maior: volta em blocos de páginas.

### Leitura conferida e recuperação (fase 4 do plano)

Cada documento lido passa por um conferidor por código (`extraction_rules.py`), sem custo:
marca a linha com conta que não fecha, a que não é item, a repetida, e compara a soma e o
fornecedor com a capa do contrato. Nada é apagado: as marcas ficam em
`file_extractions.checks`, e o casamento pula a linha "não é item" e a repetida.

O arquivo que falha segue um caminho de recuperação (`file_rules.next_route`): resposta
cortada vai em blocos de 5 páginas, cada bloco repetindo uma página do anterior; bloqueio
"recitation" vai como texto do PDF; arquivo acima de 18 MB vai inteiro pela Files API do
Gemini; ZIP e DOCX são abertos; RAR, DOC e afins ficam registrados como ilegíveis. O
contrato cujo fornecedor não venceu nenhum item ativo da compra não é baixado nem lido.
Detalhe em `docs/plano_pipeline/CONTRATOS.md`, seção 12.

Os blocos e o texto dependem do **poppler** (`pdfseparate`, `pdfunite`, `pdftotext`,
`pdfinfo`): no Windows, `winget install oschwartz10612.Poppler`; no Linux,
`apt install poppler-utils`. O sistema procura em `PNCP_POPPLER_DIR`, no PATH e na pasta
do winget. Sem ele, só esses arquivos ficam esperando; o resto segue.

### Chamada avulsa ou lote

- **Avulsa** (padrão): chama o Gemini arquivo a arquivo e grava na hora. Preço cheio.
  Serve para piloto e para poucos arquivos.
- **Lote** (`--lote`, depois `--coletar`): metade do preço. `--lote` monta os pedidos,
  envia ao Google e marca cada arquivo como `enviado` (com o nome do lote em
  `file_extractions.batch_name`); não grava itens. O Google responde em até 24 h (nos
  testes, 3 a 4 minutos para 60 arquivos). `--coletar` consulta os lotes enviados e
  grava os itens dos que terminaram; lote ainda rodando fica para a próxima vez.
  Arquivo que voltou com erro entra de novo no próximo `--lote`, até
  `PNCP_EXTRACTION_MAX_ATTEMPTS`.

```powershell
uv run pncp-collector extrair-itens --lote       # envia tudo que falta
uv run pncp-collector extrair-itens --coletar    # repita até "Lotes ainda processando" zerar
```

O lote usa outra API do Gemini (`generateContent`; a avulsa usa `interactions`), com
os mesmos tokens e os mesmos itens (conferido em 60 arquivos). Cada lote leva até
`PNCP_EXTRACTION_BATCH_MAX_FILES` arquivos (500) ou `PNCP_EXTRACTION_BATCH_MAX_BYTES`
(300 MB de PDF); `--lote` cria quantos lotes forem precisos.

| Opção | Efeito |
|---|---|
| `--limit N --amostra` | N arquivos em ordem pseudoaleatória estável: piloto e previsão de custo. |
| `--tipo ata\|contrato` | Só um tipo de documento. |
| `--max-cost 5` | Só na avulsa: para quando a execução passa de US$ 5. No lote, limite com `--limit`. |
| `--lote` / `--coletar` | Envio em lote pela metade do preço e coleta das respostas. |
| `--refresh` | Refaz o que já foi feito (na extração, paga de novo). |

Configuração: `PNCP_GEMINI_API_KEY`, `PNCP_GEMINI_MODEL` (padrão
`gemini-3.5-flash-lite`), `PNCP_GEMINI_RESOLUTION` (`low`/`medium`/`high`),
`PNCP_GEMINI_THINKING_LEVEL` (padrão `minimal`; "pensamento" é cobrado como saída),
`PNCP_EXTRACTION_CONCURRENCY`, `PNCP_EXTRACTION_MAX_COST_USD`. Os preços por modelo
estão em `file_rules.GEMINI_PRICES_USD_PER_MTOK` (tabela do Google em 2026-11-19).

**Estado em 2026-11-21:** download e extração (avulsa e lote) testados contra o PNCP e
o Gemini de verdade, em amostra de algumas centenas de arquivos. A carga completa não
foi rodada. Medições e previsão de custo: item 10 de `docs/CONTINUAR_AQUI.md`.

## Banco

**Convenção de nomes:** as colunas que vêm do PNCP mantêm o nome da API, apenas
convertido de camelCase para snake_case — `dataAssinatura` → `data_assinatura`,
`numeroControlePNCPAta` → `numero_controle_pncp_ata`. Objetos aninhados são achatados
carregando o caminho no nome: `orgaoEntidade.razaoSocial` → `orgao_entidade_razao_social`.
Os valores vão como vieram; a única transformação é no nome. Só os campos de controle
nossos ficam em inglês: `collected_at`, `updated_at`, `raw`, `suspicious`,
`suspicious_reasons`, `derived_from_ata`, `derivation_match` e a tabela
`collection_runs` inteira.

Como os nomes diferem entre os dois datasets (a ata tem `vigencia_inicio`, o contrato tem
`data_vigencia_inicio`), os filtros locais leem os campos por um mapa declarado em
`filters.DatasetFields`.

- `atas` e `contratos`: colunas espelhando a API + `raw` (JSONB com o payload íntegro),
  chave primária `numero_controle_pncp_ata` e `numero_controle_pncp` respectivamente,
  gravação por *upsert* — reexecutar é idempotente.
- Contratos não têm `cancelado`/`data_cancelamento`: a API não devolve esses campos para
  contratos, então o filtro de cancelamento vale só para atas.
- O que não virou coluna continua acessível em `raw` (ex.: `frutoAdesao`,
  `identificadorCipi`, dados de subcontratação).
- `collection_runs`: janela e estatísticas de cada execução (recebidos, duplicados,
  persistidos, suspeitos, descartes por motivo). A fase 2 grava com `dataset = 'detalhe'`.

Fase 2:

- `atas` e `contratos` ganham o estado do detalhamento: `detail_status`, `detail_error`,
  `detailed_at`, `detail_attempts`, `compra_key` (FK lógica para `compras`); contratos também
  `compra_resolved_by` (`capa` ou `fallback`).
- `compras`: uma linha por compra (`compra_key` = `numero_controle_pncp_compra`), com `cnpj`,
  `ano`, `sequencial`, `url_pncp` (página pública, para conferência manual), `items_status` /
  `results_status` separados (resultados são N chamadas e podem parar no meio), totais e
  tentativas. Sem `raw`: não existe payload "da compra", só o dos itens.
- `itens`: PK `(compra_key, numero_item)`; colunas espelhando a API (`situacao_compra_item`
  e `situacao_compra_item_nome`, `tem_resultado`, `valor_unitario_estimado`...) + `raw`.
- `itens_resultados`: PK `(compra_key, numero_item, sequencial_resultado)`; todos os
  resultados do item + `is_valid` e `is_winner` (controle nosso; 1:n válidos por item, um
  vencedor) + `raw`. Banco já existente: `migrations/007_resultado_valido.sql`.
- `arquivos`: PK `(documento_tipo, documento_id, sequencial_documento)`; `tipo_documento_nome`,
  `titulo`, `url`, `data_publicacao_pncp` + `is_target_type` + `raw`. Arquivo removido do PNCP
  não é apagado daqui; fica com `updated_at` antigo.
- Banco já existente: [migrations/001_detalhe.sql](migrations/001_detalhe.sql) acrescenta as
  colunas nas capas (as tabelas novas o `init-db` cria).

Fase 3:

- `compras` ganha `objeto` e `objeto_source` (preenchimento parcial pela capa) e o estado da
  triagem: `triage_status`, `triage_clarity`, `triage_potential`, `triage_groups`
  (`{grupo: probabilidade}`), `triage_model`, `triage_error`, `triage_attempts`, `triaged_at`,
  `triage_raw`. Os **valores** de classificação ficam em português (`potencial`, `armamento`...);
  só os nomes das colunas são em inglês, como os demais campos de controle.
- `collection_runs` recebe `dataset = 'triagem'` com chamadas, custo em dólares e tokens.
- Banco já existente: [migrations/004_triagem.sql](migrations/004_triagem.sql) (idempotente).

Fase 4:

- `item_labels`: PK `descricao_norm`; `descricao`, `compra_key`, `objeto`, `unidade_medida`,
  `valor_unitario_estimado`, `material_ou_servico_nome` do item exemplo; `item_count`;
  `sample_slice` (`peneira` / `reserva` / `aleatorio`); `label_status`, `label_category`,
  `label_confidence`, `label_interest`, `label_probabilities`, `label_model`, `label_error`,
  `label_attempts`, `labeled_at`, `label_raw`.
- `collection_runs` recebe `dataset = 'rotulos_itens'`.
- Banco já existente: [migrations/005_item_labels.sql](migrations/005_item_labels.sql), ou
  qualquer comando (o `create_all` cria a tabela nova).

Fase 5:

- `itens` ganha `predicted_category`, `predicted_confidence`, `predicted_interest`, `predicted_model`,
  `predicted_at` (controle nosso; o upsert do passo B não os toca).
- `collection_runs` recebe `dataset = 'treino_itens'` (métricas) e `'previsao_itens'`.
- Banco já existente: [migrations/006_previsao_itens.sql](migrations/006_previsao_itens.sql) (idempotente).
- `settings`: PK `key`; `value` (texto), `description`, `updated_at`. Parâmetros de operação
  que mudam sem `.env`; hoje só `item_interest_threshold`. Banco já existente:
  [migrations/009_settings.sql](migrations/009_settings.sql), ou qualquer comando (`create_all`).
- `itens` ganha `results_fetched_at` (passo C por item) e índice em `predicted_interest`:
  [migrations/008_resultados_interesse.sql](migrations/008_resultados_interesse.sql) (idempotente).
- Banco criado antes de `processo`/`numero_contrato_empenho`/`numero_ata_registro_preco`
  virarem `TEXT`: [migrations/002_texto_livre.sql](migrations/002_texto_livre.sql)
  (so metadado, roda em segundos). Sem ela um valor acima de 120 caracteres dá
  `DataError` e derruba a varredura na mesma página a cada retomada.
- Banco criado antes de `ni_fornecedor` virar `TEXT`: fornecedor estrangeiro chega como
  `ESTRANGEIRO_<NOME>` e era cortado em 30 caracteres.
  [migrations/003_ni_fornecedor.sql](migrations/003_ni_fornecedor.sql) alarga a coluna e
  refaz o campo a partir de `raw`, sem chamar a API. (O `patch_ni_fornecedor.py` que a
  aplicava com `--dry-run` está em `avulsos/utilitarios/`, como registro.)

## Configuração

Tudo por variáveis de ambiente com prefixo `PNCP_` (ou `.env`), ver
[.env.example](.env.example): `DATABASE_URL`, `REQUEST_DELAY`, `MAX_RETRIES`,
`PAGE_SIZE`, `SIGNATURE_MAX_AGE_DAYS`, `ATAS_DAYS_BACK`, `ATAS_DAYS_AHEAD`,
`CONTRATOS_DAYS_BACK`, `SUSPICIOUS_VALIDITY_DAYS`, e os recortes opcionais `CNPJ` e
`CODIGO_UNIDADE_ADMINISTRATIVA` (o `CNPJ` também recorta a fase 2). `MAX_RETRIES` e
`DETAIL_MAX_ATTEMPTS` não têm limite quando não definidos.

Fase 1: `PAGE_SIZE` (10–500, padrão 100 — subir para 500 é o corte mais direto no número
de requisições) e `LIST_CONCURRENCY` (1–16 dias em paralelo, padrão 1).

Fase 2: `DETAIL_CONCURRENCY` (1–8 threads), `DETAIL_REQUEST_DELAY` (padrão = `REQUEST_DELAY`),
`DETAIL_MAX_ATTEMPTS`, `DETAIL_PAGE_SIZE` e `TARGET_FILE_TYPES_ATA` / `TARGET_FILE_TYPES_CONTRATO`.

Fase 3: `OPENROUTER_API_KEY` (obrigatória para `triar`; nunca no repositório),
`TRIAGE_MODEL` (padrão `typesafe/jev-1.14`), `TRIAGE_CONCURRENCY` (1–32, padrão 8),
`TRIAGE_POTENTIAL_THRESHOLD` (padrão 0,45, calibrado na validação) e `TRIAGE_GROUP_THRESHOLD` (0,5), `TRIAGE_MAX_ATTEMPTS`
e `TRIAGE_MAX_COST_USD` (teto de gasto por execução; sem limite quando não definidos).

Fase 4: usa as mesmas variáveis da fase 3 (`OPENROUTER_API_KEY`, `TRIAGE_MODEL`,
`TRIAGE_CONCURRENCY`, `TRIAGE_MAX_ATTEMPTS`, `TRIAGE_MAX_COST_USD`).

Fase 5: `MODELS_DIR` (padrão `models`), `ITEM_VALIDATION_CSV`, `ITEM_CLASS_WEIGHT` (`balanced` ou
`none`) e `ITEM_INTEREST_THRESHOLD` (0,5; só semeia a tabela `settings` na primeira vez. O limiar
em vigor fica no banco: comando `limiar`).

## Testes

```bash
uv run pytest
```

Cobrem os cortes de data (inclusive o limite exato de 365 dias), o dedup de atas entre
dias, o descarte de contrato derivado de ata, a marcação de suspeitos e a normalização
dos payloads. Na fase 2: parse dos números de controle, o cliente de detalhe com transporte
falso (204/404/429/400), as regras puras (arquivo alvo, vencedor, máquina de estados) e a
orquestração com cliente e repositório em memória (compra compartilhada consulta itens uma
vez, fallback do contrato, retomada após erro parcial, política de revisita). Não fazem rede
nem exigem Postgres.

## Custo estimado

Fase 1: ~455 dias de atas + 401 de contratos ≈ 856 chamadas mínimas, mais a paginação — as
atas paginam bastante nos dias mais antigos, já que toda ata vigente naquele dia é retornada.
`LIST_CONCURRENCY` corta o tempo ocioso enquanto se espera a API, mas o teto continua sendo
1/`REQUEST_DELAY` chamadas por segundo; quanto essa API aguenta antes de responder 429 ainda
não foi medido (ver docs/API_DETALHE.md, § 1.6, que mediu só a de detalhe).

Fase 2 (medido em 2026-09-15 para um órgão com 891 capas): ~6.450 chamadas a ~8 s cada.
Ver § Detalhamento e [docs/API_DETALHE.md](docs/API_DETALHE.md).

Fase 3: ~US$ 0,000045 por compra no `typesafe/jev-1.14` (medido em 2026-11-13); ver
§ Triagem por objeto. É a fase mais barata e a que decide quanto a fase 2 vai custar.

Fase 4: uma chamada por descrição distinta, ao mesmo preço; o conjunto de treino inteiro
(~88 mil descrições) fica em US$ 7 a 11. Ver § Rotulagem de itens.

## Convenção de commits

Um commit por atividade, no formato:

```
<tipo>(<escopo>): <resumo no imperativo, minúsculo, sem ponto final>

<corpo: o quê e por quê>

Plano: <documento> § <atividade>      (quando o commit executa um plano)
```

`tipo` ∈ `feat`, `fix`, `docs`, `test`, `refactor`, `chore`; `escopo` é o módulo tocado
(`client`, `models`, `detail`, `cli`, `docs`...).
