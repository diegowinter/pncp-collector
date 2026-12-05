# Fase 0: fundação

## Resumo para o Diego

Arrumar a casa antes de construir. Guardar no git o que está solto, separar o que foi
feito às pressas do que é o sistema de verdade, e pôr a definição de cada categoria num
arquivo só. **Nenhum resultado muda nesta fase** e não há custo.
De você, só preciso saber se a rodada da câmera corporal da outra sessão já terminou.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Perguntar ao Diego se a rodada da câmera corporal terminou. Sem o sim, não tocar em
  `item_rules.py`, `item_classifier.py` nem em `itens.predicted_*`; dá para adiantar as
  entregas 2, 5, 6 e 7.
- Os arquivos alterados sem commit vêm de duas sessões (ver o diário em `ESTADO.md`):
  mostrar ao Diego a lista e confirmar o que entra no commit.

# Detalhe (para o agente)

**Objetivo:** deixar o repositório pronto para receber o pipeline, sem mudar nenhum
resultado.

## Ponto de partida

- Nada do ciclo de 28 e 29/11 nem da câmera corporal está no git além do que os dois
  últimos commits levaram; há 10 arquivos alterados e 2 novos sem commit.
- A CLI tem 18 comandos e cerca de 60 opções. O passo B da base inteira mora num script
  (`scripts/baixar_itens.py`), o pacote entregue saiu de `data/export/pacote_dados/`, e
  duas "fatias" são scripts descartáveis.
- Uma categoria está espalhada em seis lugares: `item_rules.CATEGORIAS`, `SIEVE_PATTERN`,
  `CATEGORY_RULES`, `triage_rules.GRUPOS`, `catalog_classes.category` e as regras de
  `monta_pacote.py` (preço mínimo, unidade de locação, nome do grupo).
- `package_reviews` existe no banco e não em `models.py`. As migrações são arquivos SQL
  soltos em `docs/`.

## Entregas

1. **Commit do que está pendente**, depois que a rodada da câmera corporal da outra sessão
   terminar (ela mexe em `item_rules` e grava `itens.predicted_*`).
2. **Pontual separado.** Pasta `avulsos/` na raiz com: os pilotos de `scripts/`, as duas
   fatias, `data/export/pacote_dados/*.py`, os scripts da auditoria e um LEIAME dizendo o
   que cada um foi. Em `scripts/` fica só o que o pipeline usa. Nada é apagado.
3. **Uma categoria, um arquivo.** `categories/<nome>.toml` com tudo o que define a
   categoria:
   - critério (o texto que o rotulador lê) e grupo da capa;
   - termos da peneira e, se for categoria pequena, a regra de texto que decide;
   - escopo: o que conta como aquisição (unidades que denunciam locação, piso de preço,
     uso do campo material/serviço);
   - classes do catálogo da família e os atributos que o código não pode contradizer;
   - nome do grupo na exportação.
   O código passa a ler dali. Os dicionários atuais viram carga desses arquivos, com os
   mesmos valores: os testes existentes têm de passar sem alteração de resultado.
4. **Tabela `categories`** com o estado de cada uma (`rascunho`, `rotulada`, `treinada`,
   `piloto`, `ativa`). Entram como `ativa`: `viatura`, `arma_nao_letal`, `camera_corporal`.
5. **Gabarito no banco.** `package_reviews` registrada em `models.py`; os vereditos da
   auditoria (`out_*.csv`) carregados numa tabela `audit_verdicts`; os dois gabaritos
   humanos de `docs/validacao` continuam onde estão.
6. **Migrações numa pasta** (`migrations/`, numeradas), aplicadas por `init-db`.
7. **Ferramenta de PDF instalada** (poppler), para a leitura paginada funcionar e a
   auditoria poder abrir documento com mais de 10 páginas.

## Metas

| Medida | Meta |
|---|---|
| Arquivos alterados sem commit | 0 |
| Testes | os 269 de hoje passando, mais os da carga de categorias |
| Lugares onde se define uma categoria | 1 (o arquivo dela) |
| Scripts fora de `avulsos/` que não fazem parte do pipeline | 0 |
| `prever-itens` com as categorias lidas do arquivo | mesmas previsões de antes, em amostra de 100 mil itens |

## Fora desta fase

Mudar regra, retreinar, renomear tabela existente, mexer em comando da CLI.

## Riscos

- Refatorar `item_rules` enquanto a outra sessão roda a previsão: esperar ela terminar.
- A tentação de limpar demais. O critério é: se o pipeline não chama, vai para `avulsos/`
  como está, sem reescrever.

## Pronto quando

- `git status` limpo; `uv run pytest` passando.
- `ls avulsos/` mostra os pontuais; `scripts/` só com o que o pipeline usa.
- Consulta: `select name, status from categories` devolve as categorias, três `ativa`.
- Consulta: `select audit, count(*) from audit_verdicts group by 1` devolve B 817, A 48, C 40.
- Previsão de 100 mil itens com as categorias lidas do TOML igual à gravada.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md` e `MAPA_DO_CODIGO.md` no que o código passou a fazer diferente.
3. `ESTADO.md`: mudar a situação da fase no painel, acrescentar a entrada no diário
   técnico (molde lá) e atualizar "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
