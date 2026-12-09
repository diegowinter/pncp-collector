# Lista de conferência e como cada meta é medida

## Resumo para o Diego

Para saber se uma correção melhorou de verdade, comparamos sempre com as mesmas respostas
certas. Temos quatro conjuntos: as decisões da entrega de 29/11, as 817 linhas conferidas
em 05/12, os PDFs conferidos em 05/12 e as duas amostras que você validou em novembro.
Este arquivo diz como cada número do plano é calculado, para toda sessão fazer a mesma
conta. Um aviso: três dos quatro conjuntos foram julgados por modelo, não por pessoa;
servem para comparar antes e depois, não como verdade absoluta. Desde a fase 0 as
conferências de 05/12 estão guardadas no banco, não só em arquivos deste PC. Cada fase
fecha com uma medição curta nesses conjuntos; a conferência nova, linha a linha, foi
feita na fase 8 (B2 e A2, em 2026-12-09), e o `medir` mostra as metas com ela. Na sua
releitura de 20 linhas do drone, os ajudantes concordaram com você em 19.

## Detalhe (para o agente)

### 1. Os conjuntos

| Conjunto | Onde está | Tamanho | Quem julgou | Serve para |
|---|---|---|---|---|
| Decisões do pacote | tabela `package_reviews` | 15.471 | regra (3.878) e subagentes Sonnet (11.593) | escopo (fase 3); piso para código |
| Rótulos de escopo por item (fase 3) | tabela `scope_labels` (das decisões do pacote e da etapa automática, pela ligação de `price_status`) | 20.596 itens; teste 3.812 | os mesmos das decisões | treino e medida do escopo |
| Auditoria B (linhas entregues) | `audit_verdicts` com `audit = 'B'` (origem: `data/export/auditoria_2026-12-05/out_B01..08.csv` + `B_keymap.pkl`) | 817 | subagentes Sonnet, às cegas | escopo, casamento, preço, código, enriquecida, linha |
| Auditoria A (PDF x extração) | `audit_verdicts` com `audit = 'A'`; contagens e erros por item em `details` (origem: `out_A1..6.csv`, `out_A*_itens.csv`, `A_keymap.pkl`) | 48 PDFs, 554 itens | idem | extração (fase 4) |
| Auditoria C (casamento pela capa) | `audit_verdicts` com `audit = 'C'`; veredito em `details->>'veredito'` (origem: `out_C1..4.csv`, `C_keymap.pkl`) | 40 contratos | idem | casamento pela capa (fase 5) |
| Conferência nova B2 (fase 8) | `audit_verdicts` com `audit = 'B2'` (origem: `data/export/fase8/b2/out_B2-*.csv` + `keymap.json`; `avulsos/fase8/carrega_b2.py`) | 546: 300 novas + 73 de B mudadas + 173 de B com outro código | subagentes Sonnet, às cegas | as metas de B na publicação de agora (`medir`, tabela "Conferência final") |
| Conferência B3 (fase 8, correções) | `audit_verdicts` com `audit = 'B3'` (origem: `data/export/fase8/b3/out_B3-01.csv` + `keymap.json`; `avulsos/fase8/lote_b3.py`, `carrega_b3.py`) | 30: as linhas publicadas que as correções de 2026-12-09 mudaram | subagente Sonnet, às cegas, `instr_B2.md` | se a correção estragou linha: essencial ok 28 de 30, preço errado 0 |
| Auditoria A2 (fase 8) | `audit_verdicts` com `audit = 'A2'` (origem: `data/export/fase8/a2/out_A2-*.csv`, `keymap.json`; `carrega_a2.py`) | 88 PDFs (40 longos, 48 curtos de A), 637 itens | idem | leitura (fase 4): erro de item e item faltando |
| Pilotos de categoria (fase 8) | `audit_verdicts` com `audit = 'piloto:<categoria>'` (planilhas `linhas_conferencia_ajudante.csv`) | 13 categorias, 642 linhas | subagentes Sonnet; drone relido em parte pelo Diego (20 linhas, escopo igual em 19) | ativar a categoria (meta 90%) |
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

**Piloto de categoria nova (fase 7).** `audit_verdicts` com `audit = 'piloto:<categoria>'`:
até 100 linhas publicadas do piloto, com os mesmos seis quesitos de B, peso 1. Origem:
`data/export/categorias/<nome>/linhas_conferencia.csv`, preenchido e lido por
`categoria <nome> piloto --ler`. Conta: linhas com `escopo`, `casamento` e `preco` = `ok`
÷ linhas conferidas (`category_rules.pilot_rates`); meta 90% para ativar. O `medir`
imprime a tabela "Pilotos de categoria". Carregados na fase 8 (2026-12-09), julgados por
subagente com `data/export/fase8/conferencia/instr_P.md` (os seis quesitos de B, lote com
a linha do PDF e seus valores): drone 96 (91%), câmera 18, e as 11 categorias novas.

**`scope_labels`** (fase 3; formato em `CONTRATOS.md`, seção 3). Um rótulo por item, do
tipo que a decisão tinha: `aquisicao`, `locacao`, `servico`, `seguro`, `peca`, `usado`,
`outro_bem`, `preco_baixo`, `vago`, `duvidoso`. O `split` (`treino` ou `teste`) está
gravado na tabela. `duvidoso` (223 itens: decisão `dentro` que o filtro de preço tirou da
entrega, ou com a nota "preço atípico") fica fora do treino e das duas contas da medida:
é locação ou seguro que o revisor chamou de veículo olhando só a descrição.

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

Desde a fase 3 a separação está gravada em `scope_labels.split`, por **item**: o item é
de teste se alguma decisão dele é de teste (md5 da `description_key`). E a descrição de
treino que também aparece no teste sai do treino (`scope_classifier.drop_unsafe_train`),
para o teste não medir memória.

| Meta (README do plano) | Conta |
|---|---|
| Itens "viatura" que são compra de veículo (44%; no teste, 45,1%) | **Desde a fase 3** (`measure.scope_measures`): entre os itens de `scope_labels` com `split = teste` e `category = viatura` que **passam** hoje, os de rótulo `aquisicao` ÷ todos, fora os `duvidoso`. "Passa" = continua alvo da categoria (categoria prevista ou `[target]`, com interesse acima do limiar) e a natureza gravada em `itens.predicted_scope` é a que a categoria quer (`scope_rules.accepts`; `indefinido` e sem escopo passam). É por item, não por preço. A conta antiga (preços com decisão, na tabela principal do `medir`) continua impressa, mas deixa de ser a medida: depois do escopo o preço fora dele não chega à decisão |
| Compras de verdade derrubadas pelo escopo (até 2%) | No mesmo conjunto: itens de rótulo `aquisicao` que **não** passam ÷ itens de rótulo `aquisicao` |
| Itens não letais que são do escopo (75%; no teste, 74,9%) | A mesma conta com `category = arma_nao_letal` |
| PDFs que deixam de ser lidos (ao menos 40%) | Documentos em `file_extractions` cuja compra tem preço-alvo: os de compra **sem** nenhum preço-alvo que passa na porta de escopo (`publish_rules.in_scope`) ÷ todos. Mede o que não seria mais baixado nem lido |
| Preços tirados por regra só na exportação (4.079 → 0) | `price_status` com `status = retido`, `stage` em `codificar` ou `publicar`, motivo `fora_escopo:*` e detalhe de unidade ou de piso de preço |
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
documento e mesma linha do PDF; **desde a fase 6 o código não entra nesta comparação**: a
linha que só mudou de código continua valendo para escopo, casamento e preço, e sai só das
taxas que dependem do código, "sem apontamento" e "código contraditório", que são
contadas nas que mantiveram o código; `measure.CODE_RATES`, `BReport.code_changed`); as
que mudaram de documento ou de linha (caso 2 e parte do 4) saem da conta e aparecem como
"a conferir", e as que saíram da publicação aparecem à parte (com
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

**Medidas da leitura dos PDFs** (fase 4; tabela "Leitura dos PDFs" do `medir`,
`measure.extraction_measures`; pontos de partida do levantamento de 05/12, seção 2):

- **Documentos descartados por resposta cortada**: extrações em erro com `MAX_TOKENS` e
  sem caminho de recuperação (`file_rules.next_route` devolve nada). As que ainda têm
  caminho aparecem ao lado, como "esperam a releitura em blocos".
- **Atas sem fornecedor no documento nem nos itens**: atas lidas, com itens, e
  `checks.supplier = ausente`. **Atas sem fornecedor do documento**: `supplier_ni` nulo
  ÷ atas lidas. Esta inclui a ata de vários fornecedores, que traz o CNPJ em cada item
  e para a qual "sem fornecedor do documento" é o certo: a medida que vale para o
  casamento é a primeira.
- **Linhas "não é item" sem marca** e **itens com conta que não fecha, sem marca**: as
  marcas de todo documento lido são recalculadas pelo conferidor de agora e comparadas
  com `checks.lines`; conta a linha que deveria ter a marca e não tem. Zero quer dizer
  "todo documento passou pelo conferidor desta versão", não "nenhuma linha tem problema".
- **Custo por arquivo**: média de `file_extractions.cost_usd` (o custo real, gravado
  quando o lote volta).
- **Teste pequeno** (`avulsos/fase4/teste_pequeno.py`, resultado em
  `data/export/fase4/teste_pequeno.json` e `teste_pequeno_longos2.json`): três contratos
  de mais de 10 páginas cuja leitura inteira bate com a capa, lidos de novo em blocos de 5
  páginas (número de itens, números de item, soma contra a capa); e os documentos de A
  com erro anotado, lidos de novo com o pedido ajustado e comparados por código com
  `details.itens` (consertado, continua, mudou, não comparável).
- **Lista para a auditoria `A2`** (fase 8): `data/export/fase4/a2_lista.csv`, 40 PDFs de
  mais de 10 páginas com preço publicado (20 atas e 20 contratos; metade com até 30
  páginas, metade acima), sorteio estável por `avulsos/fase4/sorteia_a2.py`.

**Medidas do casamento e do preço** (fase 5; tabela "Casamento e preço (fase 5)" do
`medir`, `measure.match_measures`; pontos de partida do levantamento de 05/12, seções 3 e
5):

- **Casamento errado, sem base e preço com problema**: as taxas ponderadas de B, sobre as
  linhas que continuam publicadas e iguais. A linha publicada com o aviso
  `unitario_corrigido_pelo_pdf` conta como **mudada** (caso 2): o preço dela deixou de
  ser o do PNCP e o veredito antigo não vale.
- **Linhas "total como unitário" publicadas sem correção**: `export_rows` com
  `price_check = total_como_unitario` sem o aviso `unitario_corrigido_pelo_pdf`.
- **Linhas de locação publicadas como compra**: `export_rows` (fora `camera_corporal`, que
  aceita locação) cujo preço tem alguma ligação única com `price_check = mensal_x_n`.
- **Preços fora da faixa sem conferência**: `export_rows` de categoria com faixa em
  `[matching]` (hoje só `viatura`: abaixo de 20 mil ou acima de 2 milhões) e `price_check`
  diferente de `igual` e de `total_como_unitario`.
- **Linhas de fornecedor não vencedor**: `export_rows` ligado a `itens_resultados` com
  `is_winner` falso.
- **Linhas de PDF que são a ligação única de dois itens**: entre as ligações já
  conferidas (`price_check` preenchido), linhas com ligação única de preços de
  fornecedores diferentes (raiz do CNPJ) ou de preços que diferem em mais de 0,5%. Itens
  gêmeos (mesmo fornecedor e preço) podem dividir a linha e não contam.
- **Linhas publicadas com preço não conferido e sem aviso**: `price_check` diferente de
  `igual` sem `unitario_corrigido_pelo_pdf` nem `sem_preco_no_pdf` (o "Pronto quando" da
  fase).
- **Linhas certas da auditoria B que saíram**: o `medir` imprime as duas contas. A conta
  **com peso** (soma dos pesos das certas que saíram ÷ soma dos pesos das certas) estima a
  parte da entrega; a **sem peso** é a parte da amostra, que exagera de propósito os
  estratos fracos (modelo e sem fornecedor entram inteiros). A meta de 1% foi escrita
  sobre a conta sem peso, e é ela que decide. A linha que saiu e está `andando` ou
  `esperando` (espera o código da etapa paga ou a releitura do PDF) conta como saída até
  voltar: ao anotar a medida, separar as retidas de vez das que esperam.
- **Preços com três sinais batendo e não casados**: não sai do `medir`. É o script
  `avulsos/fase5/tres_sinais.py` (preço-alvo dentro do escopo, não casado, com alguma
  linha de mesmo fornecedor, mesmo preço e descrição parecida num documento lido da
  compra).
- **Ensaio** (`avulsos/fase5/ensaio.py`): roda a parte sem custo da `casar` e a `publicar`
  dentro de uma transação, mede e desfaz. Com `--base` desliga as regras da fase 5: é o
  que as regras antigas dariam no banco de hoje, e separa o efeito da fase do efeito de
  o casamento não rodar desde a fase 4.

**Medidas do código e da descrição** (fase 6; tabela "Codigo do catalogo e descricao
(fase 6)" do `medir`, `measure.code_measures`; pontos de partida do levantamento de 05/12,
seções 4, 6 e 7, e de `export_rows` de 2026-12-08 antes da fase):

- **Código com atributo contraditório**: a taxa ponderada de B, só nas linhas que
  mantiveram o código julgado. É medição curta: diz quanto do erro antigo saiu, não a
  taxa nova (o código genérico que entrou no lugar não tem veredito; fase 8, `B2`).
- **Linhas com código que contradiz a descrição, sem aviso**: o conferidor de atributos
  roda de novo sobre toda linha de `export_rows` de categoria com família; conta a que tem
  contradição e não leva `codigo_generico` nem `codigo_nao_conferido`. Partida 3.175.
- **Quanto o conferidor enxerga** (`avulsos/fase6/calibra.py`, sobre as linhas de B com o
  código julgado): das 135 `atributo_contraditorio` com texto, acusa 94 (70%); das 549
  `ok`, acusa 73 (13%), quase todas por potência diferente que o revisor deixou passar. O
  que ele não vê pede conhecer a marca (o PDF diz "Onix 1.0" e o código é 1.6) ou carga
  e PBT de caminhão.
- **Descrições idênticas com códigos diferentes**: grupos de `export_rows` com a mesma
  categoria e a mesma descrição específica normalizada e mais de um código. Partida 57.
- **Linhas sem tipo de comparação**: `export_rows.tipo_comparacao` vazio.
- **Linhas com código genérico**: aviso `codigo_generico` ÷ linhas. Declarado, sem meta.
- **Trava da enriquecida** (`avulsos/fase6/calibra_enriquecida.py`): das 13 linhas de B
  com `enriquecida = inventa` e texto, a trava segura 6; das 691 `ok`, segura 28 (parte é
  o "tipo deduzido do nome comercial", que o plano manda não publicar).
- **Ensaio** (`avulsos/fase6/ensaio.py`): o que a `publicar` gravaria, sem gravar; `--base`
  desliga a fase 6.

### 5. Reproduzir os números de 05/12

Os scripts estão em `avulsos/auditoria/` desde a fase 0 (`q.py` é o auxiliar de consulta,
só leitura; `tallyB.py` e `tally.py` somam os vereditos; `build.py`, `build2.py` e
`prep*.py` montaram as amostras; `carrega_vereditos.py` fez a carga no banco). Os dados
continuam em `data/export/auditoria_2026-12-05/`; `scripts/rows.pkl` tem as 9.091 linhas
religadas ao preço, ao documento e à linha do PDF.
