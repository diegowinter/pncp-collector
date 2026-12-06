# Fase 2: coleta incremental

## Resumo para o Diego

Fazer o sistema buscar no PNCP só o que é novo, em vez de varrer tudo de novo a cada vez.
Os contratos estão parados desde 24/09: esta fase também recupera esse atraso.
Custo: nenhum (o PNCP é grátis). A fase fecha com a medição curta; a comparação longa
(30 dias contra uma varredura completa) fica para a conferência final (fase 8).

**Situação (2026-12-06):** pronta, falta a conferência final. O PNCP tem uma busca por
data de atualização, e é ela que o sistema usa agora, para atas e contratos. Atas e
contratos estão em dia; nos três dias de amostra a busca nova não perdeu nada. O que foi
medido e o que ficou diferente do plano está no `ESTADO.md`, na entrada da fase 2.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 1 pronta: `atualizar --ate precos` roda.
- Medir antes de decidir a estratégia de atas (entrega 2): três dias de amostra, anotar
  as chamadas e o que cada alternativa perde.
- A recuperação do atraso é longa: rodar em segundo plano e não segurar a sessão.

# Detalhe (para o agente)

**Objetivo:** as etapas grátis (`capas`, `itens`, `classificar`, `precos`) trazem só a
diferença desde a última rodada, sem deixar registro de fora.

## Ponto de partida

- Os contratos estão parados em **24/09/2026** (data de publicação mais recente no banco).
- A varredura refaz todas as chamadas: 400 dias de contratos e 455 de atas a cada rodada.
  Um dia de contratos leva minutos; um dia de atas não fechava em 9,5 minutos.
- Contrato aparece só no dia da publicação, então dia antigo pode ser pulado. Ata é
  filtrada por vigência: uma ata assinada depois, com vigência retroativa, passa a
  aparecer em dia já coletado. Pular dia de ata perde registro.
- O passo B (itens) já é por compra pendente, mas mora num script. `prever-itens` já só
  toca item sem previsão do modelo atual. O passo C já só busca o que falta.

## Entregas

1. **Contratos por diferença.** Coleta do último dia completo até ontem, mais uma cauda de
   re-varredura (proposta: 15 dias, em `settings`) para pegar retificação e cancelamento.
2. **Atas por diferença.** Medir primeiro, em três dias de amostra, as duas saídas:
   - a API de atas tem filtro ou ordenação por data de atualização ou de publicação? Se
     tiver, a diferença é direta;
   - se não tiver, varrer só os dias de vigência futuros e os últimos N dias, e medir
     quanto se perde contra uma varredura completa da mesma janela.
   A decisão sai da medição, não de palpite. Varredura completa fica como comando de
   manutenção (semanal ou mensal), não como rotina.
3. **Etapa `itens` dentro do pipeline**: o que `baixar_itens.py` faz, para toda compra nova
   ou com capa alterada.
4. **Capa alterada reabre o que depende dela.** Se uma ata ou contrato muda (valor,
   vigência, cancelamento), os preços ligados voltam para a etapa certa e a linha da
   tabela de exportação é refeita ou retirada.
5. **Etapa `classificar` só no que é novo**, e re-previsão do banco inteiro apenas quando
   o modelo muda (fase 7 trata disso).
6. **Recuperar o atraso**: uma rodada que traz os contratos de 25/09 até hoje e tudo o que
   deriva deles nas etapas grátis.

## Metas

| Medida | Meta |
|---|---|
| Contratos no banco | publicação até a véspera da rodada |
| Rodada diária das etapas 1 a 4, sem novidade acumulada | menos de 1 hora |
| Chamadas de listagem numa rodada diária | menos de 5% das de uma varredura completa |
| Atas perdidas pela estratégia incremental, nos três dias de amostra da entrega 2 | menos de 0,5% |
| Atas perdidas contra varredura completa de controle em 30 dias (**confirmada na fase 8**) | menos de 0,5%, e todas recuperadas pela varredura de manutenção |
| Compras novas sem itens ao fim da rodada | 0 (fora erro do PNCP, que fica registrado) |
| Itens novos sem previsão ao fim da rodada | 0 |

## Fora desta fase

Etapas pagas. Estratégia de bucket ou de disco para PDF (fase 9).

## Fica para a conferência final (fase 8)

- Varredura completa de controle em 30 dias contra a rodada incremental da mesma janela.
  Aqui a estratégia de atas é decidida e medida só nos três dias de amostra.
- Deixar no diário: a estratégia escolhida, a janela (N dias) e a consulta que compara
  incremental com completa, para a fase 8 repetir em 30 dias.

## Riscos

- A API do PNCP limita taxa com frequência; a meta de 1 hora depende de a diferença diária
  ser pequena. Se não for, a rodada continua no dia seguinte de onde parou.
- Se a API de atas não tiver nenhum filtro por atualização, a meta de 5% vale só para
  contratos e a de atas é renegociada com o número medido na mão.

## Pronto quando

- `select max(data_publicacao_pncp) from contratos` = véspera da rodada.
- Duas rodadas em dias seguidos: a segunda com menos de 5% das chamadas de listagem.
- Nenhuma compra nova sem itens; nenhum item novo sem previsão.
- Atas: perda medida nos três dias de amostra abaixo de 0,5%.

A recuperação do atraso (entrega 6) roda em segundo plano; a fase fecha quando ela
terminar ou quando estiver andando sozinha e retomável, com o ponto anotado no diário.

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
