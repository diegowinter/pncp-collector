# Pontos de falha do ciclo viatura + não letal (auditoria de 2026-12-05)

Levantamento feito sobre os RESULTADOS de cada etapa do ciclo de 28 e 29/11/2026 (banco
local e pacote entregue), para servir de pauta de correção. Complementa
`docs/OBSTACULOS_CICLO_2026-11-29.md`: aquele registra o que foi visto durante a rodada;
este mede, e inclui o que lá ficou como "não verificado" e o que não tinha aparecido.

Nada foi corrigido. Nenhum dado do banco foi alterado.

## Como foi medido

1. **Cruzamento dos dados do banco**: as 9.091 linhas da entrega foram religadas ao preço,
   ao documento e à linha do PDF de origem; o funil inteiro foi recontado.
2. **Revisão cega de 817 linhas entregues** por subagentes Sonnet (8 lotes), em amostra
   estratificada pelo método do casamento. Cada linha recebeu veredito em 6 quesitos:
   escopo, casamento, preço, código, descrição enriquecida e qualidade da linha do PDF. As
   taxas abaixo são ponderadas pelo tamanho de cada estrato e valem para as 8.209 linhas
   que têm linha de PDF.
3. **Conferência de 48 PDFs contra a extração** (554 itens, número por número).
4. **Conferência de 40 ligações feitas só pela capa do contrato**, abrindo o PDF.

Limites: os PDFs conferidos têm até 10 páginas (a leitura paginada não funciona neste
ambiente), então tabela longa não foi testada; os revisores leram só o começo do catálogo
de viaturas (128 de 766 linhas), então "existe código melhor" está subcontado; os vereditos
são de modelo, não de pessoa. O material fica em `data/export/auditoria_2026-12-05/`
(lotes, instruções, vereditos `out_*.csv` e os scripts de medição).

## Funil medido

| Passo | Preços |
|---|---|
| Preços-alvo da fatia (viatura 28.086, não letal 1.223) | 29.309 |
| Casados (fase 7) | 21.030 |
| Descartados sem revisão por classe de serviço (fase 8) | 5.267 |
| Avaliados (regra + subagentes) | 15.763 |
| Fora por regra (preço < R$ 5 mil, unidade de locação) | 4.079 |
| Fora por subagente | 2.114 |
| Dentro e não entregue (sem arquivo, filtro de preço) | 481 |
| **Entregues** | **9.091** |

Das 817 linhas entregues revisadas, 58% não receberam nenhum apontamento e 81% estão
certas no essencial (escopo, casamento e preço).

---

## 1. Classificação dos itens (fase 5)

**1.1 Precisão de 44% em viatura.** Dos 20.044 preços casados como `viatura`, 8.828 eram
compra de veículo. Em não letal, 742 de 986 (75%). O que entrou indevidamente, entre os
casados de viatura:

| O que era | Preços |
|---|---|
| Classe de serviço na fase 8 (seguro 3.821, locação 442, manutenção 191, transporte ~460) | 5.267 |
| Preço abaixo de R$ 5 mil (peça, serviço avulso, seguro por veículo) | 2.950 |
| Unidade de locação (mês, hora, km) | 1.129 |
| Máquina (trator, retroescavadeira, carregadeira) | 464 |
| Venda de usado / leilão | 306 |
| Seguro, locação e serviço que passaram das regras | 436 |
| Vago demais para saber | 179 |
| Peça ou acessório | 159 |
| Reboque ou implemento avulso | 123 |
| Triciclo, quadriciclo, ciclomotor | 63 |

**1.2 Sinal grátis ignorado.** O campo `material_ou_servico` do PNCP já separa boa parte:
entre os casados de viatura, `S` deu 6.554 fora e 222 dentro (97% fora); `M` deu 8.606
dentro e 4.662 fora. O classificador não usa esse campo, nem unidade, nem preço.

**1.3 A nota do classificador não separa.** Interesse médio previsto: 0,845 nos que saíram
e 0,984 nos que ficaram. Subir o limiar não resolve.

**1.4 Erros que SOBRARAM na entrega** (revisão cega): escopo `fora` em 0,3% (cerca de 27
linhas) e `dúvida` em 1,1% (cerca de 87). Quase tudo é locação mensal (ver 5.2) e veículo
especial (cesto aéreo, hidrojato, motorhome-lavanderia, castramóvel, UTV).

**1.5 Não letal: a classe que o órgão informa está errada.** O PNCP diz "Projétil não
letal" ou "Granada" e o documento traz lançador 40 mm, cartucho calibre 12 ou outra
variante. O texto do PNCP sozinho não sustenta nem grupo nem código.

**1.6 Falsos negativos (o que o classificador deixou passar).** Sondagem em 8% do banco:
veículo com descrição direta, unidade e estimado acima de R$ 40 mil: 13 fora em 742 (2%).
Em não letal, o que ficou fora da fatia com preço válido é quase todo ruído de regex, mas
há perda real: cerca de 20 munições não letais classificadas como `municao` em compras sem
outro item-alvo (a fatia só puxa `municao` de compra que já está nela), lançador 40 mm
classificado como `arma_fogo`, e "Projétil não letal ... borracha" como `outros`.

**1.7 Compra de veículo cadastrada com nome de serviço.** "Comercialização - Automóvel /
Caminhão / Utilitário" (nome de CATSER) com preço de veículo: ao menos 11 preços perdidos
no descarte por classe de serviço. Dos 5.267 descartados, só 39 parecem suspeitos; o
descarte está quase todo certo.

**1.8 A regra de R$ 5 mil e de unidade** (4.079 preços) foi conferida por amostra: não
achei exclusão indevida relevante. Continua sendo remendo de export, não de classificador.

---

## 2. Extração dos PDFs (fase 6)

**2.1 Onde o documento é limpo, a extração é boa.** Em 48 PDFs e 554 itens: nenhum item
faltando; em 15.798 de 16.971 contratos comparáveis (93%) a soma dos itens extraídos bate
com o valor global da capa. As tabelas quebradas entre páginas saíram certas.

**2.2 Erros encontrados na conferência** (9 de 48 documentos com erro de item):

| Erro | Onde | Quanto |
|---|---|---|
| Tabela de "secretarias participantes" lida como itens | 1 ata | 14 linhas inventadas |
| Coluna "preço de mercado" no lugar de "preço registrado" | 1 ata | 10 de 56 valores |
| Total (`vt`) que o PDF não traz, calculado com conta errada | 1 ata | 12 de 55 |
| Valor mensal de 5 veículos como unitário (tabela mensal + 12 meses) | 1 contrato de locação | 1 |
| Quantidade deslocada uma linha | 1 ata | 6 de 35 |
| Quantidade ausente (empenho SIAFI) | 1 empenho | 5 de 5 |
| Fornecedor não extraído, inclusive ata de detentora única | 7 documentos | 7 de 48 |
| OCR ruidoso copiado para a descrição | 1 documento | 5 itens |

**2.3 Medido na base inteira (117.131 itens):**
- 2,1% dos itens com valor unitário × quantidade ≠ total (2.457); 687 deles com razão 12
  (valor mensal contra total anual) e cerca de 180 com razão 100 ou 1.000 (vírgula deslocada);
- 10,7% sem quantidade, 10,8% sem unidade, 5,7% sem número de item, 4,9% só com total;
- 1.173 contratos (7%) em que a soma dos itens NÃO bate com a capa: 404 abaixo da metade
  (lista incompleta ou parcial), 588 acima (itens de outro fornecedor, ata inteira no
  contrato, total repetido);
- 889 documentos com número de item repetido; 236 com linha idêntica repetida (18 com dez
  ou mais repetições);
- 284 linhas que não são item ("Valor que se empenha para...", "restos a pagar", número
  de processo com valor);
- 5,8% das descrições com até 15 caracteres.

**2.4 Fornecedor.** 1.319 atas (17%) e 1.553 contratos (8%) sem fornecedor no documento;
250 atas sem fornecedor nem no documento nem em nenhum item (não casam por fornecedor).
376 contratos em que o fornecedor do PDF difere do da capa (arquivo de outro contrato, ou
CNPJ lido com um dígito trocado: a conferência achou dois casos assim).

**2.5 Documentos perdidos.** 97 respostas cortadas no teto de tokens foram descartadas
inteiras: são justamente as atas mais longas. 104 bloqueios "recitation", 20 "invalid
argument", cerca de 100 PDFs acima de 18 MB, 562 arquivos que não são PDF. Nenhum reenviado.

**2.6 Tipo de documento.** 1.305 "só valor global" e 617 "outro documento". Em 3 de 40
conferidos, "outro documento" era extrato de contrato com objeto, contratado e valor. Há
termo aditivo que repete os 60 itens da ata original (risco de duplicar), nota de empenho
cadastrada como contrato e PDF com a cauda de outra ata.

**2.7 Linha extraída que não descreve produto**, vista na entrega: 0,9% `não é item`
("Item 06", "GRSS-601/Vermelha", "VMISEA - GERAL", texto de empenho), 0,6% só atributos
sem o nome do produto ("Airbags dianteiros (2)..."), 1,2% truncada, 1,1% suja de OCR.
Cada cor de uma granada vira uma linha com o código do modelo no lugar da descrição.

**2.8 Descrição específica pior que a do PNCP.** Quando a linha do PDF é vaga, ela
substitui um texto rico do portal (o pacote usa "PDF, senão PNCP", nunca compara). O campo
`marca` existe em 54% das linhas e não entra na descrição.

---

## 3. Casamento item × ata/contrato (fase 7)

**3.1 Erro por método, nas linhas entregues** (revisão cega):

| Método | Linhas na entrega | Amostra | Errado | Sem base |
|---|---|---|---|---|
| fornecedor + preço + número | 5.382 | 180 | 0 | 3 |
| fornecedor + preço + descrição | 2.106 | 120 | 1 | 0 |
| fornecedor + número (preço diferente) | 314 | 110 | 4 (+2 parcial) | 2 |
| modelo de texto | 133 | 133 | 3 | 1 |
| item único / quantidade | 132 | 132 | 3 (+1 parcial) | 5 |
| sem fornecedor (preço + número/descrição) e lote | 142 | 142 | 12 | 13 |
| só pela capa do contrato | 882 | 40 (PDF) | 3 | 4 |

Estimativa na entrega: 0,6% de casamento errado (cerca de 47 linhas) e 1,4% sem base
(cerca de 114) entre as linhas com PDF. A suspeita registrada em 29/11 sobre o sinal
"+número" não se confirmou no método principal; o erro está concentrado nos métodos
fracos.

**3.2 Não letal casa pior.** Errado ou sem base: 19 de 100 em arma não letal e 10 de 53
em munição, contra 18 de 664 em viatura. Padrão: produto vizinho do mesmo fornecedor e
faixa de preço (efeito moral × lacrimogênea, calibre 12 × 37/40 mm, spray × espuma,
cartucho ativo × inerte de treino, 15+1 × 20+1 lugares).

**3.3 Casamento pela capa (882 linhas, 9,7% da entrega).** Em 40 conferidos: 5 confirmados
com preço; 28 confirmados sem preço (o contrato é do item, mas o PDF não traz unitário nem
especificação: o link entregue não descreve o produto); 3 errados (contrato de show
artístico, locação mensal, serviço de mudança); 3 de objeto genérico ("aquisição de
viatura"); 1 inconclusivo. Em 34 dos 40 o PDF não tem lista de itens. Contrato de vários
objetos (hatch + 7 lugares, veículo + EPIs) casa pelo global sem isolar o item.

**3.4 "fornecedor + número" aceita qualquer preço.** A regra exige número e descrição
parecida e ignora o tamanho da diferença. Nas 110 revisadas, só 48 tinham preço certo: é
por aí que entram total de lote, locação mensal e vírgula deslocada (seção 5).

**3.5 Quantidade nunca é conferida.** PNCP e PDF divergem em quantidade em cerca de 10
linhas a cada 105 revisadas, mesmo com preço igual. É sinal barato de item vizinho ou de
documento parcial, e hoje só serve para desempatar.

**3.6 Ligações múltiplas.** 184 linhas de PDF ligadas como "única" a dois ou mais itens
diferentes (339 preços); 605 preços com duas ou mais linhas no mesmo arquivo; 124 preços
cujas linhas em documentos diferentes não se parecem entre si; um preço ligado a 482
documentos. O export escolhe um por ordem fixa.

**3.7 O que não casou** (8.279 preços-alvo):
- 3.961 sem nenhuma linha extraída nos documentos da compra (1.660 sem documento lido;
  o resto, documento sem lista de itens);
- 3.125 com documentos lidos e nenhuma linha parecida;
- 136 com fornecedor + preço + descrição batendo e mesmo assim não casados (75 presos em
  "grupo", 33 em "sem preço igual", 20 dados como "não consta" pelo modelo, 8 fracos);
- 227 com preço + descrição batendo e fornecedor ausente ou diferente;
- 643 com fornecedor e descrição fortes e preço diferente.

Aplicando a precisão de 44%, algo como 3.500 preços de veículo de verdade ficaram no
caminho, a maior parte por falta de lista de itens no documento, não por regra.

**3.8 Etapa com modelo.** 1.645 "não consta" não foram conferidos; pela medição acima, ao
menos 117 deles tinham linha candidata forte. Os `fraco` criados pela correção de 29/11
não voltam ao modelo.

---

## 4. Catálogo CATMAT/CATSER (fase 8 e código final)

**4.1 A fase 8 automática contra o código final**, nas linhas entregues: mesma classe em
65%; mesmo item em 11%; sem item em 38%; classe diferente em 33%. Para item, a etapa
automática não serve.

**4.2 Código final com atributo contraditório: 19% (± 4) das linhas entregues**, cerca de
1.560. É o erro mais frequente da entrega. O item do catálogo tem atributos fixos e o
revisor de 29/11 escolheu "o mais próximo": potência abaixo do mínimo pedido, cilindrada,
combustível (híbrido × flex), câmbio, tração, número de lugares, carroceria.
Casos sistemáticos, com linhas na entrega:

| Código | O que afirma | Linhas |
|---|---|---|
| 320118 | moto cross, ano 2005/2006, 14 cv | 141 |
| 318890 | moto, 5 marchas (usado em automática) | 123 |
| 613906 | apontado 4 vezes na amostra | 199 |
| 430272, 350612, 466202, 602246 | sedan / van / pick-up com potência ou tração fixas | 344 |

Há códigos com "ano de fabricação 2005" ou "2007" em veículo 2025/2026.

**4.3 Outros erros de código** (estimativa na entrega): genérico "NOME: ..." 2,9% (381
linhas contadas no total); existe código melhor 2,6% (piso, ver limites); classe errada
0,3% (ambulância como pick-up, picape como furgão, munição fumígena como granada).

**4.4 Mesma coisa, classes diferentes.** O catálogo tem classes irmãs e a entrega espalha
o mesmo tipo: sedan em AUTOMÓVEL (237) e VEÍCULO TRANSPORTE PESSOAL (178); van de
passageiros em três classes (147, 104, 86); minivan em três; micro-ônibus em três; caminhão
basculante em duas; tonfa em BASTÃO (42) e TONFA (22). Agrupar preço por classe ou por
código fragmenta a pesquisa.

**4.5 Mesma descrição, códigos diferentes.** 57 descrições específicas idênticas com mais
de um código (258 linhas). "Automóvel" aparece com 19 códigos, inclusive de pick-up: o
código foi escolhido pelo objeto do documento, que não está na linha entregue. O ônibus
rural escolar ORE 1, 2 e 3 recebeu três códigos trocados entre si.

**4.6 Código mais específico que o texto.** Quando a descrição é vaga ("Conforme TR", só
o modelo), o código atribuído afirma atributos que nenhum texto dá.

**4.7 Catálogo.** Segue o arquivo de 03/07/2026; a validade dos códigos entregues contra
o catálogo atual não foi conferida.

---

## 5. Preço (não estava no levantamento de 29/11)

Estimado nas linhas com PDF: 3,4% com problema de preço (cerca de 280 linhas). Por tipo,
contando também a medição direta em todas as linhas:

**5.1 Total lançado como unitário.** O órgão cadastra quantidade 1 e o total do lote no
PNCP; o PDF mostra o unitário. 30 linhas medidas (0,3%). São os maiores valores da
entrega: caminhão basculante a R$ 11,49 milhões (19 unidades), ambulâncias a R$ 5,3 a 5,8
milhões, minivan a R$ 1,32 milhão (80 unidades). Das 46 viaturas acima de R$ 2 milhões,
boa parte é isso.

**5.2 Locação entregue como aquisição.** PNCP = valor mensal do PDF × 12, 24, 36, 48 ou
60: 32 linhas medidas, mais as de valor baixo sem PDF para provar (carro 0 km a R$ 36 mil
= 3.000 × 12; pick-up a R$ 7 a 15 mil). Há 140 viaturas abaixo de R$ 20 mil na entrega.
Inclui locação com motorista, manutenção e seguro.

**5.3 Vírgula deslocada na extração.** 12 linhas em que o PDF vale 1/100 ou 1/1.000 do
homologado (225 × 22.500; 14.990 × 1.499.000). O preço entregue é o do PNCP e está certo;
o erro é da fase 6, e passou porque "fornecedor + número" não olha preço.

**5.4 Preço do PDF diferente sem explicação.** 1,8% (cerca de 150 linhas): de 0,2% a 30%
de diferença, quase sempre com quantidade também diferente (lance final, reajuste, ou item
vizinho). 132 linhas com linha de PDF sem preço nenhum.

**5.5 Outros.** Item julgado por desconto percentual (unidade "Peça (Desconto%)", moto a
R$ 193.500); unidade diferente de "unidade" em 119 linhas (lote 19, serviço 13, kit 9,
"embalagem 90", "vlglobal"); quantidade absurda no PNCP (4.000, 40.000, 261.876).

**5.6 Resultado não vencedor.** 18 linhas de fornecedor que não venceu; o item de 15
preços é um "hatch ou sedan" a R$ 36.000 com 14 não vencedores (e é locação: 3.000 × 12).

**5.7 Vigência.** 2.788 linhas (31%) com fim de vigência anterior a 29/11/2026; 7 com data
de resultado inválida (ano 1 ou 1900); 148 sem UF.

**5.8 Bem identificado.** 993 linhas trazem placa, chassi ou renavam na descrição
específica (registro de unidade entregue ou bem usado) e 63 citam seminovo ou usado.

---

## 6. Descrição enriquecida

- **Inventa** em 2,4% (cerca de 190 linhas): deduz o tipo pelo nome comercial ("SUV" para
  Duster, "minivan", "trail"), ou cria o produto a partir de um código de modelo ("dardos
  energizados", "efeito moral com sete estampidos").
- **Perde o essencial** em 1,0%: omite sedan, cilindrada, gás lacrimogêneo, ou motorista e
  manutenção de uma locação.
- **Vazia de sentido** em 0,8%: "Cor branca", "Violeta", "Item 12", "Sem descrição do
  produto no documento", quando a específica é só um código.
- 873 linhas com 395 caracteres ou mais (cortadas mecanicamente no fim).
- Não foi achada marca na enriquecida.

---

## 7. Montagem do pacote

- **Descarte silencioso por classe de serviço**: 5.267 preços saíram sem revisão, apoiados
  numa etapa (fase 8) que erra a classe em um terço dos casos. Aqui deu certo quase sempre
  (seção 1.7), mas é uma decisão irreversível tomada pela etapa mais fraca.
- **Duas fontes de decisão**: 1.285 preços foram redecididos no retrabalho com a linha do
  PDF e o objeto; os outros 7.800 foram decididos por descrição distinta, sem o objeto.
  Decisões de lotes diferentes não foram reconciliadas (seção 4.5).
- **Linha repetida**: o mesmo item entra mais de uma vez por resultado não vencedor, por
  cor do produto e por termo aditivo que repete a ata.
- **Filtro de preço** por 20 vezes a mediana da classe não pega nada do que a seção 5
  descreve, porque a classe mistura produtos (seção 4.4).

---

## 8. Ordem sugerida de correção, pelo que mais pesa

1. **Preço** (seção 5): comparar preço e quantidade do PNCP com a linha do PDF antes de
   exportar; marcar total-como-unitário, mensal × N e vírgula deslocada. É barato e tira
   os piores erros da entrega.
2. **Classificador** (seção 1): usar `material_ou_servico`, unidade e preço; retreinar com
   as decisões gravadas. Tira mais da metade do volume inútil das etapas pagas.
3. **Código** (seção 4): não aceitar item do catálogo com atributo que contradiz a
   descrição; preferir o genérico da classe a um específico errado; decidir o que fazer
   com as classes irmãs.
4. **Casamento** (seção 3): limitar a diferença de preço em "fornecedor + número"; usar
   quantidade como conferência; rever os métodos sem fornecedor e o casamento pela capa
   (exigir que o PDF descreva o item); regra própria para não letal.
5. **Extração** (seção 2): validar a linha (tem nome de produto? a conta fecha? a soma
   bate com a capa?); recuperar os 97 documentos cortados; capturar o fornecedor.
6. **Enriquecida** (seção 6): não gerar quando a específica não descreve produto; proibir
   dedução por nome comercial.
