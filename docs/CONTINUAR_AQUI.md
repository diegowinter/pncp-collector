# pncp-collector: continuar o trabalho em outro PC

> **Histórico (até 2026-11-29).** Desde 2026-12-05 o ponto de entrada de uma sessão nova é
> `CLAUDE.md` na raiz e `docs/plano_pipeline/ESTADO.md`. Este arquivo fica como registro das
> decisões e medições anteriores; não é mais atualizado.

Prompt de passagem escrito em 2026-11-16 por Claude, na sessão do PC antigo, para a sessão
nova. Peça ao Claude para ler `docs/CONTINUAR_AQUI.md` na primeira mensagem. Quem fala com
você é Diego Winter; o projeto é dele. A memória da sessão antiga está em
`docs/claude-memory-2026-11-16/` (ver no fim como instalar).

## O que é o projeto, em uma frase

Montar uma pesquisa de preços de itens de segurança pública (PLASEG: armamento, munição,
proteção balística, fardamento operacional, viaturas, rádios e TI, drones, bicicletas de
patrulha, concursos/TAF, CFTV e controle de acesso) a partir das atas de registro de preços e
contratos do PNCP, que não têm categorização nenhuma: cada órgão descreve o item como quer.

## Como chegamos aqui (decisões já tomadas, não rediscutir)

1. **O lake.** O coletor (`pncp-collector`, Python, Postgres) baixa todas as capas de atas
   e contratos vigentes do último ano (fase 1) e, por compra, os itens (fase 2, passo B).
   Tudo fica no banco; análises reexecutam sem reconsultar o PNCP.
2. **Triagem de capa (fase 3) virou só priorizador.** O Jev (`typesafe/jev-1.14`, endpoint
   de decisões do OpenRouter) leu o objeto das 143.917 compras de ata e marcou
   potencial / indefinido / fora_por_ora. Medimos que 5,8% das `fora_por_ora` escondiam item
   de interesse (um item solto numa compra mista) e que metade das `potencial` não tinha
   nada. Conclusão: a capa não decide; o item decide. Nada marcado `fora_por_ora` é descartado.
3. **O passo B é barato, o passo C é caro.** Baixar itens é 1 chamada por compra, grátis,
   ~5 compras/s com `PNCP_DETAIL_CONCURRENCY=4` (8 funciona). Buscar o resultado homologado
   (passo C) é 1 chamada por item. Por isso: itens de TUDO, resultado só dos itens aprovados.
   Passos da fase 2: A = arquivos (PDFs) por documento; B = itens por compra; C = resultado
   homologado por item; D = fechar status dos documentos.
4. **O Jev é rotulador, não classificador (fase 4).** Rotulou 101.774 descrições distintas de
   item (US$ 11,96 no total) em 15 categorias (14 do pesquisa-de-precos-pncp + `outros`).
   Contra 300 descrições validadas por humano (docs/validacao): 269/274 iguais, recall de
   interesse 51/51. Tabela `item_labels`. Não há mais exemplo de classe rara para comprar:
   a regex da peneira já pegou todo "fuzil/bicicleta/drone/concurso" do lake.
5. **Classificador local (fase 5).** TF-IDF (descrição em palavras e caracteres + objeto da
   compra como contexto) + regressão logística, treinado em `item_labels`, roda de graça na
   CPU. Holdout: acerto 0,953, interesse P=0,83 R=0,98 (`class_weight=balanced`, favorece
   recall, é o filtro do passo C). Gabarito humano: acerto 0,96. Comandos `treinar-itens`
   e `prever-itens`. O binário fica em `models/` (fora do git): é derivado de dados + código.
6. **Convenções.** Colunas e variáveis nossas em inglês; campos do PNCP em snake_case do
   nome original; VALORES de classificação em português (`potencial`, `vestuario_operacional`).
   Grafia de serviços `servico_*`. Chave do OpenRouter só no `.env`. Commits:
   `<tipo>(<escopo>): <resumo imperativo minúsculo>`; Diego pediu SEM linha de coautoria.
   Diego prefere explicações simples e diretas; quando algo não fica claro ele pergunta, e a
   resposta certa é recapitular do zero, sem jargão.

## Estado do banco no dump (`D:\pncp-backup\pncp_railway_2026-11-16.dump`, 1,3 GB; 19 GB restaurado)

| Tabela | Estado |
|---|---|
| atas / contratos | capas coletadas; contratos cresceram para ~1,93 M linhas |
| compras | 724.342 (143.917 de ata, 580.425 só de contrato), semeadas; triagem de capa feita só nas de ata |
| itens | 7.491.628 linhas: 100% das compras de ata (143.908 ok, 9 sem_itens) e 213.500 das 580.425 de contrato |
| item_labels | 101.774 rótulos do Jev (fatias peneira 49.596, reserva 10.000, aleatorio 30.000, ativo 12.178) |
| itens.predicted_* | previsão gravada em 615.887 itens com o modelo `itens-20261116-145326`; o resto está sem previsão |
| itens_resultados / arquivos | vazias: passo C e passo A ainda não rodaram |

## Como colocar o PC novo para funcionar

```
git clone <repositório>                     # branch main
# copiar o .env do PC antigo para a raiz (PNCP_DATABASE_URL, PNCP_OPENROUTER_API_KEY,
# PNCP_DETAIL_CONCURRENCY=4, PNCP_TRIAGE_CONCURRENCY=16, PNCP_TRIAGE_MAX_COST_USD=12)
uv sync
createdb -p 5433 pncp                       # PC novo: PostgreSQL 16 na porta 5433
pg_restore -p 5433 -d pncp -j 8 D:\pncp-backup\pncp_railway_2026-11-16.dump
# copiar D:\pncp-backup\models para <repositório>\models  (senão prever-itens retreina com
# outro model_id e refaz os 615 mil já previstos; retreinar leva ~8 min e também serve)
uv run pytest                               # 171 testes, sem rede nem Postgres
uv run pncp-collector status
```

## O que rodar primeiro (retomam de onde pararam; podem rodar ao mesmo tempo)

```
uv run pncp-collector prever-itens                      # 6,9 M itens restantes, ~1 h
uv run python scripts/baixar_itens.py --origem contrato # 366.925 compras, ~20 h
```

Use `PYTHONUTF8=1` se o console reclamar de codificação (o spinner do rich usa braille).

## O que falta construir (próximo trabalho, nesta ordem)

1. **Passo C filtrado pelo classificador.** FEITO em 2026-11-17: `detalhar` busca resultado só
   dos itens com `predicted_interest >=` limiar (0,5, guardado na tabela `settings`; comando
   `limiar`), homologados e com
   resultado, sem depender do passo A; o passo A e o D ficam só nas capas das compras com
   preço válido em item de interesse, e por isso com o filtro a ordem é C, A, B, D
   (`--todos-os-itens` desliga). Resultado válido = situação `Informado` e preço > 0
   (`is_valid`, 1:n por item; cancelado não vence). Passo C rodado em 2026-11-18: 96.047 itens consultados,
   105.790 resultados, 96.564 válidos, 321 itens sem preço válido. Falta o passo A filtrado
   (57.534 atas + 140.880 contratos) e o D.
2. **Precisão do classificador.** Erros conhecidos: "colete" não operacional vira
   vestuario_operacional; peça/locação de veículo vira viatura; descrição vazia
   ("conforme anexo", "LOTE Nº 46") é impossível. Caminhos: limiar por classe, ou
   `--class-weight none` para a categoria final (P=0,91) mantendo `balanced` só como filtro.
3. **Contratos derivados de ata** herdam a classificação da compra (40/40 na validação).
4. **Objetos indefinidos**: fila para OCR dos PDFs (passo A traz os links). A fazer.
5. `collection_runs.dataset='itens_treino'` é o nome antigo de `scripts/baixar_itens.py`,
   mantido de propósito para não quebrar o histórico.
6. **Tira-teima dos itens em dúvida**: só possibilidade futura (README, fase 5). Decisão de
   2026-11-18: o Jev serve só para gerar rótulo de treino; a operação roda no classificador
   local com a regra do limiar, para não depender de modelo fechado no dia a dia.
7. **Estudar com calma: ordem C, A, B, D.** Desde 2026-11-18 o passo A filtrado só toca capas
   de compras com preço válido em item de interesse, e por isso com o filtro o C roda antes
   do A. Rever se essa ordem atende a coleta incremental (compra nova precisa de itens
   baixados e previstos antes de o C e o A a enxergarem).
8. **Estudar com calma: corte dos contratos por fornecedor.** O PNCP não liga item da compra
   a ata ou contrato, mas o contrato traz o CNPJ do fornecedor e o preço válido também. Em
   2026-11-18, só 68.034 dos 140.880 contratos do recorte eram de fornecedor que venceu item
   de interesse; os outros 72.846 não podem cobrir item nosso (passo A cairia de ~198 mil
   para ~126 mil chamadas). Não diz qual item o contrato cobre quando o fornecedor venceu
   vários, e não vale para ata, cuja capa não tem fornecedor (falta ver se o detalhe da ata
   no PNCP traz). Não aplicado.
9. **Estudar com calma: contratos de interesse sem arquivo.** Passo A e D do recorte rodados
   em 2026-11-18 (198.414 documentos, 266.633 links, zero erro): 31.140 dos 140.880 contratos
   fecharam `sem_arquivo` (atas: 2.242 de 57.534). Em contrato só contam como arquivo alvo
   os tipos `Contrato` e `Nota de Empenho`; 3.153 desses contratos têm arquivo de outro tipo
   (3.712 `Outros Documentos`, 131 `Termo Aditivo`, 73 `Termo de Apostilamento`...), com link
   gravado em `arquivos`. Dos 31.140: 22.332 são de compra sem nenhuma ata no banco, 7.911
   de compra com ata com arquivo (a ata serve de documento substituto) e 897 de compra cuja
   ata também está sem arquivo. A ver: (a) quanto de `Outros Documentos` é o próprio
   contrato cadastrado no tipo errado (olhar os títulos); (b) nos 22.332, separar compra que
   não é registro de preços de ata que a coleta ainda não trouxe; (c) a ligação contrato-ata
   é só pela compra, sem saber qual ata é a do contrato. O preço não depende disso: todos
   têm preço válido gravado.
   **Decisão de 2026-11-18: deixar de lado e ver depois.** São perdas previstas pela
   modelagem do PNCP: sem o arquivo não há como traçar qual item da compra é de qual ata ou
   contrato. O que se mediu para quando voltarmos (ligação indireta pelo CNPJ do
   fornecedor, só sobre itens de interesse, que são os únicos com resultado buscado):
   - Contratos `sem_arquivo` (31.140): em 17.861 o fornecedor não venceu item de interesse
     (não cobrem item nosso, descartáveis); em 8.143 venceu exatamente 1 (o valor global do
     contrato bate com o total do item em 2.489); em 5.136 venceu vários (soma bate em 314;
     os outros 4.822 ficam ambíguos).
   - Contrato aponta para ata: `contratos.numero_controle_pncp_ata` está preenchido em
     33.400 dos 140.880 contratos do recorte. Isso empresta o fornecedor à ata, mas cobre
     pouco: só 4.963 das 57.534 atas do recorte são apontadas por algum contrato (4.763 com
     um único fornecedor; nessas, o fornecedor não venceu item de interesse em 2.938, venceu
     1 em 1.044 e vários em 781).
   - Atas por compra no recorte: 4.361 compras com 1 ata, 1.765 com 2 ou 3 (4.221 atas) e
     3.705 com 4 ou mais (48.952 atas). A grande maioria das atas está em compra com muitas
     atas, onde a ligação pela compra não distingue nada.
   - Não testado: lista de arquivos da própria compra no PNCP (edital, homologação), que
     daria documento de origem para todo preço; e se o detalhe da ata traz o fornecedor.

10. **Fase 6: baixar os arquivos e extrair itens com o Gemini.** Decisões de 2026-11-19:
    exceção assumida à regra "Jev só para treino" (ler PDF é tarefa de LLM); modelo Gemini;
    de cada PDF sai só a lista de itens em formato curto, para o casamento com os itens da
    compra ser feito depois (a entrada já é cara, economiza-se na saída); os arquivos ficam
    guardados (pasta local hoje, bucket depois, pela mesma `storage_key`). Quais arquivos
    ler é uma cascata por documento, descrita no README, fase 6: 176.934 arquivos, e não os
    266.633 listados (as "manifestações" de consórcio ficam de fora). Implementado e não
    rodado: `baixar-arquivos` (testado de verdade em 12 arquivos) e `extrair-itens`
    (testado só com cliente falso). Migração: `docs/MIGRACAO_ARQUIVOS_FASE6.sql`.
    **Medição de 2026-11-21** (chave temporária, `gemini-3.5-flash-lite`, 462 arquivos da
    amostra, US$ 1,43 gastos): o cliente funcionou na API real sem ajuste. Por arquivo, em
    média: Ata 5.126 tokens de entrada e 967 de saída (US$ 0,0040); Contrato 3.816 e 564
    (US$ 0,0026); Nota de Empenho 1.353 e 466 (US$ 0,0016). Projeção para os 176.934
    arquivos: **US$ 518** (intervalo de 95%: 448 a 598), sendo 215 de entrada (718 M
    tokens) e 302 de saída (121 M tokens); pela metade com o desconto de lote do Google,
    ainda não implementado. A saída tem cauda longa (mediana 230 a 380 tokens, máximo 16
    mil). Problemas vistos: 1 resposta cortada no teto de 16 mil tokens de saída (paga e
    perdida); 3 bloqueios "recitation" do Google (não pagos); 1 PDF acima de 18 MB;
    3 arquivos que não são PDF.
    **Lote e resposta compacta (mesmo dia):** o modo de lote do Google (metade do preço)
    foi testado e entrou no comando (`extrair-itens --lote`, depois `--coletar`); nos
    mesmos 60 arquivos deu os mesmos itens e tokens da chamada avulsa. O pedido passou a
    exigir JSON em uma linha, sem campos vazios (27% menos saída nos mesmos arquivos). O
    teto de saída virou progressivo (16, 32, 64 mil tokens por tentativa), porque com
    teto alto um contrato de 1 item gerou 39 mil tokens de zeros. Nova amostra de 198
    arquivos, em lote e compacta: **projeção final US$ 230** (intervalo de 95%: 190 a
    277) para os 176.934 arquivos, metade entrada e metade saída; a preço cheio seriam
    US$ 460. O desconto de 50% é o da tabela do Google: conferir no painel de cobrança.
    Continuam sem solução: bloqueio "recitation" (~0,7%, repete nas novas tentativas),
    PDF acima de 18 MB (2 casos em ~860) e arquivos que não são PDF.
    **Próximo passo:** Diego decide se roda a carga completa; antes, resolver o disco.
    Disco previsto: ~170 GB (ata 1,3 MB e contrato 0,9 MB por arquivo, na amostra). A fazer depois: o casamento item
    da compra x item extraído; ler arquivos que não são PDF; Files API para PDF acima de
    18 MB.

    **Alternativas mais baratas testadas em 2026-11-21** (197 arquivos do gabarito, em
    lote; script `scripts/piloto_comparar_modelo.py`): `gemini-2.5-flash-lite` daria ~US$ 40
    mas o Google o recusa ("no longer available to new users") nas duas chaves, a nova e
    a de mais de um ano. `gemini-3.1-flash-lite`: descartado, 9% das respostas disparam
    até o teto de 16 mil tokens e saiu mais caro que o 3.5 (US$ 0,43 x 0,28 nos mesmos
    arquivos), com marca em só 52% a 67% dos itens. `gemini-3.5-flash-lite` em resolução
    baixa (`PNCP_GEMINI_RESOLUTION=low`): 22% mais barato (carga ~US$ 180), mesma
    quantidade de itens em 96% dos arquivos, mas perdeu itens em atas de tabela densa
    (41 -> 8, 29 -> 1): achou 89% dos itens do gabarito. Não testado: modelo aberto
    local na RTX 3050 de 6 GB de Diego (estimativa: 1 a 2 meses de máquina).

11. **Estudar com calma: pular o PDF quando a API já descreve bem.** Ideia de Diego em
    2026-11-21 para economizar. Primeira medição (exploratória, sem casamento de itens de
    verdade: item da API x item do PDF pelo valor unitário, "ganho" = termos do PDF que
    não estão na API). Teto da economia olhando só a API: compras em que todo item de
    interesse tem >= 10 termos somam 50% dos arquivos; >= 20 termos, 25%; >= 40, 10%.
    Amostra de 90 compras (30 pobres, 30 médias, 30 ricas na API; só compras com até 12
    arquivos), todos os PDFs lidos: o PDF acrescenta bastante descrição em 38% dos itens
    das pobres, 11% das médias e 31% das ricas (nas ricas boa parte é ruído do casamento
    por preço), e traz marca/modelo em 64% a 81% dos itens **em todas as faixas**. A API
    não tem campo de marca. Conclusão provisória: a riqueza da descrição na API não diz
    que o PDF é dispensável; pular PDF perde a marca e a ligação item x ata/contrato. A
    carga inteira custa ~US$ 230, então o corte economizaria dezenas de dólares; pesa
    mais se virar rotina. Refazer a medição quando o casamento de itens existir.

12. **Retreino direcionado e nova rodada C, A, D em 2026-11-23.** Um contrato de taser
    (Timon/MA, "dispositivo elétrico incapacitante") mostrou dois buracos. (a) A peneira só
    conhecia "taser": ganhou "incapacitante", "dardos energizados", "spark", "não letal",
    "menos letal" e "menor potencial ofensivo". (b) Os rótulos da fase 4 foram semeados
    quando o banco tinha quase só itens de ata, e serviço é comprado por contrato: a peneira
    batia em 147.299 descrições distintas e 97.450 estavam sem rótulo (67.420 só em compras
    de contrato). Decisão de Diego: processo seletivo (inclusive simplificado, para
    temporário ou estágio) é `servico_selecao`, como concurso público.
    Rotulagem direcionada em vez da peneira inteira (que custaria ~US$ 11,40): 7.278
    descrições por US$ 0,85 no Jev (238 de taser, 842 de processo seletivo e 6.198 na
    fatia `ativo`, itens do `pipeline-csv-congelado` que o modelo rejeitava, escolhidos à
    mão; a categoria da etapa 3 daquele pipeline erra muito para mais e serve só de pista).
    Modelo novo `itens-20261123-135437` (anteriores em `models/backup-itens-*`): holdout
    acerto 0,949, interesse P=0,83 R=0,96; gabarito humano acerto 0,957, interesse 50/51.
    Aceita 1,66% dos itens do banco (o de 16/11 aceitava 1,44%). Testado e não adotado:
    usar o máximo entre a nota com e sem objeto (P cai para 0,69) e limpar frases de praxe
    do objeto (sem ganho). O filtro está bom; a categoria final ainda é fraca nas classes
    pequenas (item 2).
    Rodada no banco inteiro: `prever-itens` (9,9 M itens, 77 min); passo C em 23.599 itens
    novos (25.445 resultados, 23.308 itens com preço válido, zero erro, 2h29); passo A em
    4.476 atas e 23.363 contratos novos (28.210 links, zero erro, 70 min); passo D. O
    recorte passou de 30.113 para 40.592 compras; das 10.479 novas, 9.583 vieram de
    contrato. Dos 23.363 contratos novos, 5.170 fecharam `sem_arquivo` (atas: 107).
    Fase 6: os arquivos a ler passaram de 176.934 para 191.383 (63.371 de ata e 128.012 de
    contrato; 823 já baixados na amostra). Pela mesma média por arquivo, a carga em lote
    sobe de ~US$ 230 para ~US$ 250 e o disco de ~170 para ~185 GB. Continua valendo o
    próximo passo do item 10: Diego decide se roda a carga; antes, resolver o disco
    (C: com 44 GB livres em 2026-11-23).
    **`sem_arquivo` passou a seguir a cascata da fase 6 (mesmo dia).** O status olhava só
    `Contrato` e `Nota de Empenho`, e a fase 6 lê também `Outros Documentos` no terceiro
    degrau (era o caso do contrato de Timon): 3.488 contratos estavam `sem_arquivo` e
    mesmo assim na lista de leitura. Agora `sem_arquivo` = nada para ler pela cascata
    (`file_rules.has_file_to_read`). Banco corrigido por
    `docs/MIGRACAO_SEM_ARQUIVO_CASCATA.sql` + passo D, sem chamada ao PNCP: contratos
    `ok` 131.421, `sem_arquivo` 32.822 (32.703 sem arquivo nenhum, 119 só com termo
    aditivo, apostilamento, rescisão ou relatório final); atas não mudaram (2.349, todas
    sem arquivo nenhum). Os números de `sem_arquivo` do item 9 são da regra antiga. A
    lista de arquivos da fase 6 não mudou. Segue sem medir quanto de `Outros Documentos`
    é o contrato de fato (item 9, letra a).
    Opção guardada se aparecer outro buraco de categoria: rotular as 97 mil descrições da
    peneira ainda sem rótulo.

## Primeiro ciclo completo na fatia viatura + não letal (2026-11-28 e 29)

Rodada experimental, só nas compras com item de viatura, arma não letal ou taser
(`scripts/fatia_viatura_nao_letal.py`, descartável). **Nada disto está commitado.**

1. **Fase 6, extração dos PDFs** (Gemini em lote): 27.645 PDFs, 27.332 lidos, 117.131 itens,
   US$ 49,91. A conta do Gemini é pré-paga e tem teto mensal: acabou o crédito duas vezes.
2. **Fase 7, casamento item x ata/contrato** (`match_rules`, `matching`, `match_prompt`).
   Regra corrigida em 29/11: mesmo fornecedor e mesmo preço NÃO bastam, porque o documento
   lista também os itens que não são de interesse. Precisa de mais um sinal (número do item,
   descrição parecida, quantidade igual maior que 1, ou compra de um item só); sem ele a
   ligação fica `fraco`. Na fatia: 22.879 preços casados de 32.115.
3. **Fase 8, catálogo CATMAT/CATSER** (`catalog`, `catalog_rules`; variante temporária
   `catalog_openrouter` + `openrouter`, enquanto o Gemini está sem crédito): 26.103 descrições,
   94% com classe, 52% com item, US$ 8,96. A escolha do ITEM por esse caminho ficou fraca
   (o modelo via 2 itens por classe e o item ficava preso à classe).
4. **Categorias das classes do catálogo**: as 15.265 classes foram lidas por subagentes do
   Claude Code (Sonnet) e 122 receberam uma das nossas categorias. Está em
   `catalog_classes.category` e em `docs/catalogo_classes_categorias.csv`.
5. **Pacote de entrega**, também com subagentes Sonnet, em dois passos, sem custo de API:
   triagem + código (cada subagente com o catálogo inteiro da família na frente) e depois a
   descrição enriquecida (limpa, sem marca). 14.273 descrições avaliadas; decisões em
   `package_reviews` (tabela criada pelo script, sem modelo ORM) e material completo em
   `data/export/pacote_dados/` (instruções, lotes, decisões e scripts).
   Resultado: `data/export/pacote_plaseg_viatura_nao_letal.xlsx` com 9.427 preços
   (8.716 viaturas, 551 armas não letais, 160 munições não letais).

6. **Correções de 2026-11-29 (tarde)**, a pedido de Diego:
   - preço sem arquivo da ata ou do contrato publicado no PNCP **sai do pacote** (regra de
     Diego: o item tem de estar associado a um documento com arquivo); 403 preços;
   - a trava "a linha do PDF só vale se tiver palavra em comum com o PNCP" descartava linhas
     certas ("Automóvel" contra "Veículo automotivo, sedan híbrido...") e foi removida: o
     casamento já exige sinal. Os 1.285 preços afetados ou com código genérico voltaram aos
     subagentes com a linha do PDF e o objeto do documento (`rw_*`, `p2rw_*` em
     `data/export/pacote_dados/`): 675 ganharam código específico; 81 saíram, a maioria
     porque a linha do PDF não era o item (casamento errado que a trava escondia).
   Pacote final: 9.091 preços, todos com arquivo, todos com código (381 ainda no item
   genérico da classe, por falta de texto ou de item no catálogo).

A lista completa dos obstáculos desta rodada, com o que foi remendado e o que precisa ser
revisto desde a fundação, está em `docs/OBSTACULOS_CICLO_2026-11-29.md`. Ler antes de
retomar qualquer etapa.

O que falta para isso virar pipeline:
- o passo 5 foi feito à mão (subagentes lançados numa conversa); as decisões gravadas servem de
  gabarito para treinar a etapa automática, como foi feito com o classificador de itens;
- o classificador local marca como `viatura` muito seguro, locação e peça (43% de um lote
  aleatório saiu na triagem); retreinar com as decisões de `package_reviews`;
- numa fatia, as etapas pagas depois dos PDFs devem filtrar por ITEM, não só por compra;
- contratos de fornecedor sem preço de interesse na compra (3.138, US$ 5,00) podem ser
  pulados antes de ler o PDF, pela capa;
- os preços `fraco` e `pendente` do casamento continuam fora (resgate pelo PDF não feito);
- `plaseg_export.py` (export no formato antigo) ficou para a base inteira, mas o pacote
  entregue saiu de `data/export/pacote_dados/monta_pacote.py`; unificar;
- registrar `package_reviews` em `models.py` e numa migração.

## Categoria nova: câmera corporal (2026-12-05)

Pedido do Prof. Pedro: câmera corporal é muito usada no PLASEG, como produto ou como serviço
de fornecimento. Virou a categoria `camera_corporal` (compra e locação/solução integrada na
mesma categoria). O passo a passo para a próxima categoria está no README, seção
"Acrescentar uma categoria".

- A categoria é decidida **só** pela regra de texto `item_rules.CATEGORY_RULES`; o modelo
  não pode escolhê-la (com 20 exemplos ele marcou 47 itens à toa e perdeu metade das câmeras).
- Rótulos: `triar-itens --padrao REGEX` rotulou 1.330 descrições (US$ 0,17); 5 corrigidas à
  mão (`label_model = 'manual-2026-12-05'`).
- Modelo `itens-20261205-173455` (o anterior está em `models/backup-itens-20261123-135437`).
  Previsão do banco inteiro: 67 min. Interesse >= 0,5 foi de 166.220 para 174.245 itens
  (15.282 entraram, 7.257 saíram, efeito do retreino com os rótulos novos).
- `detalhar --only-step CAD` depois da previsão: 9.481 resultados, 8.199 arquivos listados,
  1h24.
- Resultado: 24 itens em 22 compras, todos lidos e confirmados. 20 com preço homologado
  válido (18 compras); 4 sem resultado (3 em andamento, 1 cancelado).
- Rodada expressa das fases 6 e 7 só nessas 18 compras (`scripts/fatia_camera_corporal.py`,
  descartável): 99 arquivos baixados, 98 PDFs lidos pelo Gemini em chamada avulsa por
  US$ 0,46 (`PNCP_EXTRACTION_MAX_ATTEMPTS=1` para não repetir os 313 arquivos antigos em
  erro). Casamento: 16 casados, 2 fracos, 2 pendentes (os dois itens da compra
  03389126000198-1-000154/2024, Motorola).
- Saída: `data/export/camera_corporal_2026-12-05/camera_corporal_itens.csv` (fora do git).
- Não feito: catálogo (fase 8) e export no formato do pacote para a categoria; preço de
  locação (por mês) e de compra (por unidade) estão na mesma lista, separar pela unidade.
- O retreino mexeu no interesse das outras categorias: os ~15 mil itens que entraram já têm
  preço e lista de arquivos, mas PDFs, extração e casamento deles seguem a fila normal.

## Armadilhas já vistas

- Compra com 5.551 itens estourava os 65.535 parâmetros do Postgres: `upsert` agora grava em
  lotes; o script marca a compra como `erro` com mensagem curta se o banco recusar.
- `pg_dump` rodando dentro do Bash do Claude perdia permissão de escrita no disco externo
  no meio do arquivo; pelo PowerShell, como processo normal, funcionou.
- A API do PNCP não devolve CATMAT nos itens (0 em 1.459 testados); o código estruturado só
  existe na API do Compras.gov.br, que cobre ~1/3 das atas (origem "Contratos.gov.br").
  Ideia guardada, não implementada.
- Exército (CNPJ 00394452000103) entra como `potencial` na capa por "Regimento/Batalhão"
  mesmo comprando areia; isso não importa mais, porque o item decide.
- O Railway (banco remoto original) ficou sem disco em 2026-11-14; desde então tudo roda no
  Postgres local, hoje o banco `pncp` no PostgreSQL 16 (porta 5433; antes se chamava
  `pncp_railway`). A caixa (TV box de 1 GB) não serve para treino, só coleta.

## Arquivos de referência no repositório

- `README.md`: seções Triagem por objeto (fase 3), Rotulagem de itens (fase 4),
  Classificador local de itens (fase 5), Banco, Configuração.
- `docs/validacao/README.md`: gabaritos humanos (200 compras de capa; 300 descrições de item).
- `src/pncp_collector/item_rules.py`: as 16 categorias (15 de interesse + outros), a regex da peneira e as regras por texto.
- `src/pncp_collector/item_classifier.py`: treino e previsão.
- `scripts/baixar_itens.py`: passo B para todas as compras.
- Migrações para banco já existente: `docs/MIGRACAO_*.sql` (o dump já tem tudo aplicado).

## Memória do Claude

A pasta `docs/claude-memory-2026-11-16/` é a cópia da memória persistente da sessão antiga
(decisões, preferências de Diego, pendências). Para o Claude Code do PC novo enxergar, copie
o conteúdo para `%USERPROFILE%\.claude\projects\<slug-do-caminho-do-projeto>\memory\`, onde o
slug é o caminho absoluto do repositório com `\` e `:` trocados por `-` (no PC antigo era
`c--Users-diego-Documents-dev-plaseg-pncp-collector`). Depois disso a pasta pode sair do repo.
