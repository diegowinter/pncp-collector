# Fase 5: casamento e preço

## Resumo para o Diego

Aqui saem os piores erros da entrega: caminhão a R$ 11 milhões (era o total de 19),
aluguel de carro entregue como compra, preço ligado ao documento errado. O sistema passa a
comparar o preço e a quantidade do PNCP com o que está escrito no PDF antes de publicar.
Meta: preço errado de 3,4% para 0,5%. Custo: centavos. A fase fecha com a medição curta
nas 817 linhas já conferidas; a conferência das linhas que mudaram fica para a
conferência final (fase 8).
Depende da sua resposta à pergunta 2 do painel (contrato que não descreve o item).
**Situação (2026-12-08): pronta, falta a conferência final.** O resultado está no painel
do `ESTADO.md`.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 1 pronta. Se a fase 4 já rodou, usar as `flags` dela; se não, a conferência de
  preço funciona sem elas.
- Ver no `ESTADO.md` a resposta à pergunta 2; sem resposta, vale o padrão (não publicar).
- Toda regra nova é medida também nas linhas certas de B (não derrubar o que está bom).

# Detalhe (para o agente)

**Objetivo:** a etapa `casar` só publica ligação que tem base, e confere preço e
quantidade do PNCP contra a linha do PDF antes de a linha seguir.

## Ponto de partida (seções 3 e 5 do levantamento)

- Na entrega: 0,6% de casamento errado e 1,4% sem base. O método principal (fornecedor +
  preço + número) não errou nenhuma em 180. O erro está nos métodos fracos: sem fornecedor
  e lote, 25 problemas em 142; só pela capa, 34 de 40 contratos sem lista de itens.
- "Fornecedor + número" aceita qualquer diferença de preço: de 110 revisadas, 48 tinham o
  preço certo. É por ela que entram os piores erros.
- Preço com problema em 3,4% da entrega: total como unitário (caminhão a R$ 11,49 milhões,
  que é o total de 19), locação mensal × 12 a 60 meses entregue como compra, vírgula
  deslocada no PDF.
- Quantidade nunca é conferida. Não letal casa bem pior que viatura (produto vizinho do
  mesmo fornecedor).
- 184 linhas de PDF ligadas como "única" a dois ou mais itens; um preço ligado a 482
  documentos. O export escolhe um por ordem fixa.
- Não casaram 8.279 preços; 136 deles com fornecedor, preço e descrição batendo.

## Entregas

1. **Conferência de preço em toda ligação.** Compara unitário e quantidade do PNCP com a
   linha do PDF e classifica: `igual`, `total como unitário` (PNCP = unitário × quantidade
   do PDF), `mensal × N` (razão 12, 24, 36, 48, 60), `vírgula deslocada` (razão 100 ou
   1.000), `diverge`. Só `igual` publica direto. Em `total como unitário`, publica-se o
   unitário do PDF com aviso. `mensal × N` volta para a etapa 3 como locação. O resto fica
   retido com o motivo.
2. **Limite em "fornecedor + número"**: sem preço compatível com alguma das explicações
   acima, a ligação vira `fraco`.
3. **Quantidade como sinal de conferência**, não só de desempate: quantidade diferente com
   preço igual rebaixa a confiança.
4. **Nível de confiança por ligação** (`forte`, `média`, `fraca`), gravado e levado para a
   tabela de exportação. Só `forte` e `média` publicam.
5. **Casamento pela capa**: só vale quando o documento descreve o item (objeto específico
   ou lista). Senão o preço fica `retido: documento não descreve o item` (decisão 3 do
   README).
6. **Regra de vizinho para não letal**, no arquivo da categoria: atributos que têm de
   bater entre PNCP e PDF quando os dois os trazem (calibre, agente, ativo ou inerte,
   capacidade).
7. **Uma linha, um item.** Linha de PDF não pode ficar como "única" para dois itens; a
   escolha do documento de cada preço segue critério escrito (confiança, depois documento
   com preço igual, depois o mais recente), não ordem de chave.
8. **Resgate dos que não casaram**: destravar os 136 com os três sinais batendo; mandar os
   `fraco` e os 643 "fornecedor e descrição fortes, preço diferente" ao modelo de texto com
   a conferência de preço na frente. A amostra dos 1.645 "não consta" passou para a
   fase 8, entrega 6.
9. **Outros avisos de preço na linha publicada**: fornecedor não vencedor (sai), vigência
   encerrada (aviso, não saída), unidade diferente de unidade, desconto percentual, placa
   ou chassi na descrição (bem identificado).

## Metas

Medidas nas 817 linhas da auditoria e nos 40 contratos de capa. Ao fechar a fase, as três
primeiras valem como "problemas antigos resolvidos" (linhas de B com apontamento que
saíram com o motivo certo ou continuam iguais); a taxa nova, com as linhas que mudaram,
é confirmada na fase 8.

| Medida | Hoje | Meta |
|---|---|---|
| Casamento errado na entrega | 0,6% | 0,2% |
| Casamento sem base na entrega | 1,4% | 0,3% |
| Preço com problema na entrega | 3,4% | 0,5% |
| Linhas "total como unitário" publicadas sem correção | 30 | 0 |
| Linhas de locação publicadas como compra | 32 medidas | 0 |
| Viaturas acima de R$ 2 milhões ou abaixo de R$ 20 mil sem conferência | 186 | 0 |
| Linhas de fornecedor não vencedor | 18 | 0 |
| Preços com três sinais batendo e não casados | 136 | 0 |
| Linhas certas da auditoria que a regra nova derruba | — | no máximo 1% |

## Fora desta fase

Refazer a extração (fase 4). Buscar o resultado de todos os itens da compra para acabar
com a assimetria apontada em 29/11 (o passo C de tudo são milhões de chamadas); fica
anotado como estudo, com a conferência de preço cobrindo o efeito.

## Riscos

- Apertar regra derruba linha certa. Por isso a última meta: toda regra nova é medida nas
  linhas que a auditoria deu como corretas.
- Reter o casamento pela capa tira cerca de 880 linhas da entrega atual. São linhas com
  preço certo e documento que não descreve o produto; é decisão sua.

## Pronto quando

- `medir`: casamento errado, sem base e preço errado, antes → depois.
- Consulta: nenhuma linha publicada com `price_check` diferente de `igual` sem aviso.
- `medir`: linhas certas derrubadas em 1% ou menos.
- Teste pequeno da parte paga: um lote do modelo de texto enviado e recolhido com a
  conferência de preço na frente (centavos, estimado antes).

## Fica para a conferência final (fase 8)

- Conferência nova (`GABARITO.md`, seção 4) das linhas que mudaram (casos 2 e 4).
- Amostra dos "não consta" e dos retidos por `diverge`: preço bom que ficou de fora.
- Deixar no diário: quantas linhas de B ficaram "a conferir", quantas saíram (com
  apontamento e certas) e a contagem de cada `price_check`.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md` e `MAPA_DO_CODIGO.md` no que o código passou a fazer diferente.
3. `ESTADO.md`: situação da fase no painel = "pronta, falta conferência final";
   entrada no diário técnico (molde lá), com a linha "Fica para a conferência final"
   dizendo o que desta fase a fase 8 precisa conferir (chaves, consultas, arquivos);
   atualizar "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
