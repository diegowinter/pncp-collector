# Fase 6: código do catálogo e descrição enriquecida

## Resumo para o Diego

Na entrega de 29/11, o código do catálogo e a descrição final foram feitos por mim, com
ajudantes, numa conversa. Esta fase faz o sistema fazer isso sozinho, e melhor: hoje 19
de cada 100 linhas têm código que contradiz a descrição (moto zero km com código de moto
2005). Meta: 5 de cada 100. Custo: a medir; eu trago o valor antes.
Depende das suas respostas às perguntas 1 e 3 do painel. A fase fecha com a medição
curta (uma conferência automática do código contra a descrição); a conferência linha a
linha, que confirma os 5 em 100, fica para a conferência final (fase 8).
**Situação (2026-12-08): pronta com ressalva, falta a conferência final.** Está feito e aplicado (o
código que contradiz a descrição virou código genérico com aviso, e toda linha tem tipo
de comparação). O modelo pago foi medido duas vezes e você decidiu não usá-lo para
escolher código. A lista de tipos foi validada por você. Duas partes sem custo ficaram
para a fase final: escolher a melhor descrição e atualizar o catálogo.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 1 pronta. Melhor depois da fase 5 (menos linha errada chegando aqui).
- Ver no `ESTADO.md` as respostas às perguntas 1 (modelo pago) e 3 (quem valida os tipos).
- Medir os candidatos nas mesmas 500 descrições **antes** de escolher; levar ao Diego uma
  tabela de três linhas (acerto, custo por mil, recomendação).
- Catálogos compactos: `avulsos/pacote_2026-11-29/catalogo_*.txt`.

# Detalhe (para o agente)

**Objetivo:** a etapa `codificar` faz sozinha o que em 29/11 foi feito por subagentes numa
conversa: confirma o escopo com a linha do PDF, escolhe o código CATMAT/CATSER e escreve a
descrição enriquecida.

## Ponto de partida (seções 4, 6 e 7 do levantamento)

- A etapa automática atual acerta a classe em 65% e o item em 11% das linhas entregues.
  Para item, não serve.
- O código final (dos subagentes) tem **atributo contraditório em 19%** das linhas, cerca
  de 1.560: é o erro mais frequente da entrega. Exemplo: código 320118 (moto cross, ano
  2005, 14 cv) em 141 motos zero km.
- 57 descrições idênticas receberam códigos diferentes. O mesmo tipo de veículo está em
  classes irmãs (sedan em duas, van em três), o que quebra qualquer comparação por classe.
- Descrição enriquecida: inventa em 2,4%, perde o essencial em 1,0%, vazia em 0,8%.
- Há 15.471 decisões gravadas em `package_reviews` e o catálogo compacto por família.

## Entregas

1. **Decisão por descrição, guardada.** A unidade de trabalho é a descrição específica
   distinta (linha do PDF + texto do PNCP + objeto do documento). Decidida uma vez, vale
   para todo preço com a mesma descrição e não paga de novo. Isso também acaba com
   "mesma descrição, códigos diferentes".
2. **Descrição específica escolhida, não empilhada.** Entre a linha do PDF e o texto do
   PNCP, usa-se a que nomeia o produto e tem mais atributo; a marca do PDF entra no campo
   próprio. Linha que não descreve produto ("Item 06", só a cor) não vira descrição.
3. **Escolha do código com o catálogo da família na frente**, como os subagentes fizeram,
   mas por API e em lote. O modelo vê a família inteira (não dois candidatos por classe).
4. **Conferidor de atributos por código.** Extrai os atributos fixos do item do catálogo
   (tração, combustível, lugares, cilindrada, potência, carroceria, ano) e compara com a
   descrição. Contradição derruba o código para o genérico da classe. A lista de atributos
   de cada categoria fica no arquivo dela. Códigos com ano de fabricação antigo fixo ficam
   numa lista de bloqueio.
5. **Tipo de comparação.** Cada categoria define seus tipos (sedan, hatch, picape cabine
   dupla, van de passageiros, moto até 160 cc...) e quais classes do catálogo caem em cada
   um. A linha publicada leva o tipo, e é por ele que se agrupa preço.
6. **Descrição enriquecida com trava:** só é gerada quando a específica descreve produto;
   não pode afirmar atributo ausente da específica (conferido por código, pelos termos de
   atributo); nada de tipo deduzido do nome comercial; sem corte mecânico no fim.
7. **Última porta de escopo**: com a linha do PDF na frente, a etapa confirma ou derruba o
   escopo que a etapa 3 deixou como `indefinido`, e acerta o grupo em não letal (arma ou
   munição). O motivo fica gravado.
8. **Escolha do modelo por medição**, antes de fixar: três candidatos nas mesmas 500
   descrições do gabarito (Gemini em lote; Jev pelo endpoint de decisões, escolhendo entre
   códigos candidatos; e a etapa atual como piso). Critério: acerto contra o gabarito
   corrigido e custo por mil descrições.
9. **Catálogo atualizado** e validade dos códigos já entregues conferida contra ele.

## Situação das entregas (2026-12-08)

| # | Entrega | Situação |
|---|---|---|
| 1 | Decisão por descrição, guardada | em parte: um código por descrição idêntica na linha publicada (57 → 0); a chave única continua proposta |
| 2 | Descrição específica escolhida | em parte: a marca do PDF vai para a coluna própria; a escolha entre PDF e PNCP **ficou para a fase final** |
| 3 | Escolha do código com o catálogo da família, por API | **medida e recusada** (decisão do Diego, 2026-12-08): o pedido existe (`code_prompt.py`) e não é usado pela rotina |
| 4 | Conferidor de atributos por código | **feita** (`code_rules`; `CONTRATOS.md`, seção 14) |
| 5 | Tipo de comparação | **feita**; lista validada pelo Diego em 2026-12-08 |
| 6 | Enriquecida com trava | em parte: a trava por código está em vigor; gerar a enriquecida nova depende do modelo |
| 7 | Última porta de escopo | **não feita**: dependia do modelo; o escopo continua o das etapas 3 e 6 |
| 8 | Escolha do modelo por medição | **feita**: de 673 descrições, código específico sem contradição em 503 com o código atual e o conferidor, 247 com o Gemini 3.5 flash-lite (US$ 0,60) e 276 com o 3.6 flash (US$ 1,47); nas genéricas, os dois recuperam 13%. O Jev não foi medido (só para treino) |
| 9 | Catálogo atualizado | **ficou para a fase final**; todo código publicado existe no catálogo de hoje |

## Tipos de comparação (validados pelo Diego em 2026-12-08)

É por estes grupos que os preços passam a ser comparados. Entre parênteses, quantas
linhas da tabela caem em cada um em 2026-12-08. A lista mora nos arquivos de categoria.

- **Mudanças pedidas na validação:** a van de passageiros sai em três grupos (até 16
  lugares 914, acima de 16 lugares 207, lugares não informados 196) e cada picape em
  três (diesel, flex, combustível não informado): cabine dupla 398, 349 e 135; cabine
  simples 40, 148 e 49; cabine não informada 106, 145 e 163.
- **Viatura (29):** van de passageiros (1.317), picape cabine dupla (882), ambulância
  (840), hatch (679), caminhão de carga (568), sedan (549), SUV (524), automóvel de
  carroceria não informada (441), picape de cabine não informada (414), ônibus (408),
  furgão de carga (352), caminhão basculante (331), picape cabine simples (237), moto até
  160 cc (217), micro-ônibus (213), caminhão tanque ou pipa (163), moto de cilindrada não
  informada (148), caminhão baú ou frigorífico (130), utilitário (103), caminhão
  compactador (77), caminhão guincho ou guindaste (74), moto de 161 a 400 cc (42),
  transporte de presos (38), moto acima de 400 cc (38), combate a incêndio (27), cavalo
  mecânico (26), veículo sem tipo identificado (10), quadriciclo (5), perua (1).
- **Não letal (14):** espargidor spray (133), granada lacrimogênea ou de pimenta (104),
  bastão ou tonfa (90), granada de efeito moral ou luz e som (77), munição 37 a 40 mm
  (63), cartucho de dardos (56), dispositivo elétrico (48), munição de calibre não
  informado (48), espargidor gel ou espuma (47), munição calibre 12 (40), granada de
  efeito não informado (20), lançador (6), granada fumígena (5), sem tipo (0).
- **Câmera corporal (1):** câmera corporal (16).

Decidido na validação: caminhão de carga não se separa por tamanho (3/4, toco, truck) e
viatura caracterizada não é tipo próprio (só a de transporte de presos).

## Metas

| Medida | Hoje | Meta |
|---|---|---|
| Código com atributo contraditório, pelo conferidor de atributos (entrega 4) em `export_rows` | medir antes de trocar o código | 0 publicado sem aviso |
| Código com atributo contraditório, por conferência linha a linha (**confirmada na fase 8**) | 19% | 5% |
| Descrições idênticas com códigos diferentes | 57 | 0 |
| Classe errada | 0,3% | 0,3% ou menos |
| Linhas publicadas sem tipo de comparação | todas | 0 |
| Enriquecida que inventa (**confirmada na fase 8**; aqui, a trava por código da entrega 6) | 2,4% | 0,5% |
| Enriquecida vazia de sentido (**confirmada na fase 8**) | 0,8% | 0 |
| Descrições decididas à mão ou por subagente numa rodada | 14.273 | 0 |
| Custo por mil descrições novas | não medido | medido e com teto em `settings` |
| Linhas com código genérico da classe | 2,9% | declarado; pode subir, e é aceitável |

A última linha é de propósito: código genérico certo vale mais que específico errado.

## Fora desta fase

Treinar modelo local para escolher código (são 250 mil itens de catálogo; o caminho é
modelo de linguagem com resposta guardada). Fica como estudo se o custo incomodar.

## Riscos

- O gabarito tem erro (os próprios 19%). A medição usa as 817 linhas da auditoria, que
  têm veredito por quesito, e não a concordância cega com `package_reviews`.
- Os tipos de comparação são decisão de negócio: proponho a lista de viatura e não letal
  e você ou o Prof. Pedro valida (decisão 4 do README).
- Segunda exceção à regra "modelo fechado só para treino" (decisão 2 do README).

## Pronto quando

- Conferidor de atributos rodado em toda `export_rows`: taxa de contradição antes e
  depois da troca do código, e nenhuma linha publicada com contradição sem aviso. Antes
  de confiar nele, conferir que ele acusa as linhas de B com `codigo` =
  `atributo_contraditorio` (anotar quantas das acusadas por B ele pega).
- Medição dos três candidatos nas 500 descrições feita e a escolha registrada.
- Consulta: nenhuma `description_key` com dois códigos.
- Toda linha de `export_rows` com `tipo_comparacao`.
- Uma rodada de `atualizar` sem nenhuma decisão manual.

## Fica para a conferência final (fase 8)

- Conferência nova (`GABARITO.md`, seção 4): o código novo muda quase toda linha
  publicada, então o veredito antigo de B não vale para `codigo` nem `enriquecida`. A
  taxa de 5% (e as da enriquecida) só é declarada com `B2`.
- Deixar no diário: taxa do conferidor antes e depois, quantas linhas de B mudaram de
  código, e o custo por mil descrições medido.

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
