# Fase 1: esqueleto de ponta a ponta

## Resumo para o Diego

Juntar todas as peças atrás de um comando só, que vai do PNCP até a tabela final. Ainda
com a qualidade de hoje: o ganho é ter o caminho inteiro num lugar e uma régua para medir
as próximas correções. A prova é o comando refazer, sozinho, a entrega de 29/11 (9.091
linhas). Custo: nenhum, se nada novo for lido. **Situação: pronta em 2026-12-05** (o
resultado está no `ESTADO.md`).

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 0 pronta: `categories` e `audit_verdicts` existem, `avulsos/` existe, árvore limpa.
- Guardar uma cópia da entrega de referência: `data/export/entrega/` (não sobrescrever).
- Não chamar API paga nesta fase: rodar com o que já está no banco.

# Detalhe (para o agente)

**Objetivo:** `atualizar` roda as oito etapas em ordem, com a lógica que já existe, e
termina numa tabela de exportação. A qualidade ainda é a de hoje; o que muda é que o
caminho inteiro passa a existir num lugar só e a ser medido.

## Ponto de partida

As peças existem, mas cada uma é chamada à mão e na ordem que a pessoa lembrar:
`atas`, `contratos`, `scripts/baixar_itens.py`, `prever-itens`, `detalhar`,
`baixar-arquivos`, `extrair-itens --lote` e `--coletar`, `casar-itens` e `--modelo`,
`classificar-catalogo`, e por fim `monta_pacote.py`, que depende de decisões gravadas por
subagentes numa conversa.

## Entregas

1. **Contrato de etapa.** Cada etapa é uma classe pequena com três coisas: `pendentes()`
   (o que falta, lido do banco), `rodar()` (processa e grava) e `resumo()` (contagens e
   custo). Sem estado fora do banco. As classes de hoje (`Collector`, `Detailer`,
   `FileDownloader`, `ItemMatcher`, `ModelMatcher`, `CatalogClassifier`) ficam por baixo.
2. **Comando `atualizar`**, com `--ate` e `--so`. As etapas 5 a 8 recebem a lista de
   categorias ativas e filtram **por item**, não por compra.
3. **Etapas que esperam.** O lote do Gemini volta em até 24 h. A etapa envia, grava que
   está esperando e devolve a vez; na rodada seguinte coleta o que voltou. `atualizar`
   nunca fica parado esperando.
4. **Estado do preço.** Uma tabela `price_status` (uma linha por preço-alvo): etapa em que
   está, situação (`andando`, `publicado`, `retido`) e motivo quando retido (`fora de
   escopo: locação`, `sem documento com arquivo`, `não casou`, `preço diverge do PDF`...).
5. **Tabela de exportação** `export_rows`: as colunas do formato PLASEG mais categoria,
   chaves do preço e do documento, método do casamento, avisos de qualidade e a rodada que
   gravou. A etapa `publicar` substitui a linha quando algo dela muda. `exportar` só
   despeja essa tabela em XLSX e CSV.
6. **Regras do pacote dentro do pipeline.** O que `monta_pacote.py` fazia (piso de preço,
   unidade de locação, exigir arquivo, um documento por preço, filtro de preço absurdo)
   vira regra da etapa certa, lida do arquivo da categoria. As decisões dos subagentes já
   gravadas em `package_reviews` continuam valendo para as descrições que elas cobrem; o
   que for descrição nova entra com o código da etapa automática e aviso de confiança
   baixa, até a fase 6.
7. **`status` como funil** e **`medir`** com as metas do README, lendo o gabarito.
8. **Registro de rodada** em `collection_runs` (já existe): etapa, início, fim, contagens,
   custo em dólar.

## Metas

| Medida | Meta |
|---|---|
| `atualizar` na fatia viatura + não letal, do banco atual | reproduz as 9.091 linhas entregues, com diferença explicada linha a linha |
| Preços-alvo da fatia com estado e motivo | 29.309 de 29.309 |
| Segunda execução seguida de `atualizar` | não chama API paga e não altera nenhuma linha |
| Interrupção no meio de qualquer etapa | rodar de novo continua, sem repetir gasto |
| `medir` | imprime os números de partida do README (67% e 94%, que sem peso eram 58% e 81%; 44%, 3,4%, 19%) |
| Comandos no caminho principal | 5 |

## Fora desta fase

Corrigir regra de casamento, de extração ou de código. Aqui só se move e se liga.

## Riscos

- Reproduzir as 9.091 linhas exige trazer para dentro cada remendo de 29/11. O que não der
  para reproduzir fica listado com o motivo; não se inventa regra para forçar o número.
- Os comandos antigos continuam funcionando durante a fase (as outras sessões usam) e saem
  da ajuda só no fim dela.

## Pronto quando

- `uv run pncp-collector atualizar` termina; rodar de novo não altera nada nem gasta.
- `select count(*) from export_rows` perto de 9.091, com a diferença listada e explicada
  em `ESTADO.md`.
- `select count(*) from price_status` = preços-alvo das categorias ativas; nenhum `retido`
  sem `reason`.
- `uv run pncp-collector medir` imprime os pontos de partida do README do plano.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md` e `MAPA_DO_CODIGO.md` no que o código passou a fazer diferente.
3. `ESTADO.md`: mudar a situação da fase no painel, acrescentar a entrada no diário
   técnico (molde lá) e atualizar "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
