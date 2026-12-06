# Plano: do ciclo manual ao pipeline que se atualiza

## Resumo para o Diego

Hoje a pesquisa de preços sai com muito trabalho manual e em uma ordem que só eu lembro.
O plano transforma isso num sistema com **um comando**, que roda todo dia, busca só o que
é novo no PNCP e leva até a tabela final. São 10 fases, feitas uma por vez.
Categoria nova entra por seis comandos, sem programar. As fases 2 a 7 fecham rápido, só
com uma medição curta; a conferência com calma, com rodada completa, fica toda na fase 8,
antes de o sistema rodar sozinho (fase 9). O que preciso de você está no painel do
[ESTADO.md](ESTADO.md): algumas perguntas curtas.

## Documentos de apoio

| Arquivo | Para quê |
|---|---|
| [ESTADO.md](ESTADO.md) | Onde estamos, o que falta e o que depende do Diego. **Comece por aqui** |
| [CONTRATOS.md](CONTRATOS.md) | Nomes de etapas, tabelas, estados e o formato do arquivo de categoria |
| [MAPA_DO_CODIGO.md](MAPA_DO_CODIGO.md) | Onde cada coisa mora hoje e para onde vai |
| [GABARITO.md](GABARITO.md) | Como cada meta é medida |
| `CLAUDE.md` (raiz) | Regras do projeto e de como falar com o Diego; lido em toda sessão |

Cada fase é feita numa sessão própria. O arquivo da fase diz o que ler antes ("Para
começar") e o que deixar registrado no fim ("Para encerrar").

# Detalhe (para o agente)

Escrito em 2026-12-05. Parte de dois levantamentos: `docs/OBSTACULOS_CICLO_2026-11-29.md`
(o que deu errado na rodada) e `docs/PONTOS_DE_FALHA_2026-12-05.md` (o que foi medido na
entrega). Os números de partida das metas vêm do segundo.

## Onde queremos chegar

Um comando só, que pode rodar todo dia e faz apenas o que falta:

```
uv run pncp-collector atualizar
```

Ele percorre oito etapas, sempre nesta ordem. Cada etapa olha o banco, pega o que está
pendente, grava e passa a vez. Interrompido, é só rodar de novo.

| # | Etapa | O que faz | Custo | Vale para |
|---|---|---|---|---|
| 1 | `capas` | Baixa atas e contratos novos ou alterados no PNCP | grátis | tudo |
| 2 | `itens` | Baixa os itens das compras novas | grátis | tudo |
| 3 | `classificar` | Dá categoria e escopo a cada item novo (modelo local + regras) | grátis | tudo |
| 4 | `precos` | Busca o preço homologado e a lista de arquivos dos itens de interesse | grátis | itens de interesse |
| 5 | `pdfs` | Baixa os PDFs e extrai a lista de itens de cada um | pago | categorias ativas |
| 6 | `casar` | Liga cada preço à linha do documento e confere preço e quantidade | centavos | categorias ativas |
| 7 | `codificar` | Código CATMAT/CATSER e descrição enriquecida | pago, uma vez por descrição | categorias ativas |
| 8 | `publicar` | Grava a linha final na tabela de exportação | grátis | categorias ativas |

Três ideias sustentam o desenho:

1. **Categoria ativa.** As etapas pagas só rodam para as categorias marcadas como ativas.
   É o que hoje fazem os scripts de "fatia", só que dentro do pipeline. Liga-se uma
   categoria por vez, e é assim que a base "atualiza aos poucos".
2. **Todo preço tem um estado e um motivo.** Nenhum preço some em silêncio: ou está na
   tabela de exportação, ou tem escrito em qual etapa parou e por quê. O funil sai de uma
   consulta.
3. **Toda correção é medida no mesmo gabarito.** As decisões de 29/11 (`package_reviews`,
   15.471) e os vereditos da auditoria de 05/12 (817 linhas, 48 PDFs, 40 contratos) viram
   um conjunto fixo de conferência. O comando `medir` diz, a cada mudança, se melhorou.
4. **Dois níveis de teste** (decisão do Diego, 2026-12-05). Cada fase fecha com a
   **medição curta**: testes automáticos, `medir` no conjunto fixo, consultas de contagem
   e um teste pequeno das etapas pagas quando mexe nelas. A **conferência final** (fase
   8) concentra o que é longo: rodada completa, conferência linha a linha por subagente
   ou pelo Diego, ensaios ao vivo. As metas de qualidade só são dadas como confirmadas
   na fase 8; até lá a fase declara "problemas antigos resolvidos" e fica em "pronta,
   falta conferência final".

## Comandos que sobram

| Comando | Para quê |
|---|---|
| `atualizar` | Roda as etapas. Duas opções só: `--ate <etapa>` e `--so <etapa>` |
| `status` | O funil: quanto há em cada etapa, quanto está pendente, quanto custou |
| `medir` | Compara o estado atual com o gabarito e imprime as metas |
| `categoria <nome> <passo>` | Cria, rotula, treina, testa em piloto e ativa uma categoria (fase 7) |
| `exportar` | Despeja a tabela de exportação em XLSX e CSV |

Limites de custo, concorrência e modelos ficam no `.env` e na tabela `settings`, não em
opção de linha de comando. Tudo o que foi pontual (pilotos, fatias, montagem manual do
pacote, triagem de capa) sai do caminho principal e vai para `avulsos/`.

## As fases

| Fase | Arquivo | Entrega em uma frase |
|---|---|---|
| 0 | [fase-0-fundacao.md](fase-0-fundacao.md) | Casa arrumada: commit, pontual separado, categorias em arquivo, gabarito montado |
| 1 | [fase-1-esqueleto.md](fase-1-esqueleto.md) | `atualizar` roda as oito etapas com o que já existe e grava a tabela de exportação |
| 2 | [fase-2-coleta-incremental.md](fase-2-coleta-incremental.md) | Etapas 1, 2 e 4 baixam só a diferença |
| 3 | [fase-3-classificacao.md](fase-3-classificacao.md) | Classificador separa compra de seguro, locação e peça |
| 4 | [fase-4-extracao.md](fase-4-extracao.md) | Extração validada linha a linha, sem documento perdido |
| 5 | [fase-5-casamento-preco.md](fase-5-casamento-preco.md) | Casamento confere preço e quantidade; erros de preço fora da entrega |
| 6 | [fase-6-codigo-descricao.md](fase-6-codigo-descricao.md) | Código e descrição automáticos, sem subagente na conversa |
| 7 | [fase-7-categoria-nova.md](fase-7-categoria-nova.md) | Categoria nova de ponta a ponta por comando, sem script avulso |
| 8 | [fase-8-conferencia-final.md](fase-8-conferencia-final.md) | Rodada completa e conferência linha a linha; metas confirmadas ou lista de correções |
| 9 | [fase-9-operacao.md](fase-9-operacao.md) | Rodada diária agendada, com teto de custo e as demais categorias entrando |

Sem datas nem estimativa de tempo de implementação: quem implementa são agentes, e o que
conta é a ordem e as metas. Tempo de máquina medido (previsão do banco, lote do Gemini)
aparece onde importa para planejar a sessão.

## Ordem e o que pode andar junto

```
0 → 1 → 2
        ├→ 3 ┐
        ├→ 4 ┤
        ├→ 5 ┼→ 7 → 8 → 9
        └→ 6 ┘
```

As fases 0 e 1 vêm primeiro porque dão o esqueleto e a régua. Depois da 1, as fases 3, 4,
5 e 6 mexem em etapas diferentes e são medidas pelo mesmo `medir`: podem andar em sessões
paralelas. A 7 depende de as etapas estarem fechadas atrás de `atualizar`. A 8 confere
tudo de uma vez, depois de o essencial estar construído, e vem antes da 9 porque é a 9
que abre a carga das outras categorias (a parte cara).

O que segura o risco de descobrir problema tarde: nenhuma fase fecha se a medição curta
piorar uma meta ou derrubar mais de 1% das linhas certas da lista de conferência; e o
`medir` mostra, a cada fase, quantas linhas ficaram "a conferir" para a fase 8.

## O que vale mais

Se for preciso escolher, o conjunto mínimo que ainda entrega "pipeline que se atualiza e aceita categoria nova":

1. Fases 0, 1 e 2 inteiras.
2. Da fase 3, só as regras de escopo (campo material/serviço, unidade e preço), sem retreino.
3. Da fase 5, só a conferência de preço e quantidade (tira os piores erros da entrega).
4. Fase 7 inteira.
5. Da fase 8, os blocos das fases que foram feitas (a conferência nova encolhe junto).

Ficam para depois: validação da extração (fase 4), código automático (fase 6, mantendo o
código da etapa atual com aviso de confiança baixa) e a operação agendada (fase 9).

## Metas do conjunto

Medidas pelo `medir` no gabarito de viatura + não letal:

| Medida | Hoje | Meta |
|---|---|---|
| Linhas entregues sem nenhum apontamento | 67% | 85% |
| Linhas certas em escopo, casamento e preço | 94% | 97% |
| Itens "viatura" que são compra de veículo | 44% | 85% |
| Preço errado na entrega | 3,4% | 0,5% |
| Código com atributo contraditório | 19% | 5% |
| Preços que somem sem motivo gravado | 5.267 | 0 |
| Passos feitos à mão numa rodada | pacote inteiro | nenhum |

"Hoje" é o ponto de partida de 2026-12-05. As duas primeiras linhas são a conta com peso
por estrato da amostra, a mesma das demais (acertado na fase 1; antes este quadro trazia a
conta sem peso, 58% e 81%; ver `GABARITO.md`, seção 1). O `medir` imprime as duas.

As metas que dependem de julgar linha por linha (as cinco primeiras) são confirmadas na
fase 8, com a conferência nova. Ao fim das fases 3 a 6 o `medir` dá o número só sobre as
linhas que continuam publicadas e iguais; as que mudaram aparecem como "a conferir".

## Decisões que são suas

Segui com uma recomendação em cada uma; o plano muda pouco se a resposta for outra.

1. **Etapas pagas só para categoria ativa.** Recomendo. Hoje ativas: `viatura`,
   `arma_nao_letal` (com a munição não letal das mesmas compras) e `camera_corporal`.
2. **Modelo pago na rotina da etapa 7.** A regra de 18/11 é "modelo fechado só para treino",
   com a exceção já aceita do PDF. Escolher código do catálogo também é tarefa de modelo de
   linguagem. Recomendo aceitar a segunda exceção, com decisão guardada por descrição (paga
   uma vez) e o escopo decidido pelo modelo local. A fase 6 mede as opções antes de fixar.
3. **Contrato casado só pela capa** (882 linhas hoje): o PDF quase nunca descreve o item.
   Recomendo não publicar e guardar como "retido: documento não descreve o item".
4. **Classes irmãs do catálogo** (sedan em duas classes, van em três): precisa de um "tipo
   de comparação" por categoria. A lista eu proponho; quem valida é você ou o Prof. Pedro.
5. **Pendência antiga**: descartar ou marcar contratos derivados de ata. Segue como marca.
