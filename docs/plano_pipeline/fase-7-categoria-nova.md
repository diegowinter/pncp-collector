# Fase 7: categoria nova de ponta a ponta

## Resumo para o Diego

Quando aparecer um item novo para pesquisar (como a câmera corporal), entra por seis
comandos, do "criar" ao "ativar", sem programar nada. Em cada passo o sistema mostra
exemplos e você diz se está bom. A prova, nesta fase, é refazer a câmera corporal por
esse caminho e levar uma categoria nova até o teste (piloto). Conferir as 100 linhas do
teste e ligar a categoria de vez ficam para a conferência final (fase 8).
Custo por categoria: menos de US$ 10 até o teste, com o valor estimado antes.

**Situação (2026-12-08): pronta, falta a conferência final.** Os seis comandos estão
prontos e testados. A câmera corporal foi refeita por eles (as 16 linhas de antes, mais 2
de PDFs novos). O drone fez o teste: 96 linhas publicadas em 200 compras, por US$ 1,90;
para ativar, falta você conferir as linhas (fase 8). A previsão de 1 hora não dá para
encurtar: medi, e perderia itens.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fases 1, 3, 5 e 6 em "pronta, falta conferência final" ou "pronta" (ou o corte mínimo
  combinado no `ESTADO.md`).
- Combinar com o Diego qual categoria inédita será a de teste (proposta: `drone_rpas`
  ou `protecao_balistica`).
- O passo `treinar` refaz a previsão do banco (cerca de 1 h): confirmar que nenhuma outra
  sessão está gravando em `itens.predicted_*`.

# Detalhe (para o agente)

**Objetivo:** pôr uma categoria nova no pipeline e levá-la até a tabela de exportação só
com comandos, sem script avulso e sem editar código Python.

## Ponto de partida

- O caminho foi feito uma vez, em 05/12, com `camera_corporal`, e está descrito no README
  (seção "Acrescentar uma categoria"): sete passos, quatro deles editando arquivos Python
  diferentes, mais um script de fatia para as etapas pagas.
- Lições daquela rodada: categoria com poucos exemplos (20 descrições) é decidida por
  regra de texto, não pelo modelo; os rótulos do Jev para categoria nova se leem um a um
  (errou 5 de 24); o modelo novo muda de identificador e a previsão refaz o banco inteiro
  (63 min).
- Para as etapas depois do PDF, uma categoria precisa de mais coisas que hoje não têm
  dono: regras de escopo, classes do catálogo da família, atributos, tipos de comparação.

## O caminho, em seis passos

```
pncp-collector categoria <nome> criar
pncp-collector categoria <nome> rotular
pncp-collector categoria <nome> treinar
pncp-collector categoria <nome> catalogo
pncp-collector categoria <nome> piloto
pncp-collector categoria <nome> ativar
```

| Passo | O que faz | Quem decide | Custo |
|---|---|---|---|
| `criar` | Gera `categories/<nome>.toml` a partir de um modelo, com critério, peneira e escopo para preencher. Mostra quantos itens do banco a peneira pega e 50 exemplos | você escreve o critério | grátis |
| `rotular` | Manda ao Jev a vizinhança da peneira (inclusive o que já tinha rótulo, dado sem a categoria existir). Depois grava um CSV com os rótulos da categoria para leitura um a um, e lê de volta as correções | você lê e corrige | centavos (US$ 0,17 na câmera) |
| `treinar` | Guarda cópia do modelo atual, treina, mede no holdout e no gabarito humano, e decide sozinho entre modelo e regra de texto pelo número de exemplos. Prevê o banco e mostra o antes e depois: quantos itens entraram e saíram de cada categoria, e 100 exemplos dos que caíram na nova | você olha os exemplos | grátis, 63 min de máquina |
| `catalogo` | Propõe as classes do CATMAT/CATSER da família (por semelhança de texto com os itens rotulados), os atributos que o código não pode contradizer e os tipos de comparação. Grava no arquivo da categoria | você confirma a lista | centavos |
| `piloto` | Roda as etapas 4 a 8 em 200 compras da categoria, com estimativa de custo antes. No fim grava 100 linhas para conferência e o funil do piloto | você confere as linhas | poucos dólares |
| `ativar` | Marca a categoria como ativa. O próximo `atualizar` leva a carga inteira dela | você | o da carga, estimado pelo piloto |

O estado de cada categoria fica na tabela `categories`, e `status` mostra em que passo
cada uma está. Um passo não roda se o anterior não fechou.

## Entregas

1. O grupo de comandos acima, cada passo retomável.
2. **Treino sem surpresa.** O relatório de antes e depois é parte do passo, e o modelo
   anterior só é substituído se o gabarito humano não cair e nenhuma categoria ativa
   perder mais de 1% dos itens. Senão, o passo para e mostra o que mudou.
3. **Previsão mais curta quando der.** Medir se, ao entrar uma categoria, basta prever de
   novo os itens da peneira dela e os que já eram de interesse, em vez dos 9,9 milhões. Só
   se adota se o resultado for igual ao da previsão completa numa conferência.
4. **Gabarito da categoria nascendo no piloto.** As 100 linhas conferidas entram no
   conjunto de `medir`, para a categoria ter régua própria desde o primeiro dia. Nesta
   fase entregam-se o CSV das 100 linhas e a leitura de volta (testada com um CSV
   preenchido de exemplo); a conferência de verdade pelo Diego é da fase 8, entrega 8.
5. **Modelo de escopo por categoria** (fase 3): no começo só as regras do arquivo; as
   decisões da etapa 7 no piloto e na carga viram treino depois.
6. **README reescrito**: a seção "Acrescentar uma categoria" passa a ser estes seis passos.

## Situação das entregas (2026-12-08)

| # | Entrega | Situação |
|---|---|---|
| 1 | Os seis comandos, retomáveis | **feita** (`category_rules.py`, `category_flow.py`), com teste |
| 2 | Treino sem surpresa | **feita**: `treinar --ensaio` no drone rodou de verdade (candidato comparado em cerca de 410 mil itens, 0 mudanças, trava aprovou); o caminho do candidato recusado só em teste automático |
| 3 | Previsão mais curta | **medida e não adotada**: fora do conjunto curto mudam 284 de 217.647 itens da amostra (cerca de 14 mil no banco) |
| 4 | Lista de conferência nascendo no piloto | **feita**: CSV das 100 linhas, leitura de volta e tabela no `medir`, testadas com CSV de exemplo |
| 5 | Escopo por categoria | só as regras do arquivo (já era assim); linhas conferidas virarem rótulo de escopo fica proposto |
| 6 | README reescrito | **feita** |

Desvios e números no diário do `ESTADO.md` (entrada da fase 7).

## Metas: resultado (2026-12-08)

| Medida | Resultado |
|---|---|
| Arquivos Python editados para entrar uma categoria | 0 (`git diff` da categoria de teste: só `categories/drone_rpas.toml`) |
| Scripts avulsos por categoria | 0 |
| `camera_corporal` refeita pelo caminho novo | feita: as 16 linhas de antes continuam; 18 com os 6 PDFs novos |
| `drone_rpas` de `criar` a `piloto` só com os comandos | feita; estado `piloto` |
| Custo até o fim do piloto | US$ 1,90 no drone e US$ 0,01 na câmera (estimado antes: 1,73 e 0,02) |
| Linhas do piloto certas (90%) e `ativar` do drone | fase 8 |

## Metas

| Medida | Hoje | Meta |
|---|---|---|
| Arquivos Python editados para entrar uma categoria | 4 | 0 |
| Scripts avulsos por categoria | 1 por categoria | 0 |
| `camera_corporal` refeita pelo caminho novo | — | mesmos itens de hoje e linhas na tabela de exportação |
| Uma categoria inédita (proposta: `drone_rpas` ou `protecao_balistica`) de `criar` a `piloto` | — | feita só com os comandos |
| Custo até o fim do piloto | — | menos de US$ 10, estimado antes de gastar |
| Linhas do piloto certas em escopo, casamento e preço (**confirmada na fase 8**) | — | 90% antes de ativar |
| A categoria inédita em `ativa`, com a carga dela (**fase 8**) | — | feita com o comando `ativar` |

## Fora desta fase

Interface gráfica para ler rótulos (o CSV basta). Categoria que exige fonte de dados fora
do PNCP.

## Riscos

- Categoria rara demais não fecha piloto de 200 compras (câmera corporal tem 24 itens no
  banco). O piloto roda com o que houver e diz isso.
- Categoria que é serviço por natureza (processo seletivo, treinamento) não tem "compra do
  bem": o escopo e o catálogo (CATSER) dela são outros, e o arquivo da categoria precisa
  dizer. A categoria inédita de teste deve ser de produto; a de serviço vem na fase 9.

## Pronto quando

- `camera_corporal` refeita só pelos comandos (inclusive `ativar`, que nela não dispara
  carga nova), com os mesmos itens de hoje.
- A categoria de teste com o `piloto` fechado: funil do piloto e CSV das 100 linhas
  gravados; estado `piloto` na tabela `categories`.
- `git diff --stat` da categoria de teste: só o TOML dela, nenhum `.py`.

## Fica para a conferência final (fase 8)

- As 100 linhas do piloto conferidas pelo Diego e carregadas em `audit_verdicts`.
- `ativar` a categoria de teste e a carga inteira dela (custo estimado pelo piloto).
- Deixar no diário: onde está o CSV das 100 linhas, o funil do piloto e a estimativa de
  custo da carga.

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
