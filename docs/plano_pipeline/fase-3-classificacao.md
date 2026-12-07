# Fase 3: classificação com escopo

## Resumo para o Diego

Hoje, de cada 100 itens que o sistema chama de "viatura", só 44 são compra de veículo; o
resto é seguro, locação, peça. Esta fase ensina o sistema a separar isso logo no começo,
antes de gastar com PDF. Meta: 85 de cada 100. Custo: nenhum (o
treino usa as decisões que já temos). A previsão do banco inteiro leva cerca de 1 hora.
A fase fecha com a medição curta; a conferência linha a linha do que mudou fica para a
conferência final (fase 8).

**Situação (2026-12-07): pronta, falta a conferência final.** O sistema agora marca em
cada item a natureza dele (compra, locação, serviço, seguro, peça, usado) e cada classe
diz qual natureza quer. Nada é descartado por ser locação: fica marcado, e uma classe
"locação de veículo" poderá ser criada depois. Os números medidos estão no `ESTADO.md`.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 1 pronta (`medir` funciona). A fase 2 não é pré-requisito.
- Confirmar que nenhuma outra sessão está gravando em `itens.predicted_*`.
- Separar o teste antes de treinar (regra do md5 em `GABARITO.md`, seção 3).
- Copiar `models/` para `models/backup-<model_id>` antes de qualquer treino.

# Detalhe (para o agente)

**Objetivo:** a etapa `classificar` passa a responder duas perguntas por item: de que
categoria é, e se é **aquisição do bem** (e não seguro, locação, manutenção, peça ou venda
de usado).

## Ponto de partida (seção 1 do levantamento)

- Dos 20.044 preços casados como `viatura`, 8.828 eram compra de veículo: **44%**. Em não
  letal, 742 de 986: 75%.
- O campo `material_ou_servico` do PNCP não é usado. Entre os casados de viatura, "serviço"
  deu 97% fora do escopo.
- Unidade (mês, hora, km) e preço (abaixo de R$ 5 mil) só entram como remendo na
  exportação: tiraram 4.079 preços depois de todo o gasto com PDF e casamento.
- A nota de interesse não separa (0,845 nos que saíram, 0,984 nos que ficaram).
- Há 15.471 decisões "dentro ou fora, e por quê" em `package_reviews`, nunca usadas como
  treino.

## Entregas

1. **Escopo como segunda saída.** Coluna `predicted_scope` em `itens` (`aquisicao`,
   `servico`, `locacao`, `peca`, `usado`, `indefinido`), ao lado da categoria. Interesse
   para as etapas seguintes = categoria de interesse **e** escopo `aquisicao`. Categorias
   que são serviço por natureza (`servico_selecao`) dizem isso no arquivo delas.
2. **Regras de escopo no arquivo da categoria**, aplicadas antes do modelo: campo
   material/serviço, unidades de locação, piso de preço estimado, palavras que denunciam
   seguro, peça e leilão. São as regras do pacote, trazidas para o começo do pipeline.
3. **Modelo de escopo treinado em `package_reviews`**, do mesmo tipo do classificador
   atual (texto + objeto da compra), com unidade, preço e material/serviço como entradas.
   Roda na CPU, sem custo.
4. **Correções pontuais medidas na auditoria:**
   - "Comercialização - Automóvel" e nomes de serviço parecidos que são compra (ao menos
     11 preços perdidos);
   - munição não letal em compra sem outro item-alvo, hoje fora da fatia (cerca de 20);
   - lançador 40 mm indo para `arma_fogo`; "projétil não letal ... borracha" indo para
     `outros`;
   - máquina, reboque avulso e triciclo saem de `viatura` pelo critério da categoria.
5. **O que fica na dúvida não é descartado**: escopo `indefinido` segue para o PDF, que é
   onde a dúvida se resolve (o órgão escreve "Automóvel" e o contrato diz o que é).
6. **Regra de não letal**: a classe que o órgão informa está errada com frequência. A
   categoria e o grupo finais (arma ou munição) são confirmados com a linha do PDF na
   etapa 7, não aqui.

## Metas

Medidas no gabarito (`package_reviews` + auditoria), com parte dele separada do treino.

| Medida | Hoje | Meta |
|---|---|---|
| Itens `viatura` + `aquisicao` que são compra de veículo | 44% | 85% |
| Itens não letais que são do escopo | 75% | 90% |
| Compras de veículo de verdade que o escopo derruba | não medido | no máximo 2% |
| Preços tirados por regra só na exportação | 4.079 | 0 (a regra age na etapa 3) |
| Preços descartados em silêncio por classe de serviço | 5.267 | 0 |
| PDFs que deixam de ser lidos na fatia (economia direta) | 0 | ao menos 40% dos 27.645 |
| Gabarito humano de 300 descrições | acerto 0,957 | não cai |

## Fora desta fase

Trocar o tipo de modelo. Rotular mais descrições no Jev (só se a meta não fechar com o que
já existe).

## Fica para a conferência final (fase 8)

- A conferência nova (`GABARITO.md`, seção 4) das linhas que entraram ou saíram da
  publicação por causa do escopo. Aqui valem o conjunto de teste e as linhas de B.
- Deixar no diário: quantas linhas de B ficaram "a conferir" e quantas saíram da
  publicação (com apontamento e certas), como o `medir` imprime.

## Riscos

- `package_reviews` foi decidido com a linha do PDF na frente; o classificador só vê o
  texto do PNCP. Parte do "fora" não é decidível aqui, e por isso existe o `indefinido`.
- O gabarito é de viatura e não letal. Para as outras categorias o escopo começa só com as
  regras, e o modelo vem quando a categoria passar pela fase 7.

## Pronto quando

- `medir`: "viatura que é compra de veículo" de 44% para 85% ou mais, no teste.
- `medir`: compras de verdade derrubadas pelo escopo em 2% ou menos.
- Validação humana de 300 descrições sem queda.
- Nenhum preço tirado por regra só na etapa `publicar`.
- `medir`: linhas certas de B derrubadas em 1% ou menos (regra de parada da fase 8,
  "Riscos": se passar, a fase não fecha).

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
