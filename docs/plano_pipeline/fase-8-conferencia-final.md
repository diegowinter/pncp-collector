# Fase 8: conferência final

## Resumo para o Diego

As fases 2 a 7 fecham rápido, só com a medição curta de cada uma. Aqui é onde se confere
com calma: o sistema roda do começo ao fim com tudo o que foi corrigido, e uma amostra
grande das linhas e dos PDFs é conferida uma a uma. É nesta fase que as metas do plano
(85%, 97% e as outras) são confirmadas ou não. O que não bater vira uma lista de
correções, cada uma com a etapa responsável. Custo: a rodada completa tem estimativa
antes de gastar; a conferência por ajudantes não gasta na conta do Gemini.
De você: conferir 100 linhas da categoria de teste e, se quiser, reler 50 linhas já
conferidas, para sabermos quanto os ajudantes erram.
**A seu pedido (2026-12-08):** as 11 categorias que nunca rodaram também passam por um
teste de 100 compras cada, conferido pelos ajudantes, sem ativar. Teto do mês: US$ 36.
**Correções (2026-12-09, sua resposta "misto"):** corrigi o que dava sem gastar: câmera de
vigilância fora da câmera corporal (18 → 11 linhas, todas corporais), preço com vírgula
deslocada (6 de 7 preços bons voltaram, com o valor certo), lote escrito "2.1", regras
de escopo das 11 categorias novas, rótulo dos serviços e o registro do gasto. As 30
linhas que mudaram foram conferidas: 28 certas, nenhum preço errado. Ficaram, com a
causa anotada: releitura de PDF antigo (custa), código do catálogo, fornecedor trocado
entre linhas (26 preços) e vestuário (redefinir a categoria).
**Depois (mesmo dia):** o teste de releitura de 300 PDFs antigos (US$ 0,53) não mudou
nenhum preço publicado; reler os 6.545 (~US$ 14) não vale a pena. O código do catálogo
passou a conferir peso, motores e asa no drone, e alcance e efeito no não letal: 54
linhas trocaram um código que contradizia o produto pelo genérico. Ficam fornecedor
trocado e vestuário.
**Vestuário (2026-12-09/10):** farda, bota e boné entraram; acessório avulso, SAMU e
uniforme administrativo foram barrados; roupa e bota de incêndio do bombeiro entraram
(sua resposta "sim"). Teste refeito sem custo: 69 linhas, 80% certas (meta 90%).
**Fornecedor trocado (2026-12-10):** o preço de mesmo número e mesmo valor, com outro
fornecedor no PDF, passou a ser ligado quando há mais um sinal do item. Entraram 9 linhas
(viatura e não letal), todas conferidas. Não sobra correção antes da rodada completa. Nas categorias ativas a regra tirou 3 linhas, todas
erradas (simulacro, airsoft, pá carregadeira).
**Situação antes das correções (2026-12-09):** Bateram: rodada repetida sem mudança nem gasto, retomada depois
de queda sem pagar duas vezes, nenhum item perdido em PDF longo, drone ativado (91%). Não
bateram: linhas certas 88,5% (meta 97%), preço errado 1%, código contraditório 11%,
documentos com erro de leitura 12,5%, preços bons de fora 11%. A lista de 11 correções
está abaixo, com a etapa de cada uma.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fases 2 a 7 em "pronta, falta conferência final" (ou o corte mínimo combinado no
  `ESTADO.md`: nesse caso, só entram os blocos das fases que foram feitas).
- Juntar, do diário técnico do `ESTADO.md`, tudo o que as fases deixaram marcado como
  "fica para a conferência final". A tabela abaixo é o previsto; o diário é o que vale.
- Rodar `medir` e guardar a saída: é o "antes" desta fase.
- Esta fase pode ocupar mais de uma sessão (o lote do Gemini leva até 24 h). Cada bloco
  das entregas é retomável e independente; registrar no diário qual fechou.
- Subagente: piloto com um lote antes de espalhar; catálogo compacto na frente; instruir
  a ler o arquivo em partes (`CLAUDE.md`, seção 4).

# Detalhe (para o agente)

**Objetivo:** confirmar, com rodadas completas e conferência linha a linha, que o
pipeline das fases 1 a 7 entrega o que as metas do plano pedem, antes de a fase 9
agendar a rodada diária e abrir a carga das outras categorias (a parte cara do projeto).

## Por que existe (decisão do Diego, 2026-12-05)

O plano original fazia uma conferência por amostra ao fim de cada uma das fases 3 a 6, e
espalhava testes longos pelas fases. O Diego pediu para fechar logo o essencial e
conferir com calma no fim. Ficou assim, em dois níveis:

- **Medição curta, em toda fase** (não sai da fase): testes automáticos, `medir` sobre a
  lista de conferência que já existe, consultas de contagem e um teste pequeno das etapas
  pagas quando a fase mexe nelas. Grátis ou centavos, minutos de máquina.
- **Conferência final, só aqui:** rodada completa, conferência linha a linha por
  subagente ou pelo Diego, ensaios ao vivo e comparações contra varredura de controle.

Vantagem medida no próprio desenho: uma conferência nova única evita julgar linhas que a
fase seguinte ainda ia mudar (o código da fase 6 muda quase toda linha publicada).

## O que cada fase deixou para cá

| Fase | O que ficou para a conferência final |
|---|---|
| 1 | Interrupção no meio de uma etapa, ensaiada ao vivo (só há teste do registro `interrompido`) |
| 2 | Atas perdidas pela estratégia incremental contra varredura completa de controle em 30 dias |
| 3 | Conferência nova das linhas que entraram ou saíram pelo escopo |
| 4 | Conferência de 40 PDFs longos (`A2`); documentos com erro de item medidos de novo |
| 5 | Conferência nova das linhas que mudaram; amostra dos "não consta" |
| 6 | Conferência nova do código e da enriquecida (quase toda linha muda) |
| 7 | 100 linhas do piloto da categoria de teste conferidas; `ativar` e a carga dela |

## Entregas

1. **Rodada completa.** `atualizar` do começo ao fim nas categorias ativas, com todas as
   correções das fases 2 a 7, repetido até não sobrar nada em `esperando` ou `andando`
   que dependa só de lote voltar. Custo estimado e dito ao Diego antes. Guardar o funil
   (`status`) do fim.
2. **Rodada repetida.** Segunda execução seguida sem nenhuma linha alterada nas tabelas
   de resultado e sem gasto (a mesma conferência da fase 1: contagem, maior `updated_at`
   e md5 do conteúdo, antes e depois).
3. **Interrupção ao vivo.** Interromper no meio uma etapa de coleta (`capas` ou `itens`)
   e cada etapa paga (`pdfs`, `casar`, `codificar`), rodar de novo e conferir: retomou de
   onde parou, nenhum lote reenviado, nenhum gasto repetido em `collection_runs`.
4. **Conferência nova, uma só** (`GABARITO.md`, seção 4). Entram: todas as linhas de B dos
   casos 2 e 4 que mudaram, mais 300 linhas novas sorteadas de `export_rows`,
   estratificadas pelo método do casamento e pela categoria. Julgadas por subagente
   Sonnet, às cegas, com `instr_B.md` corrigida (ler o catálogo em partes). Vereditos em
   `audit_verdicts` com `audit = 'B2'`, com `stratum` e `weight`.
5. **Conferência de PDFs.** 40 PDFs de mais de 10 páginas, com a leitura paginada
   (`audit = 'A2'`), incluindo os que a fase 4 recuperou em blocos. Os 48 curtos de A que
   foram reextraídos entram de novo.
6. **Amostra dos que não casaram.** 100 dos preços `nao_consta` e 50 dos retidos por
   conferência de preço (`diverge`), julgados com o PDF na frente: retido certo ou preço
   bom que ficou de fora.
7. **Controle de atas.** Varredura completa de 30 dias numa cópia de controle (tabela
   temporária ou banco descartável) contra o que a rodada incremental da fase 2 trouxe
   na mesma janela.
8. **Categoria de teste da fase 7.** As 100 linhas do piloto conferidas pelo Diego (CSV,
   uma a uma) e carregadas em `audit_verdicts`; se der 90% ou mais em escopo, casamento
   e preço, `ativar` e a carga dela, com custo estimado antes.
8b. **As 11 categorias que nunca rodaram (decisão do Diego, 2026-12-08).** Cada uma passa
   por `categoria <nome> catalogo` e `piloto --compras 100` (amostra, não a carga), e as
   linhas do piloto são conferidas por subagente (`piloto --ler`). Não se ativa nenhuma
   aqui: a carga delas continua na fase 9; o que a conferência achar entra na lista de
   correções. Teto do mês subiu para US$ 36 para caber (estimativa da fase: cerca de
   US$ 21).
9. **Erro do revisor (opcional, decisão do Diego).** 50 linhas de `B2` relidas pelo
   Diego, para medir quanto o veredito do subagente difere do de uma pessoa. Sem isso,
   as taxas continuam sendo "comparação antes e depois", como diz o `GABARITO.md`.
10. **Quadro final das metas.** `medir` com `B2` e `A2`: ponto de partida, valor
    confirmado e meta, para cada linha de "Metas do conjunto" do README e das tabelas de
    metas das fases 2 a 7.
11. **Lista de correções.** Cada meta que não bateu vira um item com: a etapa
    responsável, exemplos (chaves das linhas) e o tamanho do problema. A correção é feita
    na etapa (arquivo da fase de origem), medida de novo pela medição curta e, se mexer
    em linha publicada, por uma conferência nova só das linhas que mudaram (`B3`).

## Quadro final das metas (2026-12-09)

Fonte: `medir` (`data/export/fase8/medir_depois.log`, tabela "Conferência final"), `B2`
(300 linhas novas sorteadas da publicação de agora, com peso), `A2` (88 PDFs), amostra
dos preços de fora (150) e pilotos conferidos por subagente.

| Medida | Partida | Confirmado | Meta | Bateu? |
|---|---|---|---|---|
| Linhas certas em escopo, casamento e preço | 94,1% | 88,5% (viatura 89,7%) | 97% | não |
| Linhas sem nenhum apontamento | 67,1% | 33,7% | 85% | não (enriquecida vazia conta) |
| Preço errado na entrega | 3,4% | 1,0% | 0,5% | não |
| Código com atributo contraditório | 19,0% | 11,0% | 5% | não |
| Documentos com erro de item | 9 de 48 | 11 de 88 (12,5%); 1 vu errado em 637 itens | 1 em 20 | não |
| Itens faltando em documento longo | não medido | 0 de 89 | 2% | sim |
| Preços bons entre os de fora | não medido | 17 de 150 (11,3%) | até 5% | não → correção |
| Rodada repetida | - | 5 tabelas iguais, US$ 0,00 | nenhuma mudança | sim |
| Interrupção (coleta e paga) | - | retomou da página; 0 de 440 reenviados | sem reenvio | sim, com defeito no registro do custo |
| Linhas de B "a conferir" | 66 | 0 (73 rejulgadas em B2) | 0 | sim |
| Piloto da categoria de teste | - | drone 91% (ativado) | 90% | sim |
| Atas perdidas em 30 dias | 0 de 12.577 (3 dias) | 0 de 54.473 atas; 0 de 174.147 contratos | < 0,5% | sim: a varredura completa de manutenção não é necessária |

## Lista de correções (entrega 11)

Cada item: etapa responsável, exemplos e tamanho. Detalhe no diário do `ESTADO.md`
(2026-12-08, fase 8) e nos arquivos de `data/export/fase8/`.

**Situação em 2026-12-09 (resposta "misto" do Diego à pergunta 7):** feitos 1, 2, 5 (em
parte), 8, 9, 10 (escopo) e 11; medidos e deixados com a causa 3, 4, 6 e 7; vestuário
(parte do 10) pede redefinir a categoria. Depois, no mesmo dia: 3 medido por teste pago
(não vale reler) e 7 feito em parte (drone e não letal). Resumo de cada um no fim de cada item, marcado
**→**; detalhe no diário do `ESTADO.md` (2026-12-09, fase 8, sessão 2).

1. **Leitura com expoente lixo** (etapa 5, `pdfs`). "72000.00E-20" lido como quase zero:
   126 itens em 43 documentos. **Código corrigido** (`file_rules._json_float`, teste);
   falta reprocessar as 43 respostas guardadas (sem custo).
   **→ Feito:** as 43 respostas reprocessadas de `raw` (`avulsos/fase8/reprocessa_expoente.py`)
   e revistas pela etapa `pdfs` na rodada 8; F017 publicado.
2. **Valor lido 100 vezes menor** (etapa 5): "148.000,00" como 1.480 (F051, F133, F138).
   Com regra forte, `virgula_deslocada` deveria publicar o do PNCP com aviso (etapa 6,
   `match_rules.grade`): 8 ligações, 4 preços.
   **→ Feito:** com fornecedor+número e preço estimado, a vírgula deslocada não derruba a
   ligação (`match_rules.grade`); a publicação fica com o lado mais perto do estimado
   (`publish_rules.comma_pdf_wins`): PNCP certo → valor do PNCP com aviso
   `pdf_com_virgula_deslocada`; PNCP com o erro (F130, ônibus de R$ 421 milhões) → unitário
   do PDF com `unitario_corrigido_pelo_pdf`. Ligações refeitas (`refaz_virgula.py`):
   retidos 7 → 1 (o que sobrou é `fora_escopo:outro`). F133, F138, F130 publicados.
3. **Leitura antiga não refeita** (etapa 5): documentos lidos antes do pedido da fase 4
   continuam com o erro (A1-1, A4-5, A5-1, A6-4); documento que não é ata/contrato
   devolve item sem preço (A2L-40, A4-5); fornecedor do documento ausente em 9 de 88.
   **→ Não feito (custa):** refazer a leitura antiga é chamada paga ao Gemini; o teto do
   mês tem cerca de US$ 2 livres. Medir quantos documentos foram lidos com o pedido
   antigo e estimar antes; candidato para a rodada completa local.
   **Medido (2026-12-09, `avulsos/fase8/custo_releitura.py`, `custo_rodada_completa.py`):**
   8.388 das 10.586 linhas publicadas (79%) vêm de 6.545 documentos de pedido antigo
   (viatura 7.737, não letal 634); no recorte das ativas há 16.938 documentos de pedido
   antigo legíveis (4.477 atas, 12.461 contratos). Custo real dos lotes recolhidos: US$
   20,11 por 9.415 arquivos (US$ 0,0021 por arquivo). Reler os 6.545: cerca de US$ 14
   (até ~20 com blocos); o recorte inteiro, cerca de US$ 36. Proposta: teste de 300
   documentos (~US$ 0,65) para medir quantos preços mudam antes de reler tudo.
   **Teste feito (Diego: "sim"; `avulsos/fase8/releitura_teste.py`, foto e mudanças em
   `data/export/fase8/releitura/`):** 300 documentos sorteados (md5) entre os 6.567 de
   pedido antigo atrás de linha publicada; 381 linhas ligadas a eles, 736 nas 293 compras.
   Enviados só eles (rodadas `etapa:pdfs` próprias), 297 relidos, 3 falharam (leitura
   antiga fica); US$ 0,53 real (estimado 0,55). Depois de `casar`, `codificar`,
   `publicar`: **preço mudou 0, quantidade 0, linha nova 0**; fornecedor do documento
   achado em mais 12 (perdido em 2); 4 linhas **saíram**: o pedido novo separa marca e
   modelo da descrição ("VTP VAN EXECUTIVA DUCATO MINIBUS LUXO" → "VTP VAN EXECUTIVA" +
   marca), e a decisão do pacote (`rework`, chave com o texto da linha do PDF) se perde; a
   linha cai na decisão vaga ("veículo transporte sem tipo") e fica `fora_escopo`. Os 4
   documentos voltaram à leitura antiga (`restaura_leitura.py`, com `reread_failed` para
   não voltarem ao Gemini): 736 → 736. **Conclusão:** reler os 6.545 não paga (~US$ 14
   para quase nada no que está publicado, e perde decisão revisada presa ao texto). Só
   vale reler documento que o conferidor reprova (o `reread` que já existe).
4. **Fornecedor ausente impede a ligação** (etapa 6): preços bons de fora (F049, F063,
   F094); 20 de 100 `nao_casou` sem documento (`fornecedor_ausente`).
   **→ Causa achada, regra não mudada:** em F049/F094 o fornecedor não está ausente: a ata
   tem a linha com o MESMO número e o MESMO preço, mas outro fornecedor (os fornecedores
   aparecem trocados entre os itens, na leitura ou no PNCP). Medido
   (`nao_casou_numero_preco.py`): 32 de 1.297 `nao_casou` têm linha de mesmo número e
   preço; 26 com fornecedor diferente, 6 com o mesmo (em documento de outro tipo). Ligar
   com fornecedor contrário é regra nova discutível (pode ser o remanescente convocado),
   para no máximo 26 preços: fica registrado, não feito.
   **→ Feito (Diego, 2026-12-10: "pode seguir"):** os 26 olhados um a um
   (`avulsos/fase8/fornecedor_trocado.py`, saída em `data/export/fase8/fornecedor_trocado.txt`):
   atas com os fornecedores deslocados entre as linhas pela leitura (19421427…/2025,
   17217985…/2026: item N do PNCP com o fornecedor do item N+1 no PDF, preços por número
   batendo) e contratos com outra empresa, mesmo número, preço e produto (adesão de outro
   órgão, remanescente). Regra nova `match_rules._contrary_supplier`: mesmo número e
   mesmo preço com outro fornecedor valem com mais um sinal, `+descricao` (só contrato:
   na ata com fornecedor do documento a linha é dele, cadastro de reserva) ou `+troca`
   (o fornecedor do item está em outra linha da ata e o da linha venceu outro item);
   método `fornecedor_outro+preco+numero+...`, confiança `media`; `best_link` prefere o
   documento do próprio fornecedor. Testes 501. Regras refeitas sem custo nas 1.216
   compras com preço não casado (`refaz_fornecedor_outro.py`): 52 ligações novas (43
   `+descricao`, 9 `+troca`); `nao_casou` 1.297 → 1.279. **Publicadas +9** (viatura 9.438 →
   9.446, não letal 834 → 835), todas conferidas aqui: caminhão basculante, cartucho
   Taser de treino, furgão ambulância, blindado tático, e 5 veículos das duas atas
   deslocadas. **Armadilha:** refazer só as regras apaga o registro de "pulado" da etapa
   com modelo, e 1.016 preços apareceram "aguarda o casamento com modelo";
   `marca_pulados_casar.py` (a parte sem custo de `CasarStage._model`) os devolveu: 729
   compras → 0, 0 pedidos.
5. **Total do lote como unitário no PNCP** (etapa 6): F088, F111, F115 (corrigível pelo
   PDF); B2 ~1% de preço errado é desse tipo; munição por milheiro; rádio por par.
   **→ Feito em parte:** o lote passou a ser reconhecido pelo número "2.1" (lote 2, item 1)
   quando a leitura não traz o campo `lote`, com o fornecedor das linhas quando o
   documento não o diz, e o lote de uma linha só fica ligado a ela (a conferência de preço
   vê o total como unitário e a publicação usa o unitário e a quantidade do PDF)
   (`match_rules.lot_number`, `_match_lots`). Casamento refeito em 1.423 compras
   (`refaz_lotes.py`): F088 ligado (`fornecedor+lote`, média, `total_como_unitario`).
   F115 (contratos sem preço na linha) e F111 (sistema por mês) continuam de fora;
   milheiro e par não mexidos.
6. **Linha irmã** (etapa 6): drone pesado do PNCP ligado ao Mavic/Mini do PDF, granada de
   efeito moral à fumígena/lacrimogênea, colete masculino ao feminino (B2: casamento
   errado 17% no drone e 10,5% no não letal; piloto de proteção balística).
   **→ Causa revista, não é a ligação:** relidos os 20 `casamento = errado` de B2. Quase
   todos são `fornecedor+preco+numero` (mesmo fornecedor, número e preço): a linha é a
   do item. O que diverge é a descrição do PNCP, que repete o texto da classe do
   catálogo ("Granada ... Tipo: Efeito Moral", "octocóptero 180 kg") enquanto o produto
   entregue é outro (SS-601 fumígena, GL-300/T, DJI Mavic). Exigir atributo igual
   (`must_agree`) tiraria preços certos. A correção é o código (e a descrição publicada)
   seguir a linha do PDF quando ela contradiz o PNCP: etapa 7, junto com o item 7.
7. **Código do catálogo** (etapa 7): genérico com item melhor no catálogo (~15 por 60
   linhas), drone de 250 g com código de 1.430 g, notebook comum com código de 64 GB, PC
   novo com código antigo (equip_ti ~55 de 100 contraditórios).
   **→ Não feito:** a decisão de 2026-12-08 (sem modelo pago para o código) vale; o
   caminho sem custo é o conferidor de código ganhar atributos por categoria (peso do
   drone, memória do notebook) e a escolha da descrição entre PDF e PNCP (pendente da
   fase 6). Trabalho de regra por categoria, para a rodada completa local.
   **→ Feito em parte (2026-12-09, sem custo):** atributos novos no conferidor
   (`code_rules`): `peso`, `motores`, `asa` no drone; `alcance` e `efeito` no não letal;
   `blocked_codes = [112232]` ("projétil pneumático" como código proposto); tipo
   `municao_40mm` com a classe 16698 (genérico da munição de 30 a 75 mm);
   `espargidor_gel_espuma` com `unless` de calibre 37/40 mm (cartucho de espuma 40/46 mm
   era lido como espargidor). Testes em `test_code_rules.py`. Medido antes de gravar
   (`efeito_conferidor.py`, regra nova × antiga nas linhas publicadas): 54 linhas mudam de
   código (drone 44, não letal 10); entre as já julgadas, 19 eram `atributo_contraditorio`
   ou `classe_errada` (agora genérico) e 4 eram `ok` no drone (Mavic 3 com código de
   1.430 g, uma descrição que começa pela bateria). Recusado no caminho: "código citado na
   descrição salva o código" (14 linhas de viatura citavam código contraditório). Drone
   publicado com código do conferidor: 0 → 44. Notebook (equip_ti) não mexido: a
   categoria não está ativa.
8. **Escopo da câmera corporal (ativa, 44%)** (etapa 3 e arquivo da categoria): câmera
   CFTV/domo e locação entram. Decisão: pausar a categoria ou corrigir o escopo antes.
   **→ Feito:** `[exclusion] contains` com CFTV, domo, PTZ, bullet, HDCVI, câmera de
   segurança. Achado no caminho: a exclusão não valia para categoria decidida por regra
   de texto (a regra entrava antes); `item_rules.rule_category` passou a respeitá-la
   (teste). Previsão refeita nas 28 compras afetadas (`invalida_regra.py`): câmera
   corporal publicada 18 → 11 linhas, as 11 são câmeras corporais. Locação continua
   marcada pelo escopo (decisão de 2026-12-06).
9. **Categorias de serviço** (etapa 7 e arquivos): o próprio serviço retido como
   `fora_escopo:servico` (natureza da categoria `servico` não aceita); vigilância por
   posto, cursos, terapia entram; preço mensal. Pilotos entre 25% e 48%.
   **→ Feito:** o serviço não era retido por ser serviço: era classe de outra família do
   catálogo, com o rótulo errado. `publish_rules._fora_reason` dá `fora_escopo:outro`
   nesse caso (teste). Vigilância por posto, cursos e terapia saem pela exclusão por
   texto de cada categoria. Preço mensal: sem mudança (marcado pela conferência de preço).
10. **Outras categorias novas** (arquivos de categoria, etapas 3 e 6): paintball/airsoft
    em munição, pistola de biópsia em arma de fogo, capacete de moto em proteção
    balística, bicicleta de passeio, Mikrotik em comunicação; vestuário com 174 preços em
    documento ilegível e 12 publicadas de 600.
    **→ Feito o escopo:** exclusão por texto em munição, arma de fogo, proteção balística,
    comunicação, os três serviços e manutenção (20 exemplos da conferência testados);
    previsão do banco inteiro refeita (rodada 8, 10.996.113 itens, sem custo). O efeito
    nos pilotos se mede quando eles rodarem de novo (as 11 não estão ativas).
    **Vestuário não mexido:** a lista de famílias da categoria deixa de fora farda, bota e
    boné, e 174 preços caem em documento ilegível; pede redefinir a categoria.
    **→ Vestuário redefinido (Diego, 2026-12-09: "sim", farda, bota e boné entram):** o
    `criterion.includes` cita camisa, gandola, calça, jaqueta, bota/botina, boné/boina/
    chapéu, meia, cinto e luva da farda; `[catalog].classes` ganhou 25 classes (as em que
    o piloto pôs a farda e que davam `classe do catalogo de outra familia`:
    `avulsos/fase8/vestuario_decisoes.py`, `vestuario_classes.py`); CSV de origem
    acompanha (`csv_classes.py`); 9 tipos de comparação novos (camisa, calça, jaqueta,
    conjunto, bota, boné, meia, cinto, luva). O uniforme civil continua barrado pelo
    `[scope.context]`. **Falta, para valer no piloto:** as 66 descrições do piloto com
    decisão automática `fora` por "outra família" em classe que agora é da categoria
    (`description_decisions`, `decided_by = catalogo_automatico`) não são refeitas
    sozinhas (`codificar` só decide descrição sem decisão): apagar essas decisões e rodar
    o piloto de novo (sem custo de PDF; centavos no `codificar`). Os 174 preços em
    documento ilegível não mudam.
    **→ Piloto refeito (Diego: "Vestuário"):** 66 decisões apagadas
    (`vestuario_apaga_decisoes.py`; nenhuma linha publicada as usava), tipos reordenados
    (meia antes de bota; "calça e camisa" é conjunto), `categoria vestuario_operacional
    piloto` fechou sem custo (respostas do catálogo já guardadas): publicadas 12 → 80 de
    600 preços; `fora_escopo:outro` no `codificar` 112 → 37. Antes guardado em
    `data/export/categorias/vestuario_operacional/antes_redefinir/` e
    `conferencia/vestuario_operacional_vereditos_antes.csv`. Conferência por 1 subagente
    Sonnet (`lote_piloto.py`, `instr_P.md`, `junta_vereditos.py`, `piloto --ler`): **65%
    certas** (antes 42% de 12; meta 90%), ou 52 linhas certas contra 5. Escopo ok 55,
    dúvida 13, fora 12; casamento ok 70, `sem_base` 10; preço suspeito 1 (P012); código
    genérico 40, ok 23, contraditório 15, classe errada 2. O que sobra no escopo:
    acessório avulso pela classe "fardamento / acessório" (cordão de apito, porta-tonfa,
    tarja, borrachão de costas), SAMU, uniforme "ADMINISTRATIVO", cinto social; dúvida em
    luva e jaqueta de motociclista, bota de segurança e "Camisa Uniforme" vaga. Corrigir
    o escopo pede `[exclusion]` (muda `rules_signature`: previsão do banco inteiro, ~1 h,
    sem custo) — perguntado ao Diego.
    **→ Exclusão do vestuário (Diego: "sim"):** `[exclusion]` do vestuário ganhou em
    `starts` acessório avulso (cordão, apito, porta-tonfa/algema, tarja, emblema, brasão,
    distintivo, insígnia, borrachão) e em `contains` SAMU, setor administrativo
    (`\(administrativ` ou "uniforme/setor/pessoal/servidor/equipe ... administrativ";
    "administrativ" solto barrava a capa de colete com "bolso administrativo", corrigido
    na rodada 13), "material: tarja" e cinto social. A exclusão vale também na linha do PDF:
    na decisão automática (`automatic_decision`, nota `linha do PDF na exclusao da
    categoria`) e **por preço** na `publicar` (`publish_rules._pdf_line_excluded`), porque
    a decisão é por descrição e pode vir de outra linha: herdada (`inherited_decision`,
    "(ADMINISTRATIVO) CALÇA E CAMISA" herdava a de "(DEMUTRAN) ..."), de outro documento
    do preço (gandola SAMU) ou de chave com o texto do PNCP ("Fardamento, acessório"
    cobre farda e cordão de apito). Decisão do pacote manda. Testes 499. Previsão do banco
    inteiro refeita duas vezes (rodadas 12 e 13, 10.996.113 itens, sem custo). Nas ativas,
    5 preços retidos pela linha do PDF, todos certos (simulacro e 2 airsoft no não letal,
    distribuidor de adubo e pá carregadeira em viatura): publicadas não letal 836 → 834,
    viatura 9.439 → 9.438, drone 301 e câmera 11 iguais
    (`avulsos/fase8/retidos_linha_excluida.py`). Piloto do vestuário: 80 → 69 publicadas;
    subagente Sonnet: **77% certas** (53 de 69; antes 65%), escopo ok 55, dúvida 14, fora
    0; casamento `sem_base` 9 (contrato sem linha do PDF com PNCP vago); preço suspeito 1
    (calça a R$ 599); código genérico 31, ok 21, contraditório 13, classe errada 4. O
    `piloto --ler` diz 71% de 80 porque guarda os vereditos P070–P080 da rodada anterior
    (`audit_verdicts`, `piloto:vestuario_operacional`); o número certo é o de 69. Sobra
    para 90%: dúvida de escopo em jaqueta e luva de motociclista, EPI de bombeiro (bota e
    roupa de combate a incêndio), "Bota Segurança" e "Camisa Uniforme" vagas de contrato
    sem linha do PDF; código (tipo/atributo da farda) não conta na meta. Vereditos das
    rodadas em `conferencia/vestuario_operacional_vereditos_rodada2.csv` (65%),
    `_rodada3.csv` (67%, antes da regra por preço) e o atual.
    **→ Incêndio (Diego, 2026-12-10: "sim"):** roupa e bota/coturno de combate a incêndio
    do bombeiro entram no `criterion.includes`; tipo `coturno_combate_incendio` ganhou
    padrão de texto (vem antes de `bota_botina`) e há o tipo novo `roupa_combate_incendio`
    (aramida, "contra incendio", "combate a incendio"; "(BRIGADA DE INCÊNDIO) CALÇA E
    CAMISA" continua farda), com teste em `test_code_rules`. Sem mudança de previsão.
    Piloto (69 linhas, iguais) reconferido pelo subagente: **80% certas** (55 de 69), escopo
    ok 57, dúvida 11, fora 1 (P025 "Bota Segurança" vaga); casamento `sem_base` 9; preço ok
    69; código genérico 31, ok 21, contraditório 14, classe errada 3. `piloto --ler` diz 74%
    de 80 (os 11 vereditos antigos P070–P080). Sobra para 90%: jaqueta e luva de
    motociclista (5 linhas, dúvida), "Camisa Uniforme"/"Bota Segurança" de contrato sem
    linha do PDF (7). Vereditos anteriores em `_rodada4.csv` (77%).
11. **Custo da rodada derrubada fora do teto** (registro da rodada, etapa 1): o lote
    enviado antes da queda (~US$ 0,80) não entra em `spent_usd`. Gravar o custo a cada
    lote enviado.
    **→ Feito:** `pdfs` grava o custo na rodada a cada lote enviado (`db.note_run_cost`,
    `files.submit_batches(on_batch=...)`); a etapa que cai fecha com o custo já gravado
    (teste `test_gasto_gravado_lote_a_lote_sobrevive_a_interrupcao`). A rodada 645
    recebeu o custo estimado do lote (US$ 0,806, `lanca_rodada_645.py`).

Medidas que dependem de decisão, não de correção: "sem apontamento" conta a descrição
enriquecida vazia, que as linhas automáticas não têm (a meta de 85% pede gerar
enriquecida para elas, com custo, ou tirar a enriquecida da conta).

## Metas

As metas são as do plano; esta fase não cria alvo novo, só confirma.

| Medida | Meta |
|---|---|
| Metas do conjunto (README) com valor confirmado por `B2` e `A2` | todas com número; nenhuma "a conferir" |
| Linhas de B "a conferir" no `medir` | 0 (todas julgadas de novo ou fora da publicação com motivo) |
| Rodada repetida | nenhuma linha alterada, US$ 0,00 |
| Interrupção em cada etapa paga | retoma sem lote reenviado e sem gasto repetido |
| Atas perdidas pela estratégia incremental em 30 dias | menos de 0,5%, todas recuperadas pela varredura de manutenção |
| Documentos com erro de item (curtos + longos) | no máximo 1 em 20 |
| Itens faltando em documento longo | no máximo 2% |
| Preços bons entre os que ficaram retidos ou sem casar (entrega 6) | medido; acima de 5% vira item da lista de correções |
| Linhas do piloto da categoria de teste certas em escopo, casamento e preço | 90% antes de ativar |
| Metas que não bateram | cada uma na lista de correções, com etapa responsável |

## Fora desta fase

Regra nova de negócio (escopo, casamento, código): o que a conferência achar volta para a
etapa de origem como correção, não nasce aqui. Rodada agendada e carga das demais
categorias (fase 9). A conferência periódica por carga de categoria também é da fase 9.

## Riscos

- **Problema descoberto tarde.** É o preço da troca. O que segura: a medição curta de
  cada fase (o `medir` mostra na hora se uma medida de B piorou e quantas linhas ficaram
  "a conferir") e o teste pequeno das etapas pagas. Regra de parada nas fases 3 a 6: se a
  medição curta piorar uma meta ou derrubar mais de 1% das linhas certas de B, a fase
  não fecha.
- **Não saber qual fase causou.** Cada linha de `export_rows` guarda método do casamento,
  conferência de preço, origem do código e avisos; a lista de correções atribui pela
  coluna que está errada (escopo → etapa 3, linha do PDF → 5, casamento e preço → 6,
  código e enriquecida → 7).
- **Vereditos de modelo.** Continua valendo o limite do `GABARITO.md`, seção 2; a
  entrega 9 é o jeito de medir isso.
- **Custo da rodada completa** depende do que as fases 3 e 4 cortaram e recuperaram:
  estimar pelo `status` antes, respeitando o teto em `settings`.

## Pronto quando

- `medir` sem nenhuma medida "a conferir", com `B2` e `A2` carregados.
- Rodada repetida e interrupção ao vivo registradas no diário, com os números.
- Quadro final das metas no `ESTADO.md` (painel, em linguagem simples) e no diário.
- Lista de correções vazia, ou cada item dela corrigido e medido, ou aceito pelo Diego
  como pendência conhecida (registrado em "Decisões já tomadas").
- Categoria de teste em `ativa`, ou parada com o motivo escrito.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md`, `MAPA_DO_CODIGO.md` e `GABARITO.md` (os conjuntos `B2` e `A2`
   entram na tabela da seção 1; os pontos de partida passam a ter o valor confirmado ao
   lado).
3. `ESTADO.md`: nas fases 2 a 7, trocar "pronta, falta conferência final" por "pronta"
   (ou "pronta com ressalva", dizendo qual); situação desta fase; entrada no diário
   técnico; "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
