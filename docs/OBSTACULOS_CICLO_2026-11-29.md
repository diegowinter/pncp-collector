# Obstáculos e desafios do primeiro ciclo completo (28 e 29/11/2026)

Registro de tudo o que deu errado, ficou frágil ou foi resolvido às pressas na rodada
experimental de **viaturas + armas não letais** (extração dos PDFs, casamento item x
documento, catálogo CATMAT/CATSER e pacote de entrega). Serve de pauta para as próximas
sessões: revisar a fundação antes de transformar isto em pipeline.

Como ler cada item:

- **O que aconteceu**: o problema, com o número medido quando existe.
- **Remendo**: o que foi feito na hora para a entrega sair.
- **A rever**: o que continua errado ou frágil e precisa de decisão ou de trabalho.

Os números são os medidos durante a rodada. Onde não medi, está dito.

## Resumo da rodada

| Etapa | Entrada | Saída | Custo |
|---|---|---|---|
| Fase 6, extração dos PDFs (Gemini em lote) | 27.645 PDFs | 27.332 lidos, 117.131 itens | US$ 49,91 |
| Fase 7, casamento (regras + modelo de texto) | 32.115 preços | 22.879 casados (71%) | US$ 0,91 |
| Fase 8, catálogo (Luna via OpenRouter) | 26.103 descrições | 94% com classe, 52% com item | US$ 8,96 |
| Categorias das classes (subagentes Sonnet) | 15.265 classes | 122 com categoria | assinatura |
| Pacote (subagentes Sonnet, 3 passos + retrabalho) | 15.763 preços avaliados | 9.091 no pacote | assinatura |

Do preço casado ao pacote, 42% saiu. Do total de preços da fatia (32.115), 28% chegou à
entrega. A meta dita por Diego no início ("todos casem, a menos que a compra realmente não
tenha o item") não foi atingida.

Estado do código: **nada commitado**. Ver a seção 9.

---

## 1. Fundação: coleta e dados de base

### 1.1 O resultado só é buscado para itens de interesse
- **O que aconteceu**: o passo C busca o preço homologado só dos itens que o classificador
  marca como de interesse. No casamento, o lado da compra tem só esses itens; o documento
  lista tudo o que o fornecedor ganhou. Essa assimetria é a causa raiz do casamento errado
  (seção 4.1): "só um item de interesse tem esse preço" não quer dizer "só um item da compra
  tem esse preço".
- **Remendo**: exigir um segundo sinal além de fornecedor e preço.
- **A rever**: avaliar buscar os resultados de TODOS os itens das compras que entram no
  casamento (custo de chamadas ao PNCP), para o desempate ser entre todos os itens reais.

### 1.2 A fatia foi filtrada por compra, não por item
- **O que aconteceu**: a fatia escolhe compras que têm viatura ou não letal; casamento,
  catálogo e o primeiro export rodaram em todos os itens de interesse dessas compras
  (fardamento, TI, munição). 1.849 preços casados eram de outras categorias; cerca de
  US$ 0,85 gastos com eles; computadores apareceram no pacote.
- **Remendo**: filtro por item no export e nos lotes dos subagentes.
- **A rever**: toda etapa depois da leitura dos PDFs precisa aceitar filtro por item, não
  só `compra_keys`. Hoje `match_inputs`, `seed_catalog_matches` e afins só filtram por compra.

### 1.3 A capa da ata não traz UF
- **O que aconteceu**: o endpoint de atas não devolve UF. O export usa a UF mais comum dos
  contratos do mesmo órgão; 147 linhas do pacote ficaram sem UF.
- **A rever**: buscar a UF em outra fonte (cadastro do órgão, endpoint da compra).

### 1.4 Catálogo federal defasado
- **O que aconteceu**: o CATMAT/CATSER carregado é o arquivo que o pipeline antigo baixou em
  03/07/2026 (247.671 materiais e 2.921 serviços ativos). Cinco meses de ativações e
  desativações não estão refletidos.
- **A rever**: baixar de novo do Compras.gov e criar rotina de atualização.

### 1.5 Mais de um preço válido por item
- **O que aconteceu**: o pacote leva todos os resultados válidos do item (situação
  "Informado", valor > 0), não só o vencedor. Dos 9.538 preços aprovados, 20 não eram o
  primeiro colocado; um item tem 15 preços no pacote e **não foi aberto para ver o que é**.
- **A rever**: decidir se o pacote leva só o vencedor; investigar o item de 15 preços.

### 1.6 O órgão descreve o item com o nome da classe do catálogo
- **O que aconteceu**: muitos itens chegam do PNCP como "Automóvel", "Veículo pick-up",
  "Caminhão Carga", "Projétil não letal". Há também descrição de catálogo errada: um
  "Espargidor defensivo" numa compra de material de artesanato. O texto do PNCP sozinho não
  sustenta nem a classificação nem a escolha do código.
- **A rever**: tratar a descrição do PNCP como pista fraca quando ela é só o nome de uma
  classe; a descrição de verdade está no documento.

### 1.7 Venda de bem usado entra como compra
- **O que aconteceu**: leilões e alienações de veículos (descrição com placa e chassi, preço
  de usado) aparecem como itens homologados. 297 preços saíram do pacote como "venda usado",
  identificados só na leitura dos subagentes.
- **A rever**: identificar alienação na origem (modalidade da compra, tipo de instrumento)
  em vez de inferir pela descrição.

---

## 2. Classificador local de itens (fase 5)

### 2.1 Marca como "viatura" o que a própria definição exclui
- **O que aconteceu**: entre os preços casados de "viatura", por classe do catálogo:
  seguro de veículo 3.828; locação cerca de 520; serviço de transporte 412; manutenção 206;
  componentes e peças de veículo 382; acessórios de motor 180; máquinas (carregadeira,
  trator, retroescavadeira, motoniveladora) cerca de 410; "carro carga" 76; brinquedos 32;
  triciclo 30. No lote piloto aleatório, 43% das descrições de "viatura" saíram na triagem.
  No total, das 13.424 descrições de viatura, 3.878 saíram por regra (preço abaixo de
  R$ 5 mil ou unidade de locação) e 1.676 pelos subagentes.
- **Remendo**: triagem por subagente e regras de preço e unidade.
- **A rever**: retreinar o classificador. O padrão do erro é a descrição do item ser a do
  próprio veículo ("Fiat Toro, placa..., cobertura total"; "caminhão com motorista"). A
  unidade (mês, km, serviço) e o preço são sinais que o classificador não usa. As 14.273
  decisões de `package_reviews` servem de gabarito.

### 2.2 Em arma não letal, classifica acessório e coisa sem relação
- **O que aconteceu**: das 849 descrições, 180 saíram: porta-tonfa, coldre, bateria,
  carregador e datakit de taser, simulacro de granada, airsoft, munição BB, fardamento,
  boné, chinelo, spray de inseticida, sarnicida, desodorante, tinta, câmara espaçadora de
  uso médico. A regex de taser (`spark`, `incapacitante`) também traz ruído.
- **A rever**: mesmos dados de retreino; rever a regex de taser.

### 2.3 Fronteiras de categoria que ninguém decidiu
- **O que aconteceu**: casos em que cada subagente decidiu de um jeito, ou em que a regra
  foi criada no meio da rodada:
  - projétil de elastômero e cartucho 40 mm: o classificador diz "não letal", a definição
    diz "munição". Na entrega virou o grupo "munição não letal";
  - UTV: um lote manteve como viatura, outros puseram fora;
  - ciclomotor 50 cc, quadriciclo, triciclo motorizado, carro elétrico de baixa velocidade;
  - caminhão chassi-cabine (viatura) contra chassi avulso (fora);
  - granada fumígena de sinalização, projétil iluminativo;
  - compra de veículo usado pelo órgão (viatura) contra venda de usado (fora);
  - kit de taser com acessórios (entra) contra acessório avulso (fora);
  - ambulância, ônibus escolar e caminhão de lixo contam como "viatura" de segurança pública?
    Entraram, porque a definição diz "veículo motorizado completo".
- **A rever**: Diego decidir cada fronteira e escrever nas definições de `item_rules.py`.

### 2.4 Três categorias não têm classe no catálogo
- **O que aconteceu**: seleção, testes de proficiência e controle de acesso não ganharam
  nenhuma classe na leitura do catálogo; esses serviços caem em classes genéricas do CATSER.
- **A rever**: essas categorias não vão poder usar a classe do catálogo como filtro.

---

## 3. Extração dos PDFs (fase 6)

### 3.1 Limites da conta do Gemini pararam a carga várias vezes
- **O que aconteceu**: teto mensal de gasto (429), crédito pré-pago esgotado (402, duas
  vezes), limite de 20 GB da Files API (os JSONL de lote ficam 30 dias, não 48 horas). O
  crédito acabou de vez antes da fase 8.
- **Remendo**: apagar o JSONL depois de coletar; esperar quando o armazenamento enche;
  variante temporária pelo OpenRouter para a fase 8.
- **A rever**: checar saldo e teto antes de cada carga; a produção depende de uma conta
  pré-paga sem alerta.

### 3.2 Falhas técnicas na carga
- **O que aconteceu**: `Infinity` no JSON derrubou o `--coletar`; "Upload has already been
  terminated" no envio; 33 erros de envio numa rodada; medo real de perder resultado pago.
- **Remendo**: limpeza de não finitos, gravação linha a linha quando o bloco falha, sessão
  nova a cada tentativa de upload.
- **A rever**: `pg_dump` de segurança de `file_extractions` ainda não foi feito.

### 3.3 Arquivos que não foram lidos
- **O que aconteceu**: 313 erros de extração (216 reenviáveis, não reenviados); 562
  arquivos que não são PDF; cerca de 100 PDFs acima de 18 MB, que gastam três tentativas
  antes de desistir. No pacote, 113 contratos tinham arquivo no PNCP e não foram lidos.
- **A rever**: reenviar os erros; marcar "grande demais" na primeira tentativa; decidir o
  que fazer com não-PDF e com PDF grande (dividir, outro modelo).

### 3.4 Documento sem lista de itens
- **O que aconteceu**: 1.976 PDFs lidos sem nenhum item: 1.305 só com valor global, 617 que
  são outro documento, 19 ilegíveis. Há nota de empenho, termo aditivo e relatório
  publicados no lugar do contrato.
- **A rever**: os "só valor global" só casam pela capa (seção 4.5).

### 3.5 Qualidade do texto extraído
- **O que aconteceu**, visto pelos subagentes ao ler as linhas:
  - OCR quebrado e acentuação corrompida ("vêiculô rrpo prck-up; MôLôr diêseLturbê");
  - números colados: "201 lugares", "151 lugares", "161 lugares" (20+1, 15+1, 16+1);
  - valores sem unidade ou trocados ("potência de 1,3 kgf.m", "tanque 5 L", "12M.");
  - linha que não é item: "Processo automático de inscrição do empenho em restos a pagar",
    "Item 04", "VMISEA - GERAL", "GRSS-601/Azul", "Valor que se empenha para aquisição de...";
  - descrição cortada no meio (parte vem da extração, parte dos meus cortes nos lotes);
  - marca e modelo em campo separado (`marca`), que não chega à descrição.
- **A rever**: validar a linha extraída antes de usá-la (tem cara de produto?); guardar o
  texto inteiro; aproveitar o campo `marca`; medir a taxa de linha ruim, que não foi medida.

### 3.6 Leitura de documento que não podia ter o item
- **O que aconteceu**: 3.138 contratos lidos (US$ 5,00) eram de fornecedor sem nenhum preço
  de interesse na compra. A capa do contrato já dizia isso.
- **A rever**: cortar esses contratos antes do download.

### 3.7 O modelo barato julga mal
- **O que aconteceu**: o gemini-3.5-flash-lite deu confiança "alta" a ligações com preço 30%
  diferente; a confiança do modelo não serve sozinha.
- **Remendo**: toda resposta de modelo passa por conferência em código.

---

## 4. Casamento item x ata/contrato (fase 7)

### 4.1 Fornecedor e preço iguais não bastam (o erro mais grave)
- **O que aconteceu**: a regra aceitava como firme "mesmo fornecedor, mesmo preço,
  candidato único". Caso real: "espargidor defensivo" de R$ 40 ligado a "argolas de
  acrílico". Eram 819 ligações sem nenhum outro sinal. Diego: "inadmissível".
- **Remendo**: `_confirmation` em `match_rules.py` exige número do item, descrição parecida,
  quantidade igual maior que 1, ou compra de um item só. A mesma exigência vale para a
  conferência das respostas do modelo. Casados na fatia: de 23.088 para 22.879.
- **A rever**: ver 4.2; a causa raiz é 1.1.

### 4.2 Mesmo com o sinal, ainda passa linha errada
- **O que aconteceu**: no retrabalho, com a linha do PDF na frente, os subagentes acharam
  ligações "confirmadas" que não eram o item: "Caminhão Carga" ligado a "sonda uretral",
  "Veículo van" a "saco de lixo", "Ônibus" a texto de empenho, moto a picape. No pacote
  inteiro, 78 preços saíram como contradição. A suspeita, **não verificada**, é o sinal
  "+numero": o documento numera os itens por lote, e o número coincide por acaso com o
  número do item na compra.
- **A rever**: medir quantas ligações se apoiam só em "+numero"; exigir descrição
  compatível junto; revisar por amostra as ligações que ficaram, o que não foi feito.

### 4.3 Uma trava minha no export escondeu o problema e estragou descrições
- **O que aconteceu**: antes de corrigir a regra, pus no export "a linha do PDF só vale se
  tiver palavra em comum com a descrição do PNCP". Depois da correção ela ficou sem sentido,
  mas continuou lá: descartou a linha certa em 606 preços ("Automóvel" contra "Veículo
  automotivo, sedan híbrido...") e os subagentes escolheram código genérico. Também escondia
  os casamentos errados de 4.2.
- **Remendo**: trava removida no script do pacote; 1.285 preços refeitos.
- **A rever**: a trava continua em `plaseg_export.py` (`specific_description`); remover.

### 4.4 Quase 30% dos preços não casam
- **O que aconteceu**, pela regra final: casado 21.742; fraco 4.757; pendente 5.108
  (fornecedor ausente nos documentos lidos 2.133; sem documento lido 1.808; fornecedor
  presente sem preço igual 1.167); grupo 508. O modelo de texto recuperou cerca de 1.100.
- **A rever**: o resgate pelo PDF (modelo lendo o documento) não foi feito, por falta de
  crédito. Os preços que viraram "fraco" depois da correção não voltam ao modelo, porque a
  compra já consta como enviada (`open_match_offers`).

### 4.5 Casamento pela capa do contrato
- **O que aconteceu**: quando a lista não casa, vale fornecedor + valor global
  (`contrato:soma`, `total_item`, `parcial`). Dois problemas: o "parcial" com preço unitário
  baixo é coincidência (corte subido para R$ 100, valor arbitrário); e o item não é
  localizado no PDF. No pacote, 403 preços saíram por não haver arquivo publicado e 128
  ficaram com link do contrato sem linha lida.
- **A rever**: Diego decidir se os 128 ficam. Regra dele: o item tem de estar associado a uma
  ata ou contrato com arquivo.

### 4.6 Um preço em vários documentos
- **O que aconteceu**: um preço pode ligar a uma ata e a vários contratos (há casos com mais
  de dez). O pacote mostra um só, pela ordem "ata antes de contrato, com linha antes de sem
  linha, mais recente"; os demais vão em "Outros PDFs". A ordem foi escolha minha.
- **A rever**: definir qual documento representa o preço e se o contrato derivado da ata
  deve aparecer (pendência antiga dos contratos derivados).

### 4.7 Unidade e quantidade não são comparadas
- **O que aconteceu**: preço por grama (espargidor a R$ 0,75), por mês, por km. O casamento
  e o pacote tratam tudo como preço unitário.
- **A rever**: normalizar a unidade ou excluir explicitamente.

### 4.8 Problemas menores de implementação
- `NotNullViolation` em `request_map` no upsert dos pedidos ao modelo.
- Nome de regra maior que a coluna `method` (varchar 40) derrubou a regravação.
- A etapa com modelo roda no Gemini em lote; sem crédito, não roda.

---

## 5. Catálogo CATMAT/CATSER (fase 8)

### 5.1 A escolha do item ficou fraca
- **O que aconteceu**: o modelo escolhia a classe e depois o item, vendo só 2 itens por
  classe candidata (`ITEMS_PER_CLASS = 2`). Resultado: 48% das descrições sem item; e o item
  preso à classe (um hatch posto em "veículo transporte", que não tem hatch). Quando os
  subagentes refizeram com o catálogo inteiro na frente, só repetiram a escolha do modelo em
  11 de 101 casos do piloto.
- **Remendo**: código refeito pelos subagentes, com a família inteira (692 itens de veículo,
  84 de não letal e munição).
- **A rever**: a fase 8 como está (`catalog.py`) não serve para o item. O desenho combinado
  com Diego e não implementado: vetores do catálogo ativo, itens mais próximos, modelo só
  para desempatar.

### 5.2 O "item mais próximo" por palavras é ruim
- **O que aconteceu**: busca TF-IDF dentro da família: hatch 1.0 foi para pick-up, sedan
  para pick-up, moto trail para quadriciclo. Palavras soltas ("flex", "5", "4") dominam.
- **A rever**: `NearestItems` ficou no código e é usado por `plaseg_export.py`; não usar
  para decidir sozinho.

### 5.3 Os vetores erram um quarto das classes
- **O que aconteceu**: no piloto, gemini-embedding-2 achou a classe certa em 76%; bge-m3 em
  65%; qwen3-8b em 22%. Em 5,6% das descrições nenhuma classe certa chegou aos candidatos
  (motocicleta, spray de pimenta e Spark Z3 ficaram "sem classe").
- **A rever**: os vetores dos itens do catálogo nunca foram calculados.

### 5.4 O grupo do catálogo não coincide com as nossas categorias
- **O que aconteceu**: tonfa, bastão e aparelho de choque estão em "Vestuários"; o grupo
  "Armamento" é quase todo arma de fogo; caminhão basculante está em "Equipamentos para
  construção". Classes irmãs dividem o mesmo produto (automóvel, veículo passeio, veículo
  transporte pessoal; pick-up, camioneta, utilitário).
- **Remendo**: leitura das 15.265 classes por subagentes; 122 com categoria
  (`catalog_classes.category`, `docs/catalogo_classes_categorias.csv`).
- **A rever**: essa categoria não é usada pelo código ainda. O primeiro subagente leu só
  3.339 classes e declarou pronto; o resto foi relido depois. Uniformes genéricos e
  "equipamentos para comunicação por rádio" ficaram como "outros" por julgamento.

### 5.5 O catálogo não tem o item
- **O que aconteceu**: tipos sem item nenhum: SUV híbrido, moto de 250 a 300 cc e big trail,
  van elétrica, ônibus elétrico, ambulância sobre picape flex, caminhão com cesto aéreo,
  hidrojato, poliguindaste, lançador de 40 mm, lançador Byrna, munição de 10 mm, projétil de
  luz e som 40x46, granada de pimenta, granada "bailarina". E itens do catálogo com atributo
  datado ("ônibus, ano/modelo 2003/2003").
- **Remendo**: item genérico da classe ("NOME: ...") ou o mais próximo, com confiança baixa.
- **A rever**: 381 linhas do pacote estão em item genérico; 436 com confiança baixa. Decidir
  se item genérico é aceitável na entrega.

### 5.6 Confiança do modelo
- **O que aconteceu**: as 356 descrições com confiança "baixa" estavam quase todas erradas
  ("Kit Spark Elite" virou "vela automotiva"). O gpt-oss-120b errava com confiança alta.
- **Remendo**: confiança baixa tratada como sem classe.

### 5.7 OpenRouter temporário
- **O que aconteceu**: `catalog_openrouter.py` e `openrouter.py` existem só porque o Gemini
  ficou sem crédito. O modo em lote do OpenRouter foi integrado e não validado; dois lotes
  de 100 ficaram rodando lá sem uso. O `seed` estourou 65.535 parâmetros na primeira carga.
- **A rever**: apagar a variante quando o Gemini voltar; o caminho de produção (Gemini em
  lote) nunca rodou de ponta a ponta.

---

## 6. Subagentes (triagem, código e descrição enriquecida)

### 6.1 Não é pipeline
- **O que aconteceu**: cerca de 150 execuções de subagente Sonnet lançadas à mão numa
  conversa, com consumo na casa de 30 milhões de tokens (não medi o total exato). Não roda
  sozinho, não é reproduzível e depende do limite da assinatura (estourou o limite de 5
  horas no fim).
- **A rever**: usar as decisões gravadas como gabarito para treinar a etapa automática.

### 6.2 O catálogo não cabia na leitura
- **O que aconteceu**: o catálogo de veículos era grande demais; cada subagente improvisou
  um resumo. Lotes 4 e 8 foram refeitos com um catálogo compacto oficial; **os lotes 1, 2,
  3, 5 e 7 do passo 1 não foram refeitos** e têm código escolhido com leitura parcial.
- **A rever**: refazer esses 5 lotes (1.500 descrições) se a precisão do código importar.

### 6.3 Instruções ambíguas e decisões diferentes entre lotes
- **O que aconteceu**: o piloto mostrou buracos (airsoft, kit, descrição vaga, leilão, PNCP
  contra PDF). Mesmo depois, lotes diferentes decidiram diferente os casos da seção 2.3. Os
  códigos de espargidor se sobrepõem e cada lote escolheu por um critério.
- **A rever**: não houve conferência de consistência entre lotes.

### 6.4 A descrição enriquecida inventava
- **O que aconteceu**: o lote levava o tipo deduzido na triagem e, no retrabalho, o objeto
  do contrato. "Viatura descaracterizada" virou "viatura descaracterizada do tipo furgão".
- **Remendo**: refeita só a partir da descrição específica (8.376 textos).
- **A rever**: 43% ainda têm palavra que não está na origem, quase sempre forma diferente
  ("pick-up" e "picape") ou tradução de marca; não separei o que é invenção. Descrições
  acima de 400 caracteres foram cortadas mecanicamente no fim, perdendo atributos. Marca
  traduzida por conhecimento do modelo ("H9" virou "SUV") é inferência.

### 6.5 Disciplina de execução
- **O que aconteceu**: subagentes usaram shell e scripts contra a instrução, gravaram
  arquivos fora da pasta, colidiram em `/tmp`, gravaram arquivo parcial, digitaram id
  errado, e vários só conferiram a contagem. O primeiro lançamento foi um mal-entendido meu
  (preparei uma tarefa com OpenRouter; Diego queria o próprio subagente julgando).
- **Remendo**: conferência minha, id por id, de todo arquivo.

---

## 7. Pacote e export

### 7.1 Dois caminhos de export divergentes
- **O que aconteceu**: `src/pncp_collector/plaseg_export.py` (comando `exportar-plaseg`) e
  `monta_pacote.py` (que gerou a entrega) fazem coisas diferentes. Só o segundo tem a
  triagem, o retrabalho, a regra "sem arquivo, fora" e a enriquecida.
- **A rever**: unificar; hoje o comando oficial gera um pacote pior que o entregue.

### 7.2 A unidade da linha mudou em relação ao pipeline antigo
- **O que aconteceu**: o antigo tinha uma linha por par item x código; o novo, uma por
  preço, com um código só. Há uma coluna a mais ("Descricao Enriquecida").
- **A rever**: confirmar com quem consome o arquivo.

### 7.3 Filtro de preço mínimo
- **O que aconteceu**: saiu "viatura" abaixo de R$ 5 mil (2.950 preços) e o que está 20
  vezes acima ou abaixo da mediana da classe (76). Os dois cortes são arbitrários. Ficaram
  no pacote cerca de 150 viaturas abaixo de R$ 20 mil e 23 acima de R$ 3 milhões, não
  conferidas. O filtro do pipeline antigo (faixas por categoria, IQR) não foi portado.

### 7.4 Texto pobre até o fim
- **O que aconteceu**: 828 linhas têm descrição específica de até 40 caracteres; 9 não têm
  produto nenhum ("Item 04"). Nenhuma fonte tem mais texto.
- **A rever**: decidir se linha sem especificação serve como referência de preço.

### 7.5 Arquivos espalhados
- **O que aconteceu**: o Excel aberto bloqueou a regravação várias vezes e gerou arquivos
  com sufixo (`_v2`, `_012411`, `_130942`, `_141459`). Em `data/export/` há versões antigas
  misturadas. A entrega válida está só em `data/export/entrega/`.
- **A rever**: limpar `data/export/`.

---

## 8. Processo e minhas falhas

- **Estimativas erradas, várias vezes**: custo da extração, tokens do catálogo, "alguns
  milhões" de tokens de subagente que viraram dezenas, 30 a 40 lotes que viraram mais de 100.
- **Otimismo antes de medir**: disse "o documento está certo, a linha não" sobre o
  casamento errado; disse que a escolha do item estava boa antes de comparar.
- **Remendo que virou problema**: a trava da seção 4.3.
- **Pouca leitura de amostra**: várias etapas foram validadas por contagem e por amostras
  pequenas. Não houve revisão humana sistemática de nada.
- **Edição por heredoc** gerou byte nulo e escapes quebrados; passei a gravar arquivos.
- **Recortes e limiares escolhidos por mim** sem validação: R$ 5 mil, R$ 100 no parcial,
  fator 20, similaridade 0,34, 8 classes vizinhas, 400 caracteres.

---

## 9. Estado do código e dos dados

- **Nada commitado.** Alterados ou novos: `cli.py`, `config.py`, `db.py`, `file_rules.py`,
  `files.py`, `gemini.py`, `models.py`, `match_rules.py`, `match_prompt.py`, `matching.py`,
  `catalog.py`, `catalog_rules.py`, `catalog_openrouter.py`, `openrouter.py`,
  `plaseg_export.py`, quatro arquivos de teste novos, três migrações SQL, `pyproject.toml`.
- **`data/` está no `.gitignore`**: todo o material do pacote (`data/export/pacote_dados/`:
  instruções, lotes, decisões, scripts) e a entrega **não estão versionados** e só existem
  nesta máquina.
- **Tabela `package_reviews`** foi criada por script, sem modelo em `models.py` e sem
  migração. As colunas `catalog_classes.category*` têm migração.
- **Banco local**: as tabelas `item_matches`, `item_match_status`, `item_catalog_matches`,
  `file_extractions` só existem no PostgreSQL local (porta 5433).
- **Código temporário a apagar**: `scripts/fatia_viatura_nao_letal.py` (cresceu muito além
  de "descartável"), `catalog_openrouter.py`, `openrouter.py`.
- **Testes**: 267 passando, mas nada do pacote (`monta_pacote.py`, retrabalho, entrega) tem
  teste.

---

## 10. Decisões pendentes de Diego

1. O pacote leva só o preço vencedor ou todos os válidos? (1.5)
2. As fronteiras de categoria da seção 2.3.
3. Ambulância, ônibus escolar e caminhão de serviço contam como viatura PLASEG?
4. Os 128 preços ligados pela capa, com arquivo e sem linha lida, ficam? (4.5)
5. Item genérico do catálogo é aceitável na entrega? (5.5)
6. Linha sem especificação serve como referência de preço? (7.4)
7. Qual documento representa o preço quando há ata e contratos? (4.6)
8. Quem consome o arquivo aceita a unidade "uma linha por preço" e a coluna nova? (7.2)

## 11. Ordem sugerida para as próximas sessões

1. **Guardar o que existe**: commitar o código, tirar `pacote_dados` de dentro de `data/`
   ou versionar de outro jeito, `pg_dump` das tabelas novas.
2. **Fundação**: resultados de todos os itens das compras do recorte (1.1); filtro por item
   nas etapas (1.2); identificação de alienação (1.7).
3. **Classificador**: retreino com `package_reviews`, usando unidade e preço (2.1, 2.2),
   depois das fronteiras decididas (2.3).
4. **Extração**: validação da linha extraída (3.5); corte por fornecedor antes do download
   (3.6); reenvio dos erros e PDFs grandes (3.3).
5. **Casamento**: medir e endurecer o sinal "+numero" (4.2); resgate dos fracos e pendentes
   (4.4); unidade (4.7).
6. **Catálogo**: redesenho da escolha do item (5.1), usando a categoria das classes (5.4).
7. **Export**: um caminho só (7.1), com o filtro de preço portado (7.3).
