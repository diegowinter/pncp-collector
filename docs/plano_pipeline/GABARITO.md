# Lista de conferência e como cada meta é medida

## Resumo para o Diego

Para saber se uma correção melhorou de verdade, comparamos sempre com as mesmas respostas
certas. Temos quatro conjuntos: as decisões da entrega de 29/11, as 817 linhas conferidas
em 05/12, os PDFs conferidos em 05/12 e as duas amostras que você validou em novembro.
Este arquivo diz como cada número do plano é calculado, para toda sessão fazer a mesma
conta. Um aviso: três dos quatro conjuntos foram julgados por modelo, não por pessoa;
servem para comparar antes e depois, não como verdade absoluta. Desde a fase 0 as
conferências de 05/12 estão guardadas no banco, não só em arquivos deste PC. Cada fase
fecha com uma medição curta nesses conjuntos; a conferência nova, linha a linha, é feita
uma vez só, na fase 8.

## Detalhe (para o agente)

### 1. Os conjuntos

| Conjunto | Onde está | Tamanho | Quem julgou | Serve para |
|---|---|---|---|---|
| Decisões do pacote | tabela `package_reviews` | 15.471 | regra (3.878) e subagentes Sonnet (11.593) | escopo (fase 3); piso para código |
| Auditoria B (linhas entregues) | `audit_verdicts` com `audit = 'B'` (origem: `data/export/auditoria_2026-12-05/out_B01..08.csv` + `B_keymap.pkl`) | 817 | subagentes Sonnet, às cegas | escopo, casamento, preço, código, enriquecida, linha |
| Auditoria A (PDF x extração) | `audit_verdicts` com `audit = 'A'`; contagens e erros por item em `details` (origem: `out_A1..6.csv`, `out_A*_itens.csv`, `A_keymap.pkl`) | 48 PDFs, 554 itens | idem | extração (fase 4) |
| Auditoria C (casamento pela capa) | `audit_verdicts` com `audit = 'C'`; veredito em `details->>'veredito'` (origem: `out_C1..4.csv`, `C_keymap.pkl`) | 40 contratos | idem | casamento pela capa (fase 5) |
| Validação humana de itens | `docs/validacao/amostra_itens_2026-11-14.xlsx` | 300 descrições | Diego | classificador não pode piorar |
| Validação humana de capas | `docs/validacao/amostra_triagem_2026-11-13.xlsx` | 200 compras | Diego | histórico; não entra nas metas |

`data/` está fora do git: os arquivos da auditoria existem só neste PC. A fase 0 os
carregou em `audit_verdicts` (formato em `CONTRATOS.md`, seção 3; B 817, A 48, C 40), e o
banco é a fonte. `package_reviews` está registrada em `models.py`.

**`package_reviews`.** `decision` em `viatura` (8.860), `arma_nao_letal` (554),
`municao_nao_letal` (189), `fora` (5.868). `source`: `regra`, `claude-sonnet-subagente`,
`claude-sonnet-subagente-retrabalho`. `reason` é texto livre com o motivo do `fora`
(ex.: "preço abaixo de 5 mil", "unidade MÊS", "retroescavadeira"). A chave é a descrição
(`review_key`), e `offers` lista os preços que ela cobre. Os 5.267 preços descartados por
classe de serviço **não** estão aqui: saem de `item_catalog_matches` (classe com
categoria de serviço) e contam como `fora`.

**Auditoria B.** Colunas: `id;escopo;casamento;preco;codigo;enriquecida;linha;obs`.
Valores de cada quesito em `instr_B.md`. Amostra estratificada pelo método do casamento;
os estratos e as populações estão em `avulsos/auditoria/tallyB.py` (função `strat`) e as
taxas do levantamento são ponderadas por estrato sobre as 8.209 linhas entregues com linha
de PDF. Em `audit_verdicts`, `stratum` e `weight` = população ÷ amostra do estrato já estão
gravados; a conta ponderada de um quesito é
`sum(weight) filter (where <quesito> = '<valor>') / sum(weight)` com `audit = 'B'`.

**Os dois primeiros números do plano: vale a conta ponderada (decidido na fase 1).**
"Sem nenhum apontamento" (58%) e "certas em escopo, casamento e preço" (81%) tinham sido
divulgados pela conta **bruta** na amostra (57,8% e 80,8%; é o que o `tallyB.py` imprime).
A conta **ponderada** dá 67,1% e 94,1%, e é a que o `medir` usa, porque é a mesma dos
outros pontos de partida (casamento errado 0,6%, sem base 1,4%, preço errado 3,4%, código
contraditório 19,0%) e porque a amostra exagera de propósito os estratos pequenos e
piores: a bruta descreve a amostra, não a entrega. O README do plano foi acertado para
67% e 94%. O `medir` imprime a bruta ao lado, para comparar com o número antigo. As metas
(85% e 97%) ficaram como estavam; mudá-las é decisão do Diego (painel do `ESTADO.md`).

**Auditoria A.** Um CSV por documento e um por erro (`instr_A.md`). Só PDFs de até 10
páginas. A fase 8 acrescenta 40 PDFs longos (`A2`); a fase 4 sorteia a lista.

**Auditoria C.** `instr_C.md`. Vereditos: `confirma`, `confirma_sem_preco`, `outro_item`,
`objeto_generico`, `inconclusivo`.

### 2. Limites conhecidos

- Vereditos de modelo. Erro do revisor existe e não foi medido contra pessoa.
- `package_reviews` tem erro de código (19% com atributo contraditório): **não** medir
  código por concordância com ele. Para escopo ele é bom (a auditoria achou 0,3% de
  escopo `fora` entre os entregues).
- Em B, "existe código melhor" está subcontado: os revisores leram 128 de 766 linhas do
  catálogo de viaturas.
- Tudo é de viatura e não letal. Categoria nova ganha lista própria no piloto (as 100
  linhas saem na fase 7 e são conferidas na fase 8).
- As 817 linhas são da entrega de 29/11. Linha nova, criada depois de uma correção, não
  tem veredito: ver a seção 4.

### 3. Como cada meta é calculada

Separação fixa para treino: `package_reviews` com `md5(review_key)` terminando em `0`, `1`
ou `2` (hex) é **teste** (cerca de 19%); o resto pode treinar. As 817 linhas de B nunca
entram em treino.

| Meta (README do plano) | Conta |
|---|---|
| Itens "viatura" que são compra de veículo (44%) | Entre os preços casados de categoria `viatura` que passam o filtro de interesse **atual**: os que têm decisão diferente de `fora` ÷ todos com decisão (incluindo os 5.267 de classe de serviço). Só no conjunto de teste quando houver modelo treinado |
| Compras de verdade derrubadas pelo escopo | Entre os preços com decisão `viatura` (ou não letal) no teste: os que o filtro atual tira ÷ todos |
| Linhas sem nenhum apontamento (67%; sem peso, 58%) | Em B, ponderado: linhas com os seis quesitos `ok` ÷ total. Depois de uma correção, conta como "sem apontamento" a linha que continua publicada e cujo problema apontado foi consertado (regra da seção 4) |
| Certas em escopo, casamento e preço (94%; sem peso, 81%) | Em B, ponderado: os três quesitos `ok` |
| Casamento errado (0,6%) e sem base (1,4%) | Em B, ponderado: `casamento` = `errado`; `casamento` = `sem_base` |
| Preço errado na entrega (3,4%) | Em B, ponderado: `preco` diferente de `ok` |
| Código com atributo contraditório (19%) | Em B, ponderado: `codigo` = `atributo_contraditorio` |
| Enriquecida inventa / vazia | Em B, ponderado: `enriquecida` = `inventa`; = `vazia` |
| Linhas certas que a regra nova derruba | Linhas de B com os três quesitos essenciais `ok` que deixaram de estar em `export_rows` ÷ linhas de B com os três `ok` |
| Preços que somem sem motivo | Preços-alvo de categoria ativa sem linha em `price_status`, ou `retido` sem `reason` |
| Documentos com erro de item | Em A: documentos com `faltando + inventados + erros_valor + erros_qtd > 0` ÷ documentos |
| Medidas de base inteira (conta que não fecha, linhas "não é item", atas sem fornecedor) | Consulta direta em `file_extractions`; as consultas de 05/12 estão em `avulsos/auditoria/an*.py` e `a*.sql` |

### 4. Medir depois de mudar

A linha de B tem um veredito sobre o que foi entregue em 29/11. Depois de uma correção,
cada linha de B cai em um de quatro casos:

1. **Tinha problema e saiu da publicação com o motivo certo** → problema resolvido.
2. **Tinha problema e continua publicada com o campo mudado** (outro código, preço
   corrigido pelo PDF, outra linha de PDF) → **não dá para afirmar** pelo veredito antigo.
   Vai para a conferência nova.
3. **Tinha problema e continua igual** → problema continua.
4. **Estava certa e saiu, ou mudou** → possível regressão; saída conta em "linhas certas
   derrubadas"; mudança vai para a conferência nova.

**Conferência nova** (uma só, na fase 8; decisão do Diego em 2026-12-05, antes era ao
fim de cada fase 3 a 6): as linhas dos casos 2 e 4 que mudaram, mais 300 linhas novas
sorteadas de `export_rows` (estratificadas pelo método do casamento e pela categoria),
julgadas por subagente Sonnet com `instr_B.md` (com a correção: mandar ler o catálogo em
partes). Os vereditos entram em `audit_verdicts` com `audit = "B2"` e as metas são
recalculadas com eles. Correção feita depois da fase 8 que mexa em linha publicada é
conferida só nas linhas que mudaram (`"B3"`...).

**Medição curta** (fim de cada fase 2 a 7): sem conferência nova, a fase só pode declarar
"problemas antigos resolvidos" (caso 1), a contagem de "a conferir" (casos 2 e 4) e as
medidas por código e por consulta, não a taxa nova. A fase não fecha se a medição curta
piorar uma medida de B sobre as linhas que continuam iguais, ou se as linhas certas
derrubadas passarem de 1%. A situação dela no painel fica "pronta, falta conferência
final" até a fase 8.

`medir` (em vigor desde a fase 1; regras em `measure.py`) imprime, para cada meta: ponto
de partida, valor de agora, meta, e de qual conjunto veio. Para as medidas de B, o valor
de agora é contado sobre as linhas de B que **continuam publicadas e iguais** (mesmo
documento, mesma linha do PDF, mesmo código); as que mudaram (caso 2 e parte do 4) saem da
conta e aparecem como "a conferir", e as que saíram da publicação aparecem à parte (com
apontamento = resolvido; certas no essencial = derrubadas). Sem linha nenhuma na conta, a
medida imprime "a conferir".

Como o `medir` calcula as que não vêm de B:

- **Itens "viatura" que são compra de veículo**: `price_status` de categoria `viatura`
  ligado a `description_decisions` pela `description_key`; dentro = decisão `dentro` e
  motivo que não é `fora_escopo:*` ÷ todos com decisão. Não separa treino de teste (não
  há modelo de escopo treinado).
- **Preços que somem sem motivo gravado**: preços-alvo de agora sem linha em
  `price_status`, mais os `retido` sem `reason`.

Ao fim da fase 1 (2026-12-05), com 807 das 817 linhas de B publicadas e iguais: 67,1%,
94,1%, 45,0% (8.845 de 19.670), 3,4%, 19,1% e 0 preços sem motivo (eram 5.267).

**Medidas da coleta** (fase 2; tabela "Coleta" do `medir`, `measure.collection_report`):

- **Contratos no banco até**: `select max(data_publicacao_pncp) from contratos`; meta, a
  véspera da rodada. **Atas no banco até**: `max(data_atualizacao_global)` de `atas`.
- **Compras sem itens**: `compras` com `items_status` em (`pendente`, `erro`); meta 0, fora
  o erro do PNCP, que fica em `items_error`.
- **Itens sem previsão**: `itens` com descrição e `predicted_model` nulo; meta 0.
- **Chamadas de listagem**: `stats.details.calls` da última rodada `etapa:capas` que
  terminou, dividido por `measure.FULL_SCAN_CALLS` (447 mil: 455 dias de atas por vigência
  a 973 chamadas cada, mais 4,3 mil dos contratos, com 500 registros por página); meta,
  menos de 5%.
- **Atas perdidas pela busca por atualização**: não sai do `medir`. É a medição de
  `avulsos/fase2/mede_atas.py` (resultado em `data/export/fase2/medicao_atas.json`): das
  atas que uma varredura completa de um dia de vigência devolve com `dataAtualizacaoGlobal`
  nos dias de amostra, quantas a busca por atualização não devolveu. A fase 8 repete com
  30 dias de amostra.

### 5. Reproduzir os números de 05/12

Os scripts estão em `avulsos/auditoria/` desde a fase 0 (`q.py` é o auxiliar de consulta,
só leitura; `tallyB.py` e `tally.py` somam os vereditos; `build.py`, `build2.py` e
`prep*.py` montaram as amostras; `carrega_vereditos.py` fez a carga no banco). Os dados
continuam em `data/export/auditoria_2026-12-05/`; `scripts/rows.pkl` tem as 9.091 linhas
religadas ao preço, ao documento e à linha do PDF.
