# Fase 9: operação contínua

## Resumo para o Diego

O sistema passa a rodar sozinho todo dia, com um limite de gasto que ele não ultrapassa,
e avisa se a qualidade cair. As outras categorias do PLASEG entram uma por vez, na ordem
que você escolher. Cada carga mostra o custo antes de começar.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 8 (conferência final) pronta: as metas do plano confirmadas, ou as pendências
  aceitas pelo Diego. Nenhuma categoria nova é ativada antes disso (a carga é a parte
  cara). A rodada agendada das categorias já ativas pode começar com as fases 2 e 7 em
  "pronta, falta conferência final", se o Diego pedir.
- Combinar com o Diego: teto de gasto por dia e por mês, horário da rodada, e a ordem das
  categorias (uma pergunta por vez, no molde do `CLAUDE.md`).
- Conferir o espaço em disco antes de ativar categoria nova.

# Detalhe (para o agente)

**Objetivo:** o pipeline roda sozinho todo dia, dentro de um teto de custo, e as demais
categorias do PLASEG entram uma a uma.

## Ponto de partida

- Tudo roda à mão, no PC, quando alguém lembra.
- A conta do Gemini é pré-paga, com teto mensal e 20 GB de arquivos; o crédito acabou duas
  vezes no ciclo de novembro.
- Os PDFs de todas as categorias somariam cerca de 185 GB; o disco C: tinha 44 GB livres
  em 23/11. A fatia de viatura e não letal já está baixada.
- Há 15 categorias de interesse; 3 estão ativas.

## Entregas

1. **Rodada agendada** (Agendador de Tarefas do Windows): `atualizar` uma vez por dia, com
   registro em arquivo e uma linha de resumo por rodada (o que entrou, o que custou, o que
   falhou). Varredura completa de atas agendada à parte, com a frequência que a fase 2 medir.
2. **Teto de custo por dia e por mês** em `settings`. Etapa paga que bate no teto para e
   continua na rodada seguinte; `status` mostra o gasto do mês e o saldo previsto.
3. **Disco.** PDF já extraído e validado pode sair do disco local (fica a chave de
   armazenamento e o link do PNCP para baixar de novo). Decisão de bucket fica registrada
   se o volume pedir.
4. **Alarme de qualidade.** `medir` roda ao fim de cada rodada numa amostra das linhas
   novas com as conferências por código (conta que não fecha, preço fora da faixa do tipo,
   atributo contraditório). Se uma taxa passar do combinado, a etapa `publicar` segura as
   linhas novas e avisa.
5. **Conferência por amostra, periódica.** A conferência da fase 8 vira rotina: a cada carga
   de categoria, 100 linhas publicadas conferidas (por você ou por subagente Sonnet, com as
   instruções de `avulsos/auditoria`), e o resultado entra no gabarito.
6. **Fila das categorias.** Ordem proposta para ativar, uma por vez, pelo caminho da fase
   7, com custo estimado antes de cada uma. A ordem é sua; minha sugestão é começar pelas
   de produto com descrição mais padronizada (proteção balística, munição, armamento) e
   deixar as de serviço por último.
7. **Documentação final**: README refeito em torno dos cinco comandos; `CONTINUAR_AQUI.md`
   atualizado; as fases antigas (triagem de capa, pilotos) descritas como histórico.

## Metas

| Medida | Meta |
|---|---|
| Dias seguidos de rodada agendada sem intervenção | 7 |
| Gasto mensal | nunca acima do teto gravado |
| Rodada que falha no meio | a seguinte continua sozinha, sem gasto repetido |
| Linhas novas publicadas com alarme de qualidade estourado | 0 |
| Categorias ativas | 3 hoje; mais 2 até o fim da fase; as 15 conforme a fila |
| Tempo entre o contrato sair no PNCP e a linha estar na tabela de exportação | até 3 dias (o lote do Gemini leva até 24 h, duas vezes) |

## Fora desta fase

Servir a tabela por API ou painel. Rodar em servidor (o PC basta enquanto o volume for
este; a TV box só aguenta as etapas grátis).

## Riscos

- O PC desligado é rodada perdida; como tudo é por diferença, a seguinte recupera.
- A carga das 15 categorias é a parte cara do projeto (projeção antiga: US$ 250 só de
  PDFs, antes do corte de escopo da fase 3). Cada ativação mostra a estimativa antes.

## Pronto quando

- Sete dias de rodada agendada sem intervenção, com o resumo de cada uma no registro.
- Gasto do mês abaixo do teto em `settings`.
- README refeito em torno dos cinco comandos; `CONTINUAR_AQUI.md` atualizado.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md` e `MAPA_DO_CODIGO.md` no que o código passou a fazer diferente.
3. `ESTADO.md`: mudar a situação da fase no painel (aqui é "pronta"), acrescentar a entrada no diário
   técnico (molde lá) e atualizar "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
