# Lista de conferência e como cada meta é medida

## Resumo para o Diego

Para saber se uma correção melhorou de verdade, comparamos sempre com as mesmas respostas
certas. Temos quatro conjuntos: as decisões da entrega de 29/11, as 817 linhas conferidas
em 05/12, os PDFs conferidos em 05/12 e as duas amostras que você validou em novembro.
Este arquivo diz como cada número do plano é calculado, para toda sessão fazer a mesma
conta. Um aviso: três dos quatro conjuntos foram julgados por modelo, não por pessoa;
servem para comparar antes e depois, não como verdade absoluta.

## Detalhe (para o agente)

### 1. Os conjuntos

| Conjunto | Onde está | Tamanho | Quem julgou | Serve para |
|---|---|---|---|---|
| Decisões do pacote | tabela `package_reviews` | 15.471 | regra (3.878) e subagentes Sonnet (11.593) | escopo (fase 3); piso para código |
| Auditoria B (linhas entregues) | `data/export/auditoria_2026-12-05/out_B01..08.csv` + `B_keymap.pkl` | 817 | subagentes Sonnet, às cegas | escopo, casamento, preço, código, enriquecida, linha |
| Auditoria A (PDF x extração) | `out_A1..6.csv`, `out_A*_itens.csv`, `A_keymap.pkl` | 48 PDFs, 554 itens | idem | extração (fase 4) |
| Auditoria C (casamento pela capa) | `out_C1..4.csv`, `C_keymap.pkl` | 40 contratos | idem | casamento pela capa (fase 5) |
| Validação humana de itens | `docs/validacao/amostra_itens_2026-11-14.xlsx` | 300 descrições | Diego | classificador não pode piorar |
| Validação humana de capas | `docs/validacao/amostra_triagem_2026-11-13.xlsx` | 200 compras | Diego | histórico; não entra nas metas |

`data/` está fora do git: os arquivos da auditoria existem só neste PC. A fase 0 os
carrega em `audit_verdicts` (formato em `CONTRATOS.md`), e a partir daí o banco é a fonte.

**`package_reviews`.** `decision` em `viatura` (8.860), `arma_nao_letal` (554),
`municao_nao_letal` (189), `fora` (5.868). `source`: `regra`, `claude-sonnet-subagente`,
`claude-sonnet-subagente-retrabalho`. `reason` é texto livre com o motivo do `fora`
(ex.: "preço abaixo de 5 mil", "unidade MÊS", "retroescavadeira"). A chave é a descrição
(`review_key`), e `offers` lista os preços que ela cobre. Os 5.267 preços descartados por
classe de serviço **não** estão aqui: saem de `item_catalog_matches` (classe com
categoria de serviço) e contam como `fora`.

**Auditoria B.** Colunas: `id;escopo;casamento;preco;codigo;enriquecida;linha;obs`.
Valores de cada quesito em `instr_B.md`. Amostra estratificada pelo método do casamento;
os estratos e as populações estão em `scripts/tallyB.py` (função `strat`) e as taxas do
levantamento são ponderadas por estrato sobre as 8.209 linhas entregues com linha de PDF.
Ao carregar em `audit_verdicts`, gravar `stratum` e `weight` = população ÷ amostra do
estrato, para a conta ponderada sair de uma consulta.

**Auditoria A.** Um CSV por documento e um por erro (`instr_A.md`). Só PDFs de até 10
páginas. A fase 4 acrescenta 40 PDFs longos.

**Auditoria C.** `instr_C.md`. Vereditos: `confirma`, `confirma_sem_preco`, `outro_item`,
`objeto_generico`, `inconclusivo`.

### 2. Limites conhecidos

- Vereditos de modelo. Erro do revisor existe e não foi medido contra pessoa.
- `package_reviews` tem erro de código (19% com atributo contraditório): **não** medir
  código por concordância com ele. Para escopo ele é bom (a auditoria achou 0,3% de
  escopo `fora` entre os entregues).
- Em B, "existe código melhor" está subcontado: os revisores leram 128 de 766 linhas do
  catálogo de viaturas.
- Tudo é de viatura e não letal. Categoria nova ganha lista própria no piloto (fase 7).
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
| Linhas sem nenhum apontamento (58%) | Em B, ponderado: linhas com os seis quesitos `ok` ÷ total. Depois de uma correção, conta como "sem apontamento" a linha que continua publicada e cujo problema apontado foi consertado (regra da seção 4) |
| Certas em escopo, casamento e preço (81%) | Em B, ponderado: os três quesitos `ok` |
| Casamento errado (0,6%) e sem base (1,4%) | Em B, ponderado: `casamento` = `errado`; `casamento` = `sem_base` |
| Preço errado na entrega (3,4%) | Em B, ponderado: `preco` diferente de `ok` |
| Código com atributo contraditório (19%) | Em B, ponderado: `codigo` = `atributo_contraditorio` |
| Enriquecida inventa / vazia | Em B, ponderado: `enriquecida` = `inventa`; = `vazia` |
| Linhas certas que a regra nova derruba | Linhas de B com os três quesitos essenciais `ok` que deixaram de estar em `export_rows` ÷ linhas de B com os três `ok` |
| Preços que somem sem motivo | Preços-alvo de categoria ativa sem linha em `price_status`, ou `retido` sem `reason` |
| Documentos com erro de item | Em A: documentos com `faltando + inventados + erros_valor + erros_qtd > 0` ÷ documentos |
| Medidas de base inteira (conta que não fecha, linhas "não é item", atas sem fornecedor) | Consulta direta em `file_extractions`; as consultas de 05/12 estão em `auditoria_2026-12-05/scripts/an*.py` e `a*.sql` |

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

**Conferência nova** (fim de cada fase 3 a 6): as linhas dos casos 2 e 4 que mudaram, mais
100 linhas novas sorteadas de `export_rows` (estratificadas pelo método), julgadas por
subagente Sonnet com `instr_B.md` (com a correção: mandar ler o catálogo em partes).
Os vereditos entram em `audit_verdicts` com `audit = "B2"`, `"B3"`... e a meta da fase é
recalculada com eles. Sem conferência nova, a fase só pode declarar "problemas antigos
resolvidos", não a taxa nova.

`medir` imprime, para cada meta: ponto de partida, valor atual, meta, e de qual conjunto
veio. Quando o valor depende de conferência nova ainda não feita, imprime "a conferir".

### 5. Reproduzir os números de 05/12

Os scripts estão em `data/export/auditoria_2026-12-05/scripts/` (`q.py` é o auxiliar de
consulta, só leitura; `tallyB.py` e `tally.py` somam os vereditos; `build.py`, `build2.py`
e `prep*.py` montaram as amostras). `rows.pkl` tem as 9.091 linhas religadas ao preço, ao
documento e à linha do PDF. São descartáveis: a fase 0 os move para `avulsos/auditoria/`.
