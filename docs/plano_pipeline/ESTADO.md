# Estado do plano

Atualizado ao fim de cada sessão. A parte 1 é para o Diego ler em um minuto. A parte 2 é
a memória técnica das sessões.

## 1. Painel do Diego

**Hoje:** fase 8 (conferência final) com tudo medido e as correções sem custo feitas
(2026-12-09; ver "Correções feitas" abaixo). Rodei o sistema do começo ao fim nas 4 categorias
ligadas (viatura, não letal, câmera corporal e drone, que você ligou), testei 100 compras
de cada uma das 11 que nunca tinham rodado e os ajudantes conferiram, uma a uma, cerca
de 1.500 linhas e 88 PDFs. **O que bateu:** rodar de novo não muda nada nem gasta nada;
derrubar o sistema no meio e rodar de novo retoma sem pagar duas vezes; nenhum item some
na leitura de PDF longo. **O que não bateu:** das linhas publicadas hoje, 88,5% estão
certas em escopo, ligação ao PDF e preço (meta 97%); preço errado 1% (meta 0,5%); código
do catálogo contraditório 11% (meta 5%); 1 documento em 8 tem algum erro de leitura (meta
1 em 20), embora só 1 preço unitário em 637 estivesse errado; e de cada 100 preços que
ficaram de fora, 11 eram bons. A câmera corporal, que está ligada, só tem 44% das linhas
certas. Das 11 categorias novas, só equipamento de TI passou de 90%; as de serviço ficaram
entre 25% e 48%. Tudo isso está na lista de correções, com a etapa responsável. Gasto da
fase: cerca de US$ 21 (estimado 21); teto do dia e do mês em US$ 36.
**Correções feitas depois da sua resposta "misto" (2026-12-09, sem gasto):** a câmera de
vigilância saiu da câmera corporal (18 → 11 linhas, todas corporais); 6 de 7 preços bons
que ficavam de fora por vírgula deslocada voltaram, com o valor certo; preço de lote
escrito "2.1" passou a ser ligado; regras de escopo nas 11 categorias novas; o gasto de
uma rodada que cai passou a contar no teto. As 30 linhas que mudaram foram conferidas:
28 certas, nenhum preço errado. **Ficaram, com a causa anotada:** reler PDFs lidos com o
pedido antigo (custa; medir antes), código do catálogo que segue o texto do catálogo e
não o produto entregue (granada, drone), 26 preços com fornecedor trocado entre linhas
do documento, e o vestuário, que pede redefinir a categoria. Detalhe na lista de
correções do arquivo da fase 8.
**Depois, no mesmo dia:** o teste de releitura de 300 PDFs antigos (US$ 0,53, você disse
sim) não mudou nenhum preço publicado: reler todos (~US$ 14) não vale. O código do
catálogo passou a conferir peso, motores e asa no drone e alcance e efeito no não letal:
54 linhas trocaram código que contradizia o produto pelo genérico. Antes da rodada
completa ficam só o fornecedor trocado (26 preços, regra discutível) e o vestuário.
O vestuário foi redefinido (sua resposta: farda, bota e boné entram) e o teste refeito,
sem custo: de 12 para 80 linhas publicadas, 65% certas (antes 42%; meta 90%). Depois
(sua resposta "sim") acessório avulso, SAMU e uniforme administrativo foram barrados:
69 linhas, 77% certas, nenhuma fora do escopo. Com roupa e bota de incêndio dentro (sua
resposta "sim"): 80%. Sobram dúvidas em roupa de motociclista e contrato vago.
**Fornecedor trocado (2026-12-10, "pode seguir"):** preço de mesmo número e mesmo valor
com outro fornecedor no PDF passou a ser ligado quando há mais um sinal do item: 9 linhas
novas, todas conferidas. Nada mais pendente antes da rodada completa, que espera sua ordem. Nas categorias ativas saíram 3 linhas, todas erradas.
Rodar as 11 categorias novas custaria cerca de US$ 440 (TI sozinha, US$ 344).
**Fase 7** (2026-12-08): pronta, falta a conferência final. Uma categoria nova agora
entra por seis comandos, sem programar: criar, rotular, treinar, catálogo, teste (200
compras) e ativar. O `status` mostra em que passo cada uma está. **A câmera corporal** foi
refeita pelos comandos: continua com as mesmas 16 linhas e ganhou 2 (de 6 PDFs novos),
18 no total. **O drone** fez o teste: 96 linhas publicadas de 237 preços em 200 compras,
por US$ 1,90 (estimado US$ 1,73). Ele ainda não está ativo: falta você conferir as 96
linhas (fase 8); a carga inteira dele custaria cerca de US$ 3,30 a mais. **Achado do
teste:** 58 drones ficaram sem código do catálogo, porque a busca não liga "drone" à
classe "veículos teleguiados"; fica para a fase final. Medi também se dava para encurtar a
previsão de 1 hora quando entra categoria: não dá. No caminho, consertei um defeito antigo:
descrição que entrava na fila do catálogo numa rodada que caía nunca era enviada de novo.
Gasto da fase: US$ 1,92 (teto do dia em US$ 12, a seu pedido).
**Fase 6** (2026-12-08): pronta com ressalva, falta a conferência final. Você validou
a lista de tipos de comparação, com duas mudanças: a van foi separada em até 16 lugares e
acima de 16, e a picape em diesel e flex. Ficaram duas partes para a fase final, as duas
sem custo: escolher a melhor descrição entre a do PDF e a do PNCP, e atualizar o catálogo
federal. O que foi feito, aplicado na
tabela final: o sistema confere o código do catálogo contra a descrição (potência, câmbio,
combustível, lugares, tração, tipo de veículo) e, quando o código diz uma coisa e a
descrição outra, troca pelo código genérico do tipo, com aviso. Nas 817 linhas conferidas,
o código errado caiu de 18,7% para 7,7% (meta 5%, a confirmar na conferência final).
Nenhuma descrição igual tem mais de um código (eram 57) e toda linha tem o tipo de
comparação (sedan, picape cabine dupla, moto até 160 cc...). **O preço disso:** 3.610 das
9.607 linhas (38%) ficaram com código genérico; antes eram 3%. O plano já previa
("genérico certo vale mais que específico errado"), mas o número é alto. O modelo pago
foi medido duas vezes e não resolve (devolve código coerente a 13 de cada 100 dessas
linhas): você decidiu não usá-lo (pergunta 1, resposta b). A descrição
enriquecida que afirmava coisa que o texto original não diz deixou de sair (516 linhas
ficaram sem ela), e 5.807 linhas ganharam a marca que o PDF traz. Sem custo.
**Fase 5** (2026-12-08): pronta, falta a conferência final. O sistema agora compara
o preço e a quantidade do PNCP com o que está escrito no PDF antes de publicar, e cada
linha da tabela final diz se o preço foi conferido e com que confiança. O caminhão de
R$ 11 milhões saiu com o preço de uma unidade (35 linhas corrigidas pelo PDF, com aviso);
aluguel mensal não sai mais como compra; preço ligado a um PDF que mostra outro valor fica
guardado com o motivo; e contrato que não descreve o item não é entregue (sua pergunta 2,
resposta padrão). Nas 817 linhas conferidas: preço com problema foi de 2,8% para 1,0%
(meta 0,5%), casamento errado de 0,6% para 0,4% (meta 0,2%). Saíram 94 linhas que tinham
problema apontado. A tabela final foi de 8.990 para 9.602 linhas (já com a releitura dos PDFs e com a etapa
do código do catálogo, que você liberou e rodou no mesmo dia). Gasto: US$ 0,36.
**Dois pontos abaixo do plano na fase 5:** as três metas de erro melhoraram mas não
chegaram ao alvo (o que sobra é descrição vaga dos dois lados e potência ou câmbio do
veículo, que é assunto da fase 6); e saíram 13 linhas que estavam certas, de 660 (2%;
o limite era 1%); depois da etapa do código ficaram 11 (1,7%). Seis delas sairiam mesmo
sem as regras novas, por causa da fase 4.
**Código do catálogo (08/12):** 744 descrições novas receberam código automático
(US$ 0,33). Cerca de 890 linhas da tabela têm código automático, de confiança baixa: é o
que a fase 6 vai melhorar.
**Fase 4** (2026-12-08): todo documento lido do
PDF agora passa por uma conferência automática, sem custo: ela marca a linha com conta que
não fecha, a linha que não é item (texto de empenho, total) e a linha repetida, sem apagar
nada. Dos 29 mil documentos lidos, 1.980 têm alguma linha marcada; nenhuma linha "não é
item" ou com conta errada fica sem marca (eram 284 e 2.457). O documento longo que o
Gemini cortava não é mais jogado fora: vai em partes. No teste, três contratos de 27 a 35
páginas lidos em partes saíram iguais à leitura inteira (164 itens de 164), e dos 13
documentos com erro conhecido só 2 continuam com erro (o plano aceitava até 2). O sistema
também deixou de ler contrato de fornecedor que não ganhou nada na compra (1.668 arquivos
a menos). A releitura de 493 documentos que falharam ou foram reprovados (cortados,
bloqueados, grandes demais, Word, ZIP, atas sem fornecedor) foi enviada e volta em até
24 h; o próximo `atualizar` recolhe. 92 arquivos sem conserto (RAR, DOC antigo, PDF
bloqueado que é só imagem) ficaram registrados como ilegíveis. Gasto da fase: cerca de
US$ 1,90, com o seu sim.
**Aviso de custo:** os lotes enviados em 05/12 custaram US$ 5,52 de verdade, e não os
US$ 2,41 estimados (documentos longos eram repetidos três vezes, pagando cada vez).
Corrigi a causa e lancei a diferença na conta do teto: o mês está em US$ 8,85 de 20.
**Fica abaixo do plano:** as atas sem fornecedor eram 261 (meta: menos de 50). As 174 que
importam hoje foram para a releitura; se todas voltarem certas, sobram cerca de 95, que
são de compras fora das três classes ativas (não vale pagar para reler agora).
**Fase 3** (2026-12-07): o sistema marca em
cada item a natureza dele (compra, locação, serviço, seguro, peça, usado) logo no começo,
antes de gastar com PDF, e cada classe diz no arquivo dela qual natureza quer. Locação não
é descartada: fica marcada, para um dia existir a classe "locação de veículo". No conjunto
de prova, dos itens "viatura" que seguem em frente, 96 de cada 100 são compra de veículo
(antes 45; meta 85), e só 0,7% das compras de verdade ficam para trás (limite 2%). Sua
amostra de 300 descrições ficou igual (95,7%). A tabela final passou de 9.087 para 8.990
linhas: as que saíram são locação que estava sendo entregue como compra. Sem custo.
**Segunda rodada (2026-12-07, a seu pedido):** o sistema passou a olhar também o título da
compra, mas só quando o item não diz nada e o título fala em locação do próprio bem da
classe ("locação de veículos"). Onze subagentes conferiram 1.020 itens de 11 classes sem
ver a decisão do sistema: dos 516 itens tirados, 2 eram compra de verdade; a regra do
título acertou 155 de 155.
**Terceira rodada (2026-12-07, a seu pedido): as outras classes.** Dois grupos de
subagentes conferiram cerca de 1.900 itens das classes fora de viatura. Peça avulsa,
acessório, curso e serviço agora ficam marcados. Bicicleta, uniforme e capacete só seguem
quando o item ou o título da compra falam de segurança pública (antes, 5 em cada 100
bicicletas e 18 em cada 100 uniformes eram da classe). Depois das regras, na amostra
nova: drone 100, arma de fogo 94, TI 89, munição 87, não letal 80, capacete e colete 78
em cada 100; compras certas tiradas por engano: 2 em 838. Medi também o órgão comprador como sinal e
não serve: a compra de segurança sai quase sempre em nome da prefeitura. **Seguem fracas:** uniforme
(50), bicicleta (33) e comunicação (38, número que conta como erro o celular comum, que
você decidiu que entra). Viatura não mudou. Nenhuma dessas classes está ligada na
entrega hoje, fora não letal e câmera corporal.
**Dois pontos abaixo do plano:** arma não letal foi de 75 para 79 em cada 100 (meta 90): o
que sobra é descrição genérica ("arma não letal", "granada"), que só o PDF resolve. E os
PDFs que deixam de ser lidos ficaram em 35% (meta 40%). Os dois são revistos na
conferência final. A segunda rodada não mudou esses dois números.
**Fase 2** (2026-12-06): o sistema pergunta
ao PNCP só o que entrou ou mudou em cada dia, em vez de varrer tudo de novo. Atas e
contratos estão em dia, até 05/12 (os contratos estavam parados em 24/09): entraram 405
mil contratos e 35 mil atas. Isso custou 1.389 chamadas ao PNCP, 0,3% de uma varredura
completa. Nos três dias de amostra a busca nova não perdeu nenhuma ata (0 de 12.577) nem
contrato (0 de 30.497). 259 atas que foram canceladas no PNCP agora estão marcadas; antes
continuariam valendo. A recuperação do atraso terminou em 06/12 às 11:38, sem custo: 121
mil compras novas com itens baixados (1,25 milhão de itens), todos classificados, e os
preços dos itens de interesse buscados. A rodada normal de um dia fez 75 chamadas ao PNCP
(0,02% de uma varredura completa) e levou 17 minutos nas capas.
**Fase 1** (2026-12-05): um comando só (`atualizar`) roda as oito etapas e
monta a tabela final. Ele refez sozinho a entrega de 29/11: 9.072 das 9.091 linhas saíram
idênticas, e as 30 diferenças têm explicação escrita. Todo preço das três categorias
ativas (30.369) agora tem estado e, quando parou, o motivo: antes, 5.267 saíam sem
explicação. Com o teto que você liberou (US$ 5 por dia, US$ 20 por mês; desde 08/12, US$ 8 por dia), os PDFs novos
foram enviados para leitura: gasto de cerca de US$ 3,90 até aqui. A resposta volta em até
24 h e o próximo `atualizar` a recolhe sozinho.
**Plano reorganizado (2026-12-05, a seu pedido):** as fases 2 a 7 fecham rápido, só com
uma medição curta. A conferência com calma (rodada completa, linhas conferidas uma a uma)
ficou toda numa fase nova, a 8. A operação diária passou a ser a fase 9. Os números de
qualidade (85%, 97% e os outros) só ficam confirmados na fase 8.
**Próximo passo:** fase 8 (conferência final), numa sessão nova.
O `atualizar` inteiro, com as etapas pagas, ficou para a fase final, por decisão sua: até
lá, cerca de 2.000 preços esperam a leitura do PDF ou o código do catálogo, e há 3.056
PDFs novos por baixar e ler (cerca de US$ 6).
**Backup:** há um backup válido do banco de 2026-12-05 em `data/backup/` (1,83 GB, no
disco C). O disco externo corrompeu três tentativas de gravação: não confie nele até
trocar o cabo ou a porta e repetir a cópia conferida.

| Fase | O que entrega | Situação |
|---|---|---|
| 0 | Casa arrumada | pronta |
| 1 | Um comando roda tudo, do começo à tabela final | pronta. A parte paga já rodou de verdade (envio e recolhimento); falta só recolher o último lote enviado |
| 2 | Baixa só o que é novo no PNCP | pronta. Retomada depois de queda conferida ao vivo; em 30 dias, 0 atas e 0 contratos perdidos (fase 8): a varredura completa de manutenção não é necessária |
| 3 | Para de confundir compra com seguro, locação e peça | pronta com ressalva: câmera corporal com CFTV e locação (44% certas); categorias de serviço e novas com escopo largo (lista de correções da fase 8, itens 8 a 10) |
| 4 | Leitura dos PDFs conferida | pronta com ressalva: nenhum item perdido em PDF longo (meta batida), mas 11 de 88 documentos com algum erro (meta 1 em 20); expoente lixo corrigido no código (itens 1 a 3 da lista) |
| 5 | Ligação com o documento e preço conferidos | pronta com ressalva: linhas certas 88,5% (meta 97%), preço errado 1% (meta 0,5%), 11% dos preços de fora eram bons (itens 2, 4 a 6 da lista) |
| 6 | Código do catálogo e descrição sem trabalho manual | pronta com ressalva: código contraditório 11% na publicação de agora (meta 5%; drone, notebook, PC); escolha da descrição e atualização do catálogo não feitas (item 7 da lista) |
| 7 | Categoria nova por comando | pronta. Drone conferido (91%) e ativado; os seis comandos rodaram nas 11 categorias novas até o piloto |
| 8 | Conferência final: roda tudo e confere com calma; confirma as metas | pronta com ressalva: tudo medido; das 11 correções, 7 feitas (sem gasto, conferidas: 28 de 30 certas), a do código feita em parte (drone e não letal), a releitura testada e descartada (não muda preço); vestuário redefinido (80% no piloto, meta 90%); fornecedor trocado feito (+9 linhas); falta só a rodada completa (ordem do Diego) |
| 9 | Roda sozinho todo dia | não começou |

Situações possíveis: não começou, em andamento, pronta, pronta com ressalva (dizer qual)
e, para as fases 2 a 7, "pronta, falta conferência final" (o trabalho da fase acabou e a
medição curta passou; a conferência com calma é a da fase 8).

### Preciso de você

Responda com o número e a letra (exemplo: "1a, 2a"). Enquanto não houver resposta, vale a
opção marcada como padrão.

1. **Posso usar um modelo pago, na rotina, para escolher o código do catálogo?**
   a) Sim (recomendo: paga uma vez por descrição, custo medido antes). b) Não: o código
   fica o da etapa atual, com aviso de confiança baixa. *Padrão: decide-se na fase 6.*
   *Fase 6 (2026-12-08): o primeiro passo é só medir, em 500 descrições, por cerca de
   US$ 0,40 (paro se passar de US$ 1). **Você disse sim à medição em 2026-12-08.** Ela
   rodou no mesmo dia (673 descrições, US$ 0,60; a estimativa era 0,45). **Resultado: o
   modelo barato não serve para trocar o código de tudo.** Sozinho ele acerta menos que
   o que já temos: de cada 100 códigos que ele escolhe, 24 contradizem a descrição. Só
   ajuda um pouco nas linhas que ficaram genéricas: devolve código específico coerente a
   13 de cada 100 (seriam cerca de 470 das 3.610 linhas, por uns US$ 3, uma vez).
   **Segunda medição, com modelo mais forte (US$ 1,47): quase igual.** 20 de cada 100
   códigos contradizem a descrição, e nas linhas genéricas ele recupera os mesmos 13 de
   cada 100. Recomendação: não ligar modelo pago na rotina para escolher código (resposta
   b); o código fica o de hoje com o conferidor, e o genérico com o tipo de comparação.
   **Respondido em 2026-12-08: b.** Não entra modelo pago novo para escolher código. Depois dela eu trago o resultado e a pergunta de ligar ou não o modelo
   na rotina.*
2. **Preço ligado a um contrato que não descreve o item (882 linhas hoje): entrego?**
   a) Não entrego, guardo com o motivo (recomendo). b) Entrego com aviso. *Padrão: a.*
   *Aplicado o padrão na fase 5: 355 preços guardados. O contrato cujo objeto descreve o
   item ("aquisição de pick-up cabine dupla") continua sendo entregue, com aviso de que
   o PDF não traz o preço. Se quiser a opção b, é só dizer.*
3. **Quem valida a lista de tipos para comparar preço (sedan, picape, van...)?**
   a) Você. b) Prof. Pedro. Eu proponho a lista na fase 6. *Padrão: a.*
   **Respondido em 2026-12-08: a, e a lista foi validada por você**, com a van separada
   por lugares e a picape por combustível. A lista está em `fase-6-codigo-descricao.md`.
   Mudar depois é editar o arquivo da categoria e publicar de novo, sem custo.
4. **Contrato derivado de ata: descartar ou só marcar?**
   Pendência antiga. *Padrão: só marcar, como hoje.*
5. **As duas primeiras metas do plano mudam de ponto de partida, não de alvo: tudo bem?**
   Refiz a conta do mesmo jeito das outras medidas (com o peso de cada parte da amostra):
   o ponto de partida passa de 58% para 67% e de 81% para 94%. As metas continuam 85% e
   97%. a) Manter as metas (recomendo). b) Você me diz as novas. *Padrão: a.*

6. **Posso rodar o teste do drone (cerca de US$ 1,75) e o passo "treinar"?**
   O teste lê 893 PDFs de 200 compras de drone; a estimativa pode errar para cima (na
   fase 4 errou o dobro), e o teto do dia (US$ 8, já com US$ 7,21 gastos hoje) segura:
   vai em dois dias. Inclui 2 centavos para a câmera corporal. O "treinar", nessas duas
   categorias, só confere (não há rótulo novo); o sistema de permissões o barrou e por
   isso pergunto. a) Sim (recomendo). b) Não: a fase 7 fecha com os comandos testados só
   com dados de mentira no trecho pago. *Padrão: não gasto.*
   **Respondido em 2026-12-08: a.** Rodado no mesmo dia, até o teto do dia.
7. **A lista de correções da fase 8 (11 itens, em `fase-8-conferencia-final.md`): o que
   fazer?** Nenhum item exige gasto grande; quase todos são regra ou arquivo de categoria.
   a) Fechar a fase 8 com a lista aceita como pendência conhecida, e fazer as correções
   antes da carga das outras categorias, no começo da fase 9 (recomendo: o que está
   ligado hoje já funciona, e as correções se medem melhor uma a uma). b) Corrigir tudo
   agora, ainda na fase 8, e conferir de novo só as linhas que mudarem (`B3`).
   *Padrão: a fase 8 fica "pronta com ressalva" e nada mais é ligado.*
   **Respondido em 2026-12-09: um misto.** Achar a causa e corrigir ainda na fase 8 o
   que der; a fase 9 pode esperar (talvez antes dela haja uma rodada completa local, no
   banco local, antes de subir para uma infraestrutura com atualização contínua).
   *Feito no mesmo dia: 7 dos 11 itens corrigidos sem gasto; os outros 4 com a causa
   anotada no arquivo da fase 8.*

### Decisões já tomadas

| Data | Decisão |
|---|---|
| 2026-12-05 | Fazer o plano em fases, um arquivo por fase, com documentação para cada fase rodar numa sessão separada |
| 2026-12-05 | Plano sem datas nem estimativa de tempo de implementação: quem implementa são agentes |
| 2026-12-05 | Comunicação em duas camadas: versão simples para o Diego, versão completa para o agente |
| 2026-12-05 | A rodada da câmera corporal terminou: fase 0 liberada, e os arquivos dela foram para o git |
| 2026-12-05 | Teto de gasto das etapas pagas liberado: US$ 5 por dia e US$ 20 por mês. É limite, não gasto fixo |
| 2026-12-05 | Fechar a fase 1 sem testes longos: o que o Gemini ainda vai devolver é recolhido pelo próximo `atualizar` |
| 2026-12-05 | Testes em dois níveis: cada fase fecha com a medição curta; a conferência completa fica numa fase final (a 8), antes da operação diária (que virou a 9) |
| 2026-12-05 | Fase 3 só começa a mexer em itens e no classificador depois que a recuperação do atraso da fase 2 terminar (aviso no painel) |
| 2026-12-06 | Rodar o `atualizar` inteiro, com as etapas pagas, fica para a fase final |
| 2026-12-06 | Escopo marca, não descarta: locação, seguro e peça ficam marcados no item; viatura continua só compra, e um dia pode existir a classe "locação de veículo", descrita no arquivo dela |
| 2026-12-06 | O escopo deve servir a todas as classes, não só a viatura e não letal; o ajuste fino das outras fica para as fases finais |
| 2026-12-07 | Aplicar o escopo no banco inteiro (regravar a previsão de 10,9 milhões de itens) e publicar, sem etapa paga |
| 2026-12-07 | Segunda rodada da fase 3: testar a regra pelo título da compra, com amostras maiores e de outras classes conferidas por subagentes Sonnet, e reaplicar no banco |
| 2026-12-07 | Ajustar agora as outras classes (todas), e não nas fases finais: a base inteira vai ser rodada de novo de qualquer jeito |
| 2026-12-07 | Celular comum (smartphone de qualquer setor do órgão) entra na classe de comunicação |
| 2026-12-08 | Fase 5: gravar no banco o casamento e a publicação com as regras novas (tabela final de 8.990 para 8.640 linhas) e fazer o teste pago de centavos (19 pedidos, US$ 0,01) |
| 2026-12-08 | Rodar a etapa do código do catálogo antes da fase final (cerca de US$ 0,55), com o teto do dia em US$ 6 só nesse dia. Feito: US$ 0,33; teto de volta a US$ 5 |
| 2026-12-08 | Teto do dia de US$ 8 para US$ 12, e rodar o que fosse preciso para fechar a fase 7. Perguntado depois, o Diego decidiu que **fica em US$ 12** (o do mês continua US$ 20) |
| 2026-12-08 | Fase 8 passa também pelas 11 categorias que nunca rodaram (estado `treinada`), por amostra: `catalogo` e `piloto` de 100 compras em cada, linhas conferidas por subagente. Teto do mês de US$ 20 para **US$ 36** (estimativa da fase: cerca de US$ 21) |
| 2026-12-08 | Teto do dia de US$ 12 para **US$ 36**, igual ao do mês, para a fase 8 seguir no mesmo dia |
| 2026-12-08 | Pergunta 6 respondida: rodar o teste (piloto) do drone, cerca de US$ 1,75 em dois dias, e o passo `treinar` nas duas categorias |
| 2026-12-08 | Pergunta 3 respondida: o Diego validou a lista de tipos de comparação (viatura, não letal, câmera), com a van separada em até 16 e acima de 16 lugares e a picape em diesel e flex; caminhão de carga não se separa por tamanho e viatura caracterizada não é tipo próprio |
| 2026-12-08 | Fechar a fase 6 com o que está feito; a escolha da descrição entre PDF e PNCP e a atualização do catálogo vão para a fase final |
| 2026-12-08 | Pergunta 1 respondida: **não** usar modelo pago novo para escolher o código do catálogo (medidos dois modelos, US$ 2,07 no total: nenhum supera o código atual com o conferidor). O código fica o de hoje; a linha genérica continua genérica, marcada, e o preço se compara pelo tipo. A etapa automática que já existia (classe do catálogo para descrição nova) continua como está |
| 2026-12-08 | Teto de gasto do dia sobe de US$ 5 para US$ 8 e fica assim (o do mês continua US$ 20) |
| 2026-12-08 | Fase 6, pergunta 1, primeiro passo: medir o modelo pago em cerca de 500 descrições, por cerca de US$ 0,40 (não enviar acima de US$ 1). Ligar o modelo na rotina continua a decidir, depois da medição |
| 2026-12-08 | Fase 6: aplicar o conferidor de código na tabela final (3.296 linhas trocam o código pelo genérico do tipo, com aviso; nenhuma sai) |
| 2026-12-07 | Fase 4: gasto de cerca de US$ 2 (máximo US$ 3,50) liberado para o teste pequeno e a releitura dos documentos que falharam ou foram reprovados. Os PDFs novos, ainda não baixados, continuam para a fase final |

## 2. Diário técnico (para o agente)

Uma entrada por sessão, a mais nova em cima. Molde:

```
### AAAA-MM-DD, fase N, sessão <o que fez em 5 palavras>
- Entregue: itens da lista de entregas da fase que fecharam (com commit, se houve).
- Medido: metas da fase, valor antes → depois, e o comando que mediu.
- Desvios do plano: o que foi feito diferente e por quê.
- Contratos alterados: o que mudou em CONTRATOS.md.
- Pendências para a próxima sessão: o que ficou aberto, com o ponto exato de retomada.
- Armadilhas novas: o que quebrou e como contornar.
```

Nas fases 2 a 7 a entrada leva mais uma linha, "Fica para a conferência final": o que a
fase 8 precisa conferir desta fase (chaves, consultas, arquivos).

### 2026-12-09, fase 8, sessão 3, releitura e código
- Diego: "tem algo a ajustar antes da rodada completa, quanto custa?" e "sim" ao teste
  de releitura de 300 documentos (~US$ 0,65).
- Custo medido (`custo_releitura.py`, `custo_rodada_completa.py`): ver a entrada da
  sessão 2 e o item 3 do arquivo da fase.
- Releitura (item 3): `releitura_teste.py escolher|enviar|coletar|comparar`; envio e
  recolhimento em rodadas `etapa:pdfs` próprias (a etapa `pdfs` do `atualizar` não rodou:
  não enviou nada além dos 300). US$ 0,53. Preço 0, quantidade 0, linha nova 0; 4 linhas
  saíram (decisão `rework` presa ao texto antigo da linha) e voltaram com
  `restaura_leitura.py` (leitura antiga + `reread_failed`). Conclusão: não reler.
- Código (item 7): `code_rules` com `peso`, `motores`, `asa`, `alcance`, `efeito`
  (`_WEIGHT_*`, `_ROTOR*`, `_WING_*`, `_RANGE`, `RANGE_SLACK` 0,30, `_UP_TO`, `_EFFECTS`;
  `item_claims` lê "QUANTIDADE MOTORES: 01"; `_WORD_ATTRIBUTES` + asa, efeito).
  `drone_rpas.toml` ganhou `attributes`; `arma_nao_letal.toml` ganhou `efeito`, `alcance`,
  `blocked_codes = [112232]`, classe 16698 em `municao_40mm` e `unless` em
  `espargidor_gel_espuma`. Medido com `efeito_conferidor.py` (nova × antiga) e
  `olha_alcance.py`; três ajustes no caminho (folga do alcance 15% → 30%, "37/40mm" não é
  alcance, "até N m" não conta; "peso superior a" não conta). Regra "código citado na
  descrição" medida e retirada (14 de viatura citavam código contraditório). Testes
  495 → 497.
- Rodado: `atualizar --so casar` (293 compras), `--so codificar` (5 descrições em lote,
  esperando), `--so publicar` (205 e depois 12 linhas). Publicadas 10.587. Drone com
  código do conferidor 0 → 44; não letal 98.
- Gasto da sessão: US$ 0,53 (releitura). Mês: cerca de US$ 34,9 de 36.
- Pendências: fornecedor trocado (26 preços), vestuário (redefinir), notebook/equip_ti
  (só se a categoria for ativada), o lote do `codificar` (recolhe no próximo `atualizar`).
- Diego: "sim", farda, bota e boné entram no vestuário. Feito em
  `vestuario_operacional.toml` (critério, 25 classes, 9 tipos; detalhe no item 10 do
  arquivo da fase); `docs/catalogo_classes_categorias.csv` acompanha. Testes 497. Falta
  apagar as 66 decisões automáticas `fora` por "outra família" do piloto e rodar o
  piloto de novo (perguntado ao Diego).
- Diego: "Mas ainda não roda o completo" (memória `rodada-completa-so-com-ordem`) e
  depois "Vestuário" (refazer o teste). Feito: 66 decisões apagadas, tipos reordenados,
  piloto fechado sem custo: publicadas 12 → 80; subagente: 65% certas (antes 42%).
  Detalhe no item 10 do arquivo da fase. Perguntado: exclusões de acessório avulso,
  SAMU e administrativo no vestuário, que pedem refazer a previsão do banco inteiro.
- Diego: "sim" (exclusão do vestuário). Feito: `[exclusion]` do vestuário, exclusão na
  linha do PDF na decisão automática e por preço na `publicar`
  (`_pdf_line_excluded`, pega decisão herdada ou de outra linha), testes 499, previsão
  do banco refeita duas vezes (rodadas 12 e 13; a 13 corrige "bolso administrativo" da
  capa de colete), `publicar` das ativas: 5 preços retidos, todos certos (não letal
  836 → 834, viatura 9.439 → 9.438). Piloto do vestuário 69 linhas, subagente: 77% certas
  (antes 65%), fora 0. Detalhe no item 10 do arquivo da fase. Gasto: zero (mês US$ 34,33).
- Diego (2026-12-10): "sim", roupa e bota de combate a incêndio entram. Critério e dois
  tipos de comparação (`coturno_combate_incendio` por texto, `roupa_combate_incendio`
  novo), teste; piloto reconferido: 80% certas. Perguntado: roupa de motociclista (sem
  resposta: fica como está).
- Diego: "pode seguir" (fornecedor trocado). Feito: `match_rules._contrary_supplier`
  (`fornecedor_outro+preco+numero+descricao|+troca`), `best_link` prefere o documento do
  próprio fornecedor, testes 501; regras refeitas em 1.216 compras, 52 ligações novas,
  publicadas +9 (viatura 9.446, não letal 835, drone 301, câmera 11), conferidas uma a
  uma. Armadilha: refazer regras apaga o "pulado" da etapa com modelo; devolvido sem
  custo por `marca_pulados_casar.py`. Detalhe no item 4 do arquivo da fase. Gasto zero.

### 2026-12-09, fase 8, sessão 2, correções da lista
- Diego, pergunta 7: "misto" (achar a causa e corrigir o que der ainda na fase 8) e "sim"
  a mudar regras de escopo e refazer a previsão inteira (cerca de 1 h, sem custo).
- Status de cada correção: lista do `fase-8-conferencia-final.md`, marcas **→**.
- Código (testes 490 → 495):
  - `file_rules._json_float` (correção 1; reprocessadas as 43 respostas de `raw`).
  - `match_rules.grade`: `virgula_deslocada` não derruba com `fornecedor+numero` e
    `offer.estimated` (correção 2). `publish_rules.comma_pdf_wins` escolhe o lado mais
    perto do estimado (log); `WARN_COMMA = pdf_com_virgula_deslocada` quando fica o
    PNCP; `unitario_corrigido_pelo_pdf` quando fica o PDF (quantidade não muda).
  - `publish_rules._fora_reason`: nota `OTHER_FAMILY` → `fora_escopo:outro` (correção 9).
  - `db.note_run_cost`/`run_cost`, `files.submit_batches(on_batch=)`, `stages/pdfs.send`
    e `stages/__init__` (custo gravado por lote; correção 11). Rodada 645: +US$ 0,806.
  - `item_rules.rule_category` respeita `[exclusion]` da categoria (achado: a regra das
    categorias pequenas decidia antes da exclusão; CFTV com objeto citando câmera
    corporal entrava pela descrição genérica). A assinatura das regras não muda com
    isso: `avulsos/fase8/invalida_regra.py` apagou `predicted_model` das 28 compras com
    item previsto `camera_corporal` (550 itens) e o `atualizar` refez.
  - `match_rules.lot_number` ("2.1" → lote 2 quando não há `lote`) e `_match_lots`
    (fornecedor das linhas quando o documento não diz; lote de uma linha só ligado à
    linha, `extracted_index`) (correção 5). `avulsos/fase8/refaz_lotes.py` refez as
    regras do casamento em 1.423 compras (1.296 por regra, 127 relidas do modelo).
- Arquivos de categoria: `[exclusion] contains` em camera_corporal, municao, arma_fogo,
  protecao_balistica, equip_comunicacao, servico_seguranca, servico_selecao,
  testes_proficiencia, manutencao_controle_acesso (20 exemplos da conferência passam).
- Rodadas: `rodada_8.log` (previsão inteira, 10.996.113 itens; pdfs 43; publicar 16),
  `rodada_9.log` (28 compras da câmera), `rodada_10.log` (`refaz_virgula.py`: 10
  ligações com `price_check` apagado → casar refaz), `rodada_11.log` (lotes). Gasto
  das correções: US$ 0,004 (codificar). Mês US$ 33,8 de 36.
- Efeitos: câmera corporal publicada 18 → 11 (todas corporais, `efeito_exclusoes.py`);
  `virgula_deslocada` retidos 7 → 1 (sobra `fora_escopo:outro`); F017, F130, F133,
  F138 publicados; F088 `fornecedor+lote`/`total_como_unitario` (andando: código em
  lote). Publicadas 10.590 → 10.586 (sem a câmera, mais vírgula e lote).
- Linhas de `arma_nao_letal` com previsão `municao` (177) e `outros` (20): não é defeito,
  quem põe na categoria é o `[target]` (`publish_rules`).
- Investigados sem mudança: fornecedor trocado entre linhas (`nao_casou_numero_preco.py`:
  32 de 1.297 `nao_casou` com linha de mesmo número e preço, 26 com outro fornecedor;
  F049/F094); "linha irmã" (os 20 `casamento = errado` de B2 são quase todos
  `fornecedor+preco+numero`: a descrição do PNCP é o texto da classe do catálogo, o
  produto entregue é outro; a correção é o código seguir o PDF, etapa 7).
- `B3` (entrega 11; `lote_b3.py --desde 773`, `carrega_b3.py`, mesmas instruções de B2,
  1 subagente Sonnet): as 30 linhas que as correções mudaram. Essencial ok 28 de 30
  (93,3%); preço errado 0; código contraditório 3; vírgula 6 de 6 ok; lote 16 de 17.
  O errado (B3-01-020, minivan do PNCP × van 15+1 do contrato, `fornecedor+lote`) já
  era ligação de lote em B2 (B2-04-040, `sem_base`); agora a linha aparece. O outro é
  `sem_base` (linha do PDF "-"). O subagente notou unitário do PDF que não bate com
  total/qtd em 2 linhas (o pacote usa total/qtd, plausível).
- Para a rodada completa local: releitura dos documentos de pedido antigo (medir e
  estimar), atributos por categoria no conferidor de código (peso do drone, memória do
  notebook) e código seguindo o PDF, redefinição do vestuário, fornecedor trocado.
- Custo do que falta (pergunta do Diego, mesmo dia): releitura medida no item 3 do
  arquivo da fase (6.545 documentos atrás de 79% das linhas publicadas, ~US$ 14; teste
  de 300 por ~US$ 0,65). Carga das 11 categorias pelo piloto (`load_estimate_usd`):
  equip_ti 343,89; vestuario 25,30; manutencao 21,05; comunicacao 18,95; servico_seguranca
  12,22; servico_selecao 11,42; testes 2,92; protecao 1,06; municao 0,70; arma_fogo 0,58;
  bicicleta 0. Total ~US$ 438 (sem equip_ti ~US$ 94). Mês: US$ 33,8 de 36.

### 2026-12-08, fase 8, sessão 1, medições
- Decisão do Diego: a fase passa também pelas 11 categorias `treinada`, por amostra
  (entrega 8b do arquivo da fase). Teto do mês 20 → 36 (`settings.budget_usd_month`).
- "Antes": `data/export/fase8/medir_antes.log`; testes 490 passando.
- Tamanho das categorias (`avulsos/fase8/tamanho_categorias.py`, compras com preço
  válido no escopo / preços): arma_fogo 228/423, bicicleta 13/429, equip_comunicacao
  2.181/3.649, equip_ti 10.150/30.043, manutencao_controle_acesso 4.246/10.317, municao
  388/1.311, protecao_balistica 241/900, servico_seguranca 3.427/6.961, servico_selecao
  4.470/5.388, testes_proficiencia 1.253/2.686, vestuario_operacional 2.352/27.045.
- `catalogo` nas 11 (`data/export/fase8/catalogo_<nome>.log`) e `--confirmar`. Ajuste à
  mão: municao sem o atributo `capacidade` (o leitor lê "124 gr" de grain como grama).
  Serviços ficaram com tipos de comparação genéricos (classes CATSER largas).
- Estimativa dos pilotos de 100 compras (`piloto_<nome>_0.log`): total US$ 8,08; equip_ti
  3,56 (1.855 arquivos para 100 compras), vestuario 1,06, equip_comunicacao 0,78, os
  demais abaixo de 0,70. Pilotos com `--sim` disparados (`piloto_<nome>_1.log`).
- Controle de atas, 30 dias (entrega 7): `avulsos/fase8/mede_atas_30d.py` (cópia do da
  fase 2 com pasta `data/export/fase8/atas30`), amostra 07/11 a 06/12, vigência 07/12.
- Conferência dos pilotos por subagente Sonnet: lote por `avulsos/fase8/lote_piloto.py`
  (formato da auditoria B, com a linha do PDF e seus valores), instruções em
  `data/export/fase8/conferencia/instr_P.md`, vereditos em `<nome>_vereditos.csv`,
  juntados por `avulsos/fase8/junta_vereditos.py` em
  `categorias/<nome>/linhas_conferencia_ajudante.csv` (a planilha original fica em branco).
  - Piloto do subagente: câmera corporal, 18 linhas; 5 conferidas à mão, vereditos
    corretos (um erro: locação julgada `ok` no escopo; instrução reforçada).
  - **Câmera corporal (ativa): 8 de 18 certas em escopo, casamento e preço (44%).**
    Escopo `fora` 4 (câmera CFTV domo e de segurança, rádio com câmera) e `duvida` 3;
    preço `periodico` 3 (diária, locação). Código: 7 genérico, 8 classe errada ou
    contraditória. Vai para a lista de correções (etapa 3, escopo; etapa 7, código).
  - **Drone (piloto): 87 de 96 certas (91%, meta 90%).** Escopo `fora` 1 (P073, kit de
    acessórios), `duvida` 1; casamento `sem_base` 6 (contrato "soma") e `parcial` 1;
    preço `suspeito` 1. Código: 55 ok, 18 genérico, 17 atributo contraditório (483052,
    614916, 638679 de 1.430 g em drone de 250 g), 6 classe errada (615473, aeromodelo
    alvo aéreo, em drone DJI). Diego: "sim" a ativar pelos ajudantes e reler 20.
    Carregado (`piloto --ler --arquivo .../linhas_conferencia_ajudante.csv`, 91%) e
    `ativar` (estado `ativa`; a carga de 549 compras, cerca de US$ 3,32, vai no próximo
    `atualizar`). Releitura do Diego (entrega 9): 20 linhas em
    `categorias/drone_rpas/releitura_diego.csv` (`avulsos/fase8/releitura.py`, sorteio
    por md5 do id), a comparar com o subagente.
  - Releitura do Diego (olhou as 20, sem preencher a planilha): "todos são drones";
    2 ou 3 com descrição pobre, "não tem como fugir". Contra o subagente: escopo igual
    em 19 de 20. A diferença é P073 (subagente `fora`: o TR do item diz "kit acessórios
    contendo tela... e bateria", R$ 4.240; o Diego viu drone). O subagente foi mais
    rigoroso que o Diego, não mais frouxo. As descrições pobres batem com o que ele
    marcou (P051 `sem_base`/`nao_item`; códigos genéricos). Conclusão: vereditos de
    subagente valem para os pilotos das 11 (entrega 9 com amostra pequena: 20 linhas,
    só escopo comparado).
- Auditoria `A2` (entrega 5), carregada em `audit_verdicts` (88 linhas, `stratum`
  `longo`/`curto`, `avulsos/fase8/carrega_a2.py`):
  - Lotes por `avulsos/fase8/lote_a2.py`: 40 longos de `a2_lista.csv` (nenhum lido em
    blocos: `blocos` = 1 nos 40) e os 48 curtos de A com a extração de agora. Para não
    ler ~1.100 páginas, o `pdftotext` marca as páginas com dois ou mais valores em reais
    e o lote manda ler só essas (+1 de margem); escaneado: até 60 páginas. Instruções
    `data/export/fase8/a2/instr_A2.md` (o `pages` do Read funciona agora). 10 lotes, um
    subagente Sonnet cada (piloto em A2-03, conferido à mão: contas batem).
  - Resultado (conta do `GABARITO.md`, faltando+inventados+valor+qtd > 0): longos 4 de
    40 (10%), curtos 7 de 48 (14,6%), todos 11 de 88 (12,5%). **Meta "1 em 20" não
    bateu.** Itens faltando: 0 de 89 nos longos e 0 de 548 nos curtos (**meta 2%
    bateu**). Fornecedor do documento: 76 ok, 9 faltou, 1 errado (dígito trocado), 2 não há.
  - Os erros, pelo que mudam no preço: só 1 valor unitário errado em 637 itens (`A2C-A5-1`,
    locação: mensal do lote de 5 no lugar do unitário). Os demais: `vt` ausente, zero ou
    com conta errada (A2L-07, A2L-32, A2C-A2-3 com 55, A2C-A2-5 com 14), quantidade
    ausente ou trocada entre vizinhos (A2C-A1-1, A2C-A6-4, A2L-07), item sem preço
    inventado de documento que não é ata/contrato (A2L-40 minuta de edital, A2C-A4-5 lista
    de secretarias, A2C-A2-1 procedimentos), e A2L-37 sem `vu` (valor só na cláusula).
  - Curtos, A (05/12) contra A2 (`avulsos/fase8/compara_a_a2.py`): 6 → 7 com erro. As
    correções da fase 4 (`teste_pequeno.json`: 5 de 6 consertados) ficaram só no arquivo
    do teste; no banco, `A1-1`, `A4-5`, `A5-1`, `A6-4` continuam com a leitura antiga
    (pedido antigo). `A2-3` e `A2-5` voltaram pelo lote: os preços de mercado e os
    unitários certos, mas `vt` zerado (A2-3) e calculado errado (A2-5).
  - Lista de correções (etapa 5, `pdfs`): (1) leitura antiga dos documentos lidos antes
    do pedido da fase 4 não é refeita; (2) `vt` pedido ao modelo sai zerado ou com conta
    errada (o pipeline usa `vu`; `vt` só pesa na conferência de soma); (3) documento que
    não é ata/contrato (minuta, lista de participantes) devolve item sem preço; (4)
    fornecedor do documento ausente em 9 de 88.
- Amostra dos preços de fora (entrega 6): `avulsos/fase8/lote_fora.py` (100 `nao_casou` de
  1.008 e 50 `preco_diverge` de 71, ativas sem o drone; documentos do pedido ao modelo,
  das ligações de `item_matches` e, na falta, as atas lidas da compra), 6 lotes de 25,
  instruções `data/export/fase8/fora/instr_F.md`. 20 dos 150 sem documento lido.
  - Piloto F-01 (25): 11 retido certo, 8 sem documento, 3 inconclusivo, 1 preço bom fora
    (F017: `vu` lido como 1.498e-15 no lugar de 149.800).
  - **Defeito achado: valor com expoente absurdo** (`avulsos/fase8/valor_minusculo.py`):
    126 itens em 43 documentos com `vu` entre 0 e 0,01. A resposta crua do modelo traz o
    número certo com expoente lixo ("72000.00E-20", "28100.005000000002E-15",
    "6.972525252525253e-27"): a mantissa está certa. Correção (etapa 5, `file_rules`):
    expoente negativo absurdo em `vu`/`vt` → usar a mantissa; reprocessar de `raw`, sem
    custo.
  - Resultado dos 150 (`avulsos/fase8/conta_fora.py`, `data/export/fase8/fora/vereditos.csv`):
    `nao_casou` 100: 65 retido certo (38 não está, 25 outro fornecedor), 20 sem documento
    (`fornecedor_ausente` quase todos), 5 inconclusivo, **10 preço bom fora** (10%;
    12,5% dos que têm documento). `preco_diverge` 50: 42 retido certo (29 valor diferente
    confirmado), 1 inconclusivo, **7 preço bom fora** (14%). **Total 17 de 150 (11,3%):
    acima dos 5% → lista de correções.** Na população: cerca de 100 de 1.008 e 10 de 71,
    ~110 preços bons fora contra 9.609 publicados (~1,1%).
  - Causas dos 17: leitura 7 (F017 expoente lixo; F051 1.480 por 148.000, F133 1.612 por
    161.200, F138 4.380 por 438.000: fator 100, separador de milhar lido como decimal;
    F076 total do fornecedor no lugar do unitário; F081 só total; F150 quantidade e
    unitário zerados); regra 9 (fornecedor ausente na leitura e o casamento exige
    fornecedor: F049, F063, F094; total do lote como unitário no PNCP, corrigível pelo
    PDF: F088, F111, F115; milhar no PNCP: F130; adesão com preço da ata: F118; F077);
    modelo 1 (F089).
  - `virgula_deslocada` (PDF = PNCP / 100 ou / 1.000) vira ligação fraca por preço
    (`match_rules.grade`): só 8 ligações no banco, 4 preços retidos (`avulsos/fase8/
    virgula.py`; F133, F138). Nesses, o PNCP estava certo e a leitura leu "161.200,00"
    como 1.612. Correção pequena (etapa 6): com regra forte (fornecedor+número), publicar
    o do PNCP com aviso.
- Pilotos das 11 (estado às 21h): os 8 menores com lotes recolhidos (`piloto_<nome>_2.log`)
  e resíduos de centavos parados pelo teto do dia; equip_comunicacao, vestuario e
  equip_ti parados no teto no meio do envio. Gasto do dia US$ 12,00 (teto), mês 15,87.
  Continuam depois da meia-noite.
- Interrupção ao vivo, coleta (entrega 3): `atualizar --so capas` derrubado à força
  (`taskkill /T /F`) depois de 90 s (`interrompe_capas_1.log`). Rodada 560 ficou sem
  `finished_at` e sem `stats` (queda dura não grava `interrompido`: esperado);
  `collection_day_progress` guardou `atas_alteradas`, dia 04/12, página 5 de 8. Segunda
  rodada até o fim: `interrompe_capas_2.log`. **Retomou de onde parou:** rodada 562
  (20:58 a 21:07) pediu as páginas 6, 7 e 8 do dia 04/12 de `atas_alteradas` (3
  chamadas) e só os dias que faltavam (`days_before` atas 1, contratos 4; a rodada
  derrubada já tinha fechado os outros); 53 chamadas, 7.912 contratos novos, 2.130
  alterados. Entrega 3, coleta: ok. As etapas pagas ficam para a rodada completa.
- Correção 1 feita no código (etapa 5): `file_rules.parse_extraction` lê o JSON com
  `parse_float=_json_float`, que descarta expoente negativo (vale a mantissa). Recupera
  "72000.00E-20" → 72.000; "1.498e-15" (F017) vira 1,498, ainda errado, mas a conferência
  de preço retém. Teste `test_numero_com_expoente_negativo_lixo_vale_a_mantissa`. As
  126 linhas já gravadas só mudam com o reprocessamento das 43 respostas guardadas
  (`raw`), sem custo: fica para o fechamento das correções.
- Controle de atas, 30 dias (entrega 7; `data/export/fase8/atas30/medicao_atas.json`):
  amostra 07/11 a 06/12, vigência 07/12 (482.829 atas, 966 chamadas). **Atas: 0 perdidas
  de 54.473 esperadas; contratos: 0 de 174.147.** A busca por atualização trouxe ainda
  3.657 atas e 46.009 contratos desses dias que a varredura não devolve. Chamadas da
  janela de 32 dias: atas 146, contratos 487. Conclusão (critério da fase 2): a varredura
  completa de manutenção não é necessária.
- Pilotos das 11 (`piloto_<nome>_3.log`): todos enviados; os grandes: equip_ti 1.745
  arquivos US$ 3,30, vestuario 487 US$ 0,92, equip_comunicacao 180 US$ 0,39.
- Rodada completa (entrega 1) e interrupção ao vivo das etapas pagas (entrega 3):
  - `atualizar` às 21:54 (`rodada_1.log`): itens 2.950, classificar 30.569, precos
    1.406; `pdfs` (rodada 645) derrubada à força às 22:39:52, logo depois do 1º lote
    novo (440 arquivos; `avulsos/fase8/enviados_desde.py`, foto em
    `enviados_antes.json`).
  - Segunda `atualizar` (`rodada_2.log`, rodada 650, 22:42 a 23:09): pdfs faltava 5.762,
    enviados 5.299 em 22 lotes, US$ 9,83 (estimado no envio); casar 622; codificar 7
    (137 esperando); publicar 2.125. **Retomada: dos 440 enviados antes da queda, 440 no
    mesmo lote, 0 reenviados** (`avulsos/fase8/foto_enviados.py`). Sem gasto repetido.
  - **Defeito achado:** a rodada derrubada (645) ficou sem `stats`, e o custo do lote que
    ela mandou (440 arquivos, cerca de US$ 0,80 pelo custo médio) não entra no teto:
    `stage_db.spent_usd` soma `stats.cost_usd` das rodadas, e a coleta só grava o real em
    `details.collected.actual_cost_usd`, fora da soma. Correção (etapa 1, registro da
    rodada): gravar o custo a cada lote enviado, não só no fim da etapa.
  - A leitura mandou 5.299 arquivos, não os 3.059 previstos: entraram a carga do drone
    (ativado) e os 7.912 contratos novos da coleta de hoje.
  - Gasto registrado: dia US$ 26,91, mês 30,78 (+ ~0,80 não registrado) de 36. Fase até
    aqui: cerca de US$ 18,6 (estimativa 21).
- Coleta seguinte (`rodada_3.log`, 23h): pdfs recolheu 11.362, mandou 57 (releitura) US$
  1,31; casar 1.614; codificar 423 (635 esperando); publicar 3.082. `rodada_4.log` (já
  09/12, nova coleta diária): capas 6, itens 1.533, classificar 23.748, precos 554, pdfs
  63 (US$ 0,19), casar 74, codificar 659, publicar 1.393.
- Pilotos fechados (`piloto_<nome>_5.log`; linhas publicadas / preços em 100 compras):
  bicicleta 11/19 (13 compras), municao 113/293, servico_selecao 29/112,
  testes_proficiencia 4/168, servico_seguranca 31/177, manutencao_controle_acesso
  19/306, arma_fogo 76/159, protecao_balistica 144/225.
  - **Achado (etapa 7, `codificar`): categoria de serviço tem o próprio serviço retido
    como `fora_escopo:servico`** (servico_seguranca 46, servico_selecao 31,
    testes_proficiencia 26, manutencao 50): a regra de natureza do item (`item_kind`)
    foi escrita para bem; a categoria com `nature = "servico"` precisa aceitar serviço.
    Mais `fora_escopo:outro` alto (28 a 30) e `sem_codigo` (61 em testes_proficiencia).
  - manutencao_controle_acesso: 177 de 306 `casamento_fraco` (contrato de manutenção
    por valor global, sem linha por item).
  - Lotes de conferência (`lote_piloto.py`) e 5 subagentes disparados (370 linhas).
  - Conferência dos pilotos por subagente, carregada (`piloto --ler --arquivo
    .../linhas_conferencia_ajudante.csv`; nenhuma ativada). Certas em escopo, casamento
    e preço (meta 90%):

    | Categoria | Linhas | Certas | Principais erros |
    |---|---|---|---|
    | drone_rpas | 96 | 91% | código de outro modelo (ativada) |
    | arma_fogo | 76 | 83% | "pistola" de biópsia casada por forn+preço+número; código 454 Casull em 9 mm |
    | protecao_balistica | 100 | 80% | capacete de moto e barretina; linha irmã de outro tamanho/sexo |
    | municao | 100 | 73% | paintball/airsoft; preço por milheiro; classe "30 a 75 mm" com PDF de 9 mm; código de outro calibre (~40) |
    | servico_selecao | 29 | 48% | cursos e treinamentos; código de classe errada |
    | camera_corporal | 18 | 44% | CFTV, locação (ativa) |
    | manutencao_controle_acesso | 19 | 37% | manutenção naval, elevador, software; preço mensal ou por hora |
    | bicicleta | 11 | 36% | bicicleta de passeio (dúvida de uso operacional); código de outra bicicleta |
    | servico_seguranca | 31 | 35% | vigilância por posto (a categoria exclui); instalação de câmera; preço mensal |
    | testes_proficiencia | 4 | 25% | terapia, riscos psicossociais |
    | equip_ti | 100 | **94%** | código 630688 (64 GB) em notebook comum; código antigo em PC novo (~55 contraditórios) |
    | equip_comunicacao | 39 | 77% | rádio Mikrotik (rede); preço por par; código de outro celular |
    | vestuario_operacional | 12 | 42% | 7 de 12 contrato sem linha (`sem_base`); só 12 publicadas de 600 |

    Lista de correções (escopo, etapa 3 e arquivos de categoria; preço, etapa 6):
    nenhuma categoria nova passa de 90%; as de serviço precisam de critério e de regra
    de natureza próprios antes da carga (fase 9).
- Conferência nova `B2` (entrega 4), carregada (546 linhas, `avulsos/fase8/lote_b2.py`,
  `carrega_b2.py`, instruções `data/export/fase8/b2/instr_B2.md` = `instr_B.md` com as
  categorias novas e o catálogo lido em partes; 10 lotes, piloto em B2-01): 73 de B que
  mudaram de documento ou linha (`B_mudou`), 173 de B que só mudaram de código
  (`B_codigo`), 300 novas fora de B, por categoria x método, peso = estrato/amostra.
  - **Novas (a publicação de agora), com peso:** sem apontamento 33,7%; essencial ok
    **88,5%** (sem peso 77,3%); preço errado **1,0%**; código contraditório **11,0%**;
    casamento errado 2,4%, sem base 7,3%. Por categoria (essencial ok): viatura 89,7%,
    arma_nao_letal 80,3% (casamento errado 10,5%: granada efeito moral x fumígena x
    lacrimogênea), drone 77,1% (casamento errado 16,9%: PNCP de drone pesado x PDF de
    Mavic/Mini; código contraditório 39%), camera_corporal 37,5% (CFTV, locação).
  - B rejulgada: `B_codigo` essencial ok 97,9% (as mesmas linhas que B dava como certas
    continuam certas: o revisor de agora concorda com o de 05/12); `B_mudou` 71,9%
    (sem base 21,7%: linha nova é contrato sem linha de PDF).
  - "Sem apontamento" caiu por construção: a linha automática não tem descrição
    enriquecida (`vazia` conta como apontamento) e o código genérico conta. A meta de
    85% não é alcançável sem enriquecida para as linhas automáticas.
  - Padrões para a lista de correções: código genérico com item melhor no catálogo
    (~15 por lote de 60); drone e granada casados com a linha irmã (outro modelo/tipo);
    contrato `soma` sem linha (casamento sem base); quantidade do PNCP incoerente com o
    PDF (não muda o unitário); preço total do lote como unitário (~1%).
- Rodada repetida (entrega 2; `avulsos/fase8/foto_resultado.py`: contagem, maior
  `updated_at` e md5 do conteúdo sem colunas de controle de `export_rows`,
  `price_status`, `item_matches`, `item_match_status`, `description_decisions`):
  `rodada_5.log` assentou (casar 29, codificar 31, publicar 88); `rodada_6.log` ainda
  recolheu 9 descrições do catálogo que voltaram entre as duas (export_rows 10.583 →
  10.590, US$ 0,00); **`rodada_7.log`: todas as etapas "nada a fazer", as 5 tabelas
  iguais, US$ 0,00. Meta cumprida.**
- Piloto vestuario_operacional fechado: 12 publicadas de 600 preços. Funil:
  `documento_ilegivel` 174 (etapa 5), `fora_escopo:outro` 107 no classificar + 112 no
  codificar, `casamento_fraco` 84, `documento_nao_descreve_item` 49.
- `catalogo` nas categorias de serviço gravou 16 classes novas nos TOML (servico_selecao
  7, testes_proficiencia 3, manutencao_controle_acesso 6); `docs/catalogo_classes_
  categorias.csv` acompanha (`avulsos/fase8/csv_classes.py`; `test_classes_do_catalogo_
  batem_com_o_csv_de_origem`). Testes 490 → 491.
- Diego, 21h: teto do dia sobe para o do mês (`budget_usd_day` 12 → **36**) para seguir
  hoje. Pilotos retomados (`piloto_<nome>_3.log`).

### 2026-12-08, fase 7, sessão comando categoria, seis passos
- Entregue (commit `feat(categoria): ...` de encerramento):
  1. Comando `categoria <nome> criar|rotular|treinar|catalogo|piloto|ativar`
     (`category_rules.py`, puro; `category_flow.py`; consultas no fim de `stage_db.py`;
     `cli.py`). Cada passo retomável; o estado nunca volta atrás. Migração 019
     (`categories.progress`), aplicada.
  2. Treino sem surpresa: modelo candidato em `models/candidato/`, trava
     (`category_rules.train_gate`), cópia do anterior, `--ensaio`. **Escrito e testado
     com dados de mentira; não rodou de verdade** (ver "Pendências").
  3. Previsão curta: medida e **não adotada** (abaixo).
  4. Conferência do piloto: `linhas_conferencia.csv`, `piloto --ler` → `audit_verdicts`
     (`piloto:<categoria>`), tabela "Pilotos de categoria" no `medir`, trava de 90% no
     `ativar`. Testado com CSV preenchido de exemplo (`tests/test_category_rules.py`,
     `tests/test_category_flow.py`).
  5. Escopo da categoria nova: só as regras do arquivo (já era assim). Linhas conferidas
     virarem `scope_labels`: não feito, fica proposto.
  6. README: a seção "Acrescentar uma categoria" são os seis passos.
  Também: tabela "Categorias" no `status`; `ItemLabeler.run(prepared=True)`.
- Medido:
  - Testes: 474 → 489.
  - Arquivos Python editados para entrar uma categoria: 0 (desde a fase 0 já era só o
    TOML; agora o TOML nasce do comando). Script avulso por categoria: 0.
  - `camera_corporal` pelos comandos: `criar` (peneira pega 108 descrições), `rotular`
    (nada a enviar; 19 descrições novas ficam para `--novas`; 20 rótulos no CSV),
    `rotular --ler` (0 correções), `catalogo` (nada gravado: o arquivo já tinha tipo) e
    `catalogo --confirmar` rodaram; o estado ficou `ativa` o tempo todo. `treinar` foi
    barrado pelo classificador de permissões. `piloto` mostrou: 23 compras, 26 preços, 6
    arquivos novos por baixar (US$ 0,02): não rodou.
  - `drone_rpas`: `criar` e `rotular` (1.559 descrições na vizinhança, 1.097 sem rótulo,
    que são as compras que entraram na recuperação do atraso; 237 rótulos da categoria e
    5 vizinhos no CSV), `catalogo` (classe já no arquivo `16741`, 23% dos votos; proposta
    `16898` peças e acessórios, 24%, **não** gravada porque já havia classe; gravou
    `comparison_fallback` e um tipo `drone_rpas`) e `catalogo --confirmar`. `piloto` sem
    `--sim`: 200 compras de 549, 237 preços, 893 arquivos por baixar, 2 compras com preço
    em aberto: estimativa US$ 1,73. Sobra no teto do dia: US$ 0,79.
  - Previsão curta (`avulsos/fase7/mede_previsao_curta.py`,
    `data/export/fase7/previsao_curta.log`): modelo de antes da câmera
    (`backup-itens-20261123-135437`) contra o de depois, amostra de 217.647 itens (2%).
    Conjunto curto (interesse no modelo de antes ou peneira da câmera): 3.552 itens;
    mudam dentro dele 145; **fora dele 284** (cerca de 14 mil no banco), quase tudo
    `outros` → categoria de interesse (viatura 84, manutenção 82, vestuário 54). Não é
    igual à completa: não se adota.
  - Retrato de antes: `data/export/fase7/retrato_antes.json` (câmera: 36 itens, 16
    linhas publicadas).
- Desvios do plano:
  - O piloto **não grava** em `export_rows` nem em `price_status`: a `publicar` com
    recorte apagaria as 9.607 linhas das categorias ativas. As linhas vão para arquivos.
  - A rodada de etapa do piloto leva `stopped = piloto:<categoria>` (não vira "última
    rodada de casamento").
  - `catalogo` é grátis (TF-IDF local), não "centavos"; e não tem estado próprio: fecha
    em `progress.catalogo.confirmed_at`.
  - "Decide sozinho entre modelo e regra": o comando decide se a categoria **precisa** de
    regra (menos de 40 descrições) e mede a regra; o texto da regra é de quem cria.
  - `rotular` numa categoria já rotulada não manda as descrições novas sem `--novas`:
    mudaria os rótulos e pediria treino e previsão de 1 h.
  - A categoria de teste (`drone_rpas`) já tinha arquivo, rótulos e modelo desde novembro:
    nela `criar`, `rotular` e `treinar` só conferem. O caminho de categoria que nasce do
    zero (arquivo-modelo, envio ao rotulador, retreino) está coberto por teste, não por
    rodada de verdade.
- Contratos alterados: resumo; seção 3 (`categories.progress`); seção 9; seção 15 nova.
  `GABARITO.md`: piloto. `MAPA_DO_CODIGO.md`: módulos, tabelas, avulsos, 5 armadilhas.
- Rodado com o sim do Diego (pergunta 6, mesma conversa):
  - `camera_corporal treinar` (não retreinou: rótulos iguais aos do modelo;
    `treino_exemplos.csv` gravado) e `piloto --sim`: 6 PDFs baixados e enviados, US$ 0,01;
    esperando o Gemini.
  - `drone_rpas rotular --ler` (0 correções; `rotulada`), `treinar` (não retreinou;
    `treinada`), `piloto --sim` (`data/export/fase7/piloto_drone_1.log`): `pdfs` baixou e
    conferiu 913, enviou 416 arquivos (US$ 0,78) e parou no teto; `casar` refez as
    regras em 195 compras; `codificar` gravou 6 decisões e enviou 2 descrições, parou no
    teto. Falta: 473 arquivos por enviar, 416 esperando, 71 descrições por classificar.
  - Efeito nas ativas (`avulsos/fase7/o_que_publicar_muda.py`): `export_rows` igual; 3
    preços **da câmera corporal** (categoria ativa; primeiro li como viatura, errado)
    passariam de `pdfs andando` a `casar retido casamento_fraco` (o PDF deles foi baixado
    pelo piloto da câmera). Depois da leitura voltar: 2 viraram linha nova, 1 `nao_casou`.
- Pendências antigas desta entrada, todas resolvidas no fechamento acima:
  - (a) Em 2026-12-09 ou depois: `uv run pncp-collector categoria camera_corporal piloto
    --sim` (recolhe os 6 e fecha) e `... drone_rpas piloto --sim` (recolhe os 416, envia
    os 473 e as 71 descrições; teto do dia US$ 8). Repetir no dia seguinte até fechar.
    Gasto restante previsto: cerca de US$ 1.
  - (b) Câmera: conferir que os 26 preços do piloto dão as 16 linhas de hoje
    (`linhas.csv` contra `export_rows`), depois `camera_corporal ativar` (já ativa: não
    muda nada). Meta: "mesmos itens de hoje e linhas na tabela".
  - (c) **Feito em 2026-12-08:** `drone_rpas treinar --ensaio`
    (`data/export/fase7/treinar_ensaio_drone.log`): candidato treinado com os mesmos
    rótulos, comparado em 197 mil itens de interesse e vizinhança mais 215.150 sorteados:
    0 mudanças, trava aprovou, nada trocado. A entrega 2 rodou de verdade (o caminho do
    modelo recusado continua só no teste).
  - (e) Em 2026-12-08 às 16h50 os lotes voltaram e foram recolhidos (`piloto_drone_2.log`,
    `piloto_camera_2.log`): drone falta enviar 478 PDFs, 1 compra ao modelo, 86
    descrições (estimado US$ 0,97); câmera falta 2 descrições ao catálogo. Teto do dia
    esgotado.
  - (f) 2026-12-08, 17h-18h15: o Diego subiu o teto do dia para **US$ 12** e mandou fechar
    a fase. A chave do Gemini no `.env` tinha sido trocada por um valor que não é chave do
    Gemini (53 caracteres, sem `AIza`; erro 401 `ACCESS_TOKEN_TYPE_UNSUPPORTED`); ele pôs
    a certa. A rodada que caiu deixou 2 descrições da câmera na fila do catálogo como
    `pendente`, sem vetor e sem lote, e a `codificar` nunca as reenviava (só enviava
    descrição nova). **Conserto:** `stage_db.catalog_unsent` e `retry` em
    `CodificarStage._catalog`, com teste em `tests/test_stages.py`. Enviado
    (`piloto_camera_5.log`, `piloto_drone_4.log`): câmera 2 descrições; drone 478 PDFs em
    4 lotes (US$ 0,99), 1 pedido de casamento, 86 descrições (US$ 0,03). Aviso sem efeito:
    `nao apagou files/...` (403), arquivo temporário enviado com a chave antiga.
    Os lotes voltaram em minutos (não em 24 h).
- Fechamento (mesma conversa):
  - Câmera (`piloto_camera_6.log`): piloto fechado, 26 preços, 18 publicados, US$ 0,01.
    As 16 linhas de `export_rows` estão entre as 18; as 2 novas e 3 atualizações vêm dos 6
    PDFs lidos (`publicar_muda.log`: 8 mudanças, todas da câmera). Publicado com
    `atualizar --so publicar`: `export_rows` câmera 16 → 18. `camera_corporal ativar`: já
    ativa, nada muda.
  - Drone (`piloto_drone_4.log` a `_7.log`): piloto fechado, 200 de 549 compras, 237
    preços, 96 publicados; retidos: `sem_codigo` 63, `sem_arquivo` 27,
    `fora_escopo:outro` 13, `casamento_fraco` 12, `nao_casou` 9, `preco_fora_da_faixa` 6,
    `documento_nao_descreve_item` 5, peça 4, locação 1, serviço 1. Custo do piloto US$ 1,90
    (estimado no início 1,73); carga inteira estimada em mais US$ 3,32. Estado `piloto`;
    `ativar` recusou sem conferência, como deve.
  - `sem_codigo` do drone (`avulsos/fase7/sem_codigo.py drone_rpas`): 58 com resposta
    "nenhuma classe serve" do catálogo, 5 com classe de confiança baixa. A classe 16741
    (veículos teleguiados) não estava entre os 15 candidatos (`item_catalog_matches.
    candidates`): a busca por palavras e por vetor não liga "drone" ao nome da classe. O
    modelo recusou certo. Caminhos para a fase 8: pôr as classes da família
    (`[catalog].classes`) sempre entre os candidatos da categoria prevista; ou cair no
    genérico da família quando o catálogo diz "nenhuma" e a categoria está certa.
  - Gasto da fase: US$ 1,92 (rodadas com `stats.pilot`). Gasto do dia US$ 9,2 de 12; mês
    cerca de US$ 13 de 20.
  - Testes 474 → 490.
- Fica para a conferência final:
  - As 96 linhas do drone: `data/export/categorias/drone_rpas/linhas_conferencia.csv` →
    `categoria drone_rpas piloto --ler` → `ativar` (carga cerca de US$ 3,30). As 18 da
    câmera: `.../camera_corporal/linhas_conferencia.csv`.
  - Os 58 drones sem classe (acima) e os `sem_codigo` de viatura (46) e não letal (13):
    talvez a mesma causa.
  - Funil dos pilotos: `progress.piloto` em `categories` e `funil.csv`.
  - O caminho "categoria do zero" (arquivo-modelo, envio ao rotulador, retreino que
    troca o modelo) só rodou em teste automático; o ensaio do treino rodou de verdade.
  - `casar` do piloto refaz as regras nas mesmas compras a cada rodada (a rodada do
    piloto não conta como "última rodada de casamento"): sem custo, mas lento em piloto
    grande.
  - Avisos `nao apagou files/...` (403): arquivos temporários enviados com a chave
    antiga ficam no projeto antigo do Gemini (limite de 20 GB por projeto).
  - (d) Fechar a fase: "Para encerrar" do arquivo da fase, commit.
- Armadilhas novas: `MAPA_DO_CODIGO.md`, seção 5 (cinco itens no fim).

### 2026-12-08, fase 6, sessão conferidor de código e tipos
- Entregue (commit `feat(publicar): ...`): entregas 4 e 5 inteiras; 1, 2 e 6 em parte.
  1. `code_rules.py`: o que a descrição e o item do catálogo afirmam (potência,
     cilindrada, lugares, portas, câmbio, combustível, propulsão, tração, cabine, forma,
     mais os da fase 5), mínimo do catálogo tratado como mínimo, ano antigo fixado,
     tipo de comparação com família, `Family.choose` e a trava da enriquecida.
  2. `[catalog].attributes`, `blocked_codes`, `comparison_fallback` e
     `[[comparison_types]]` lidos e conferidos (`categories.py`); listas em `viatura.toml`
     (29 tipos), `arma_nao_letal.toml` (14) e `camera_corporal.toml` (1).
  3. Na `publicar` (`publish_rules._checked_code`, `_locked_enriched`,
     `one_code_per_description`): código que contradiz cai para o genérico do tipo, com
     `codigo_generico`; `tipo_comparacao` e `marca` preenchidas; um código por descrição
     idêntica; enriquecida que inventa não sai. A decisão gravada não é reescrita.
  4. `medir`: tabela "Codigo do catalogo e descricao (fase 6)"; em B, a linha que só
     mudou de código continua valendo para casamento e preço.
  5. `exportar`: colunas `Tipo de Comparacao`, `Marca` e `Confianca do Casamento`.
- Medido (`data/export/fase6/medir_antes.log` e `medir_depois.log`; `ensaio_*.log`;
  `avulsos/fase6/calibra.py`):
  - Código contraditório em B, nas linhas que mantiveram o código: 18,7% → 7,65% (meta
    5%). Das 148 `atributo_contraditorio`: 93 viraram genérico, 40 ficaram com o código,
    13 já não eram publicadas, 2 tinham outro código.
  - Linhas com contradição sem aviso (conferidor em toda `export_rows`): 3.175 → 0.
  - Descrições idênticas com códigos diferentes: 57 → 0. Sem tipo: 9.602 → 0.
  - Código genérico: 2,9% (levantamento) → 37,6% (3.610 de 9.607). `confianca_codigo`:
    alta 3.716 → 2.801, média 4.589 → 2.696, baixa 1.297 → 500, genérico 0 → 3.610.
    Quem deu o código: pacote 5.911, conferidor 3.166, modelo 333, mais próximo 197.
  - O conferidor contra B: acusa 94 de 135 contraditórias com texto (70%) e 73 de 549
    `ok` (13%). Com potência a 10% e sem o tratamento de mínimo eram 79 e 110.
  - Enriquecida: linhas sem ela 926 → 1.442 (516 seguradas pela trava). Contra B: segura
    6 de 13 `inventa` e 28 de 691 `ok`.
  - Linhas publicadas 9.602 → 9.607 (o nome da classe mudou em linhas com código novo, e
    com ele a mediana do filtro de preço: 6 entraram, 1 saiu). B: iguais 666, mudaram de
    linha 66, só de código 173, certas que saíram 11 de 660 (igual à fase 5). Casamento
    errado 0,48%, sem base 0,9%, preço com problema 1,03%: não mudaram.
  - Sem apontamento (nas 493 que mantiveram linha e código): 69,5% → 79,3%.
  - Testes: 454 → 470. Custo: zero.
- Desvios do plano:
  - A fase **não fechou**: entregas 3, 7, 8 e 9 dependem de modelo pago (pergunta 1) ou
    de baixar o catálogo novo. O teto do dia estava estourado (US$ 5,28 de 5).
  - O conferidor roda na `publicar` e não grava em `description_decisions`
    (`attribute_check`, `tipo_comparacao` da tabela continuam vazias): evita reescrever
    15 mil decisões e faz a regra editada valer na rodada seguinte.
  - Não há escolha de código específico por regra: tentada e retirada (ambulância →
    "veículo transporte animal"). Por isso o genérico subiu para 38%.
  - O genérico é o da classe do **tipo da descrição**, não o da classe do código errado.
  - A trava da enriquecida tira o texto (campo vazio) em vez de marcar com aviso.
  - `codigo_nao_conferido` é aviso novo, fora da lista do plano.
- Contratos alterados: resumo; seção 1 (`publicar`); seção 3 (`export_rows`); seção 6
  (dois avisos); seção 7 (`[catalog]`, `[[comparison_types]]`); seção 14 nova.
- Fica para a conferência final:
  - As 173 linhas de B que só mudaram de código e uma amostra das 3.610 genéricas:
    `select * from export_rows where warnings ? 'codigo_generico'`.
  - As 40 `atributo_contraditorio` de B que mantiveram o código:
    `avulsos/fase6/calibra.py perdidas`.
  - As 516 linhas que perderam a enriquecida e os tipos (lista em
    `fase-6-codigo-descricao.md`; contagem por tipo no fim do `medir`).
- Fechamento (mesma conversa, commit `feat(publicar): separa ...`): tipos validados pelo
  Diego; `variants` em `[[comparison_types]]` (`code_rules.Variant`, `refined`): a
  subdivisão vale só para comparar preço, o conferidor olha o tipo sem ela. Publicado:
  2.307 linhas mudaram só de tipo (`medir_depois2.log`); van até 16 lugares 914, acima
  207, sem lugares 196; picape cabine dupla diesel 398, flex 349, sem combustível 135;
  cabine simples flex 148, diesel 40, sem 49; cabine não informada flex 145, diesel 106,
  sem 163. As outras medidas não mudaram. Conserto: `code_rules.py` tinha 400 linhas
  repetidas por um remendo errado (as definições de baixo valiam; comportamento igual).
  Testes 474. Gasto da fase: US$ 2,07 (as duas medições).
  **Ressalva da fase, para a fase 8:** entrega 2 (escolher a específica entre PDF e
  PNCP; cuidado: `package_keys` usa `specific_description` e não pode mudar, a escolha
  nova tem de ser só para a linha publicada) e entrega 9 (baixar o CATMAT novo e conferir
  os códigos publicados); a chave única por descrição não foi feita (as decisões seguem
  com as chaves do pacote; "um código por descrição" é garantido na linha publicada).
- Pendências para a próxima sessão:
  - (a0) **Medição recolhida em 2026-12-08** (`data/export/fase6/medicao/recolhe.log`;
    `avulsos/fase6/mede_resgate.py`). Gemini 3.5 flash-lite em lote, catálogo da família
    na frente, 10 descrições por pedido, 673 descrições de B: custo real US$ 0,602
    (US$ 0,89 por mil descrições; estimado 0,45: a conta de 3,2 caracteres por token
    subestima). Código específico sem contradição: piso (código de antes + conferidor)
    503 de 673; modelo 247. O modelo: 160 códigos que o conferidor derruba (24%), 254
    genéricos, 12 sem código. Nas 497 com veredito `ok`, repete o código em 122, dá
    outro específico em 97, genérico em 166, contraditório em 109. Só nas 170 em que o
    piso caiu para o genérico (onde ele seria usado): específico sem contradição 22
    (13%), contradiz 82, genérico 64, sem código 2. Conclusão: não substitui o código
    existente; como resgate das genéricas rende pouco. Não medido: modelo mais forte
    (`gemini-3.6-flash`, 2,5 vezes o preço), nem a qualidade dos 22 por revisor.
  - (a1) **Segunda medição, `gemini-3.6-flash`, recolhida em 2026-12-08**
    (`recolhe_gemini-3.6-flash.log`, `respostas_gemini-3.6-flash.json`; `mede_modelo.py
    --modelo`): custo real US$ 1,47 (estimado 1,48). Específico sem contradição 276 de
    673 (flash-lite 247; piso 503); contradiz 138 (20,5%); nas `ok` repete o código em
    156 de 497. Nas 170 genéricas do piso: específico sem contradição 23, contradiz 85,
    genérico 62. O modelo mais forte não muda a conclusão: o limite não é o modelo, é o
    catálogo (itens específicos demais, quase sempre com algum número que não bate).
    Entrega 8 feita. **O Diego confirmou a resposta b em 2026-12-08**: as entregas 3 e 7 saem da fase como "medidas e recusadas" e a `codificar`
    continua como está (etapa automática + conferidor na `publicar`).
  - (a) **Medição dos candidatos (entrega 8): ENVIADA em 2026-12-08 às 12:17** (o Diego
    subiu o teto do dia para US$ 8, de vez). Lote em
    `data/export/fase6/medicao/lote.json`. Recolher com `uv run python
    avulsos/fase6/mede_modelo.py --recolher` (imprime o custo real e a tabela da medição;
    não rodar o `despeja.py` antes: a chave dos pedidos depende do `b.jsonl` do envio).
    Montado: 673 descrições distintas das linhas de B, 68 pedidos, 2,8 milhões de tokens,
    US$ 0,45 estimado; pedido e resposta em `code_prompt.py` (com teste); o envio grava
    uma rodada `etapa:codificar` com o custo, para o teto contar. Exemplo de pedido em
    `data/export/fase6/medicao/exemplo_pedido.txt`. Não mudar o teto sem o Diego mandar.
    Desenho: as descrições distintas das linhas de B (cerca de 500), o catálogo compacto
    da família na frente (`data/export/pacote_dados/catalogo_viatura_compacto.txt`, 114 KB,
    cerca de 35 mil tokens), 10 descrições por pedido, Gemini em lote: cerca de 2 milhões
    de tokens, US$ 0,40 pelo custo real da `codificar` de 08/12 (US$ 0,33 por 744
    descrições). Critério: concorda com o código das linhas `ok` de B, passa no
    conferidor, e quantos genéricos de hoje viram específico sem contradição. Piso: a
    etapa automática atual. O Jev ficou fora da proposta (regra: só para treino).
  - (b) Se o modelo valer: `code_prompt.py` (pedido e leitura da resposta), fila em lote
    na `codificar` como a do `ModelMatcher`, resposta passando por `Family.choose`.
  - (c) Entregas 2 (escolha entre PDF e PNCP), 7 e 9; chave única por descrição.
  - (d) As da fase 5 continuam (backup de 05/12; `atualizar` inteiro na fase final).
- Armadilhas novas: no `MAPA_DO_CODIGO.md`, seção 5 (três itens no fim).

### 2026-12-08, fase 5, releitura dos PDFs recolhida e dois consertos (mesma conversa)
- Entregue (commit `fix(casar): ...`), a pedido do Diego ("há algo a melhorar?"):
  1. Releitura de 08/12 recolhida (`avulsos/fase4/recolhe.py` e `confere.py`): 493
     arquivos, 482 lidos, 11 erros, 5.780 itens; custo real US$ 1,87 (estimado no envio:
     US$ 1,50).
  2. Decisão herdada por descrição (`publish_rules.inherited_decision`,
     `Context.by_description`): sem decisão pela chave, vale a decisão da MESMA descrição
     do PNCP e categoria cuja descrição específica é quase igual à de agora (0,8; pacote
     antes da automática). A releitura muda o texto da linha e, com ele, a chave.
  3. Fornecedor lido só do PDF (ata; contrato sem capa) que não é fornecedor de nenhum
     preço da compra não é levado em conta (`match_rules.line_supplier`); aí a linha só
     casa com o número do item e o mesmo produto.
  4. O preço em aberto de item que saiu do escopo também ganha o registro `pulado`
     (a etapa `casar` ficava com 5 compras pendentes para sempre).
  5. `avulsos/fase5/refaz_regras.py` (regras em todo o recorte, sem custo) e
     `ensaio_publicar.py` (o que a `publicar` gravaria, sem gravar).
- Medido (`medir_depois2.log` a `medir_depois4.log` em `data/export/fase5/`):
  - Logo depois da releitura, sem os consertos: `export_rows` 8.647 → 8.546; certas de B
    fora 10 → 31 (17 esperando código, 5 `nao_casou`); `codificar andando` 956 → 1.162.
  - Com a decisão herdada: 8.709 linhas; certas fora 17; `codificar andando` 992.
  - Com o fornecedor da ata: 8.719 linhas; certas fora 13 de 660 (2,0% sem peso, 1,2% com
    peso; **limite 1%, passado**): 9 retidas de vez (`fora_escopo:outro` 2, `nao_casou` 2,
    `casamento_fraco` 2, `preco_fora_da_faixa` 2, `nao_vencedor` 1) e 4 esperando
    (`codificar` 2, `pdfs` 2). B sobre 662 linhas iguais: casamento errado 0,5%, sem base
    0,9%, preço com problema 1,0%; saíram com apontamento 81; a conferir 61.
  - Atas sem fornecedor no documento nem nos itens: 261 → 162 (meta menos de 50).
  - Segundo envio ao modelo: 9 pedidos (US$ 0,01), recolhidos.
- Desvios do plano: a decisão herdada adianta um pedaço da fase 6 (uma decisão por
  descrição). Foi feita porque a releitura tirava 170 linhas já decididas.
- Contratos alterados: seção 13 (decisão herdada; fornecedor da ata).
- Fica para a conferência final: a releitura da fase 4 devolve fornecedor errado em
  parte das atas (CNPJ do órgão, número truncado): medir em amostra das atas com
  `checks->>'prompt' = '2'`; e as linhas com decisão herdada (a `description_key` da linha
  publicada não é nenhuma das duas chaves do preço).
- Pendências para a próxima sessão:
  - (a) Etapa `codificar` paga rodada em 2026-12-08, com o sim do Diego e o teto do dia
    em US$ 6 só nesse dia (`avulsos/fase5/teto_do_dia.py`; de volta a 5): lote de 05/12
    recolhido (599 respostas, real US$ 0,23) e 744 descrições enviadas e recolhidas
    (estimado US$ 0,28, real US$ 0,33; rodadas 361 a 365). Depois da `publicar`
    (`medir_depois5.log`): `export_rows` 8.719 → 9.602; certas de B fora 13 → 11 de 660
    (1,7%; com peso 1,2%); `codificar andando` 995 → 0; `sem_codigo` 14 → 59. Código das
    linhas publicadas: pacote 8.713, automático 889 (`mais proximo` 512, `modelo` 377),
    todos de confiança `baixa`. B sobre 662 linhas iguais: sem mudança nas três taxas.
  - (b) As demais são as da entrada de baixo.
- Armadilhas novas: releitura de documento muda o texto e o índice das linhas; o preço
  perde a decisão (chave) e a resposta guardada do modelo aponta para linha que mudou.
  Depois de recolher releitura, rodar `casar`, `publicar` e o `medir`, e comparar as
  linhas certas de B que saíram.

### 2026-12-08, fase 5, sessão casamento e preço conferidos
- Entregue (commit `feat(casar): ...` de encerramento): as nove entregas.
  1. Conferência de preço em toda ligação (`price_rules.check_price`): `igual`,
     `total_como_unitario`, `mensal_x_n`, `virgula_deslocada`, `diverge`,
     `sem_preco_no_pdf`, mais `quantity_check`. Gravada em `item_matches` (migração 018)
     por `match_rules.grade`, para as regras e para o modelo. Na `publicar`: total como
     unitário sai com o unitário e a quantidade do PDF e o aviso
     `unitario_corrigido_pelo_pdf`; mensal × N vira `retido`, `fora_escopo:locacao`, etapa
     `casar`; `diverge` e `virgula_deslocada` deixam a ligação fraca (`preco_diverge`).
  2. Limite em "fornecedor + número": é o `weak_reason = preco_diverge` (vale para toda
     ligação com linha, não só para esse método).
  3. Quantidade diferente com preço igual rebaixa `forte` para `media` e gera o aviso
     `quantidade_diferente_do_pdf`.
  4. Confiança por ligação (`forte`, `media`, `fraca`) em `item_matches.confidence` e em
     `export_rows.match_confidence`.
  5. Casamento pela capa só com documento que descreve o item (`match_rules.describes`);
     senão `documento_nao_descreve_item` (pergunta 2 do painel, padrão).
  6. Atributos que têm de bater (`attribute_rules`; `[matching].must_agree` em
     `arma_nao_letal.toml` e `viatura.toml`).
  7. Uma linha, um item, com a exceção dos itens gêmeos (`twins`, `_share_twins`,
     `one_line_one_item`); escolha do documento por critério escrito (`best_link`).
  8. Resgate: empate entre gêmeos vira ligação (`fornecedor+preco+gemeos`); "já visto pelo
     modelo" passou a ser por preço; só vai ao modelo o que algum documento pode confirmar
     (`can_confirm`), e o resto fica registrado como `pulado` (pendência (c) da fase 1).
  9. Avisos novos (`vigencia_encerrada`, `unidade_incomum`, `desconto_percentual`,
     `bem_identificado`, `sem_preco_no_pdf`), corte de não vencedor (`nao_vencedor`) e
     faixa de preço da categoria (`[matching].confirm_below` e `confirm_above`).
  Também: tabela "Casamento e preço (fase 5)" no `medir`; `avulsos/fase5/ensaio.py`.
- Medido (`medir` em `data/export/fase5/medir_antes.log` e `medir_depois.log`; ensaios em
  `ensaio_base.log` e `ensaio_novo.log`; rodadas 341 a 344 de `collection_runs`):
  - B, sobre as linhas que continuam iguais (792 → 630 de 817): casamento errado 0,58%
    → 0,39% (meta 0,2%); sem base 1,40% → 0,87% (meta 0,3%); preço com problema 2,83%
    → 1,03% (meta 0,5%); certas no essencial 94,6% → 97,0%; sem apontamento 67,4% →
    69,6%. **As três metas não foram alcançadas na medição curta.** O que sobra é texto
    vago dos dois lados (duas linhas de peso 30 fazem 0,7 ponto do "sem base"), preço
    "suspeito" e atributo de veículo (potência, câmbio), que é da fase 6.
  - Linhas de B: saíram com apontamento 21 → 94; a conferir 3 → 83 (35 com o preço
    corrigido pelo PDF na tabela inteira; o resto trocou de documento); certas que saíram
    1 → 10 de 660 = 1,5% sem peso, 1,3% com peso (**limite 1%, passado**). Com as regras
    antigas no banco de hoje sairiam 6 (ensaio `--base`): é o efeito de a `casar` não
    rodar desde a fase 4 (linha `nao_e_item` pulada, releitura). Das 10: 5 retidas de vez
    (`preco_fora_da_faixa` 2, `nao_vencedor` 1, `nao_casou` 1, `fora_escopo:outro` 1) e
    5 esperando etapa paga ou releitura (`codificar` 3, `pdfs` 2). Lista em
    `data/export/fase5/ensaio_novo_b_que_sairam.txt`.
  - Total como unitário sem correção 30 → 0 (35 linhas corrigidas); locação publicada
    como compra 32 → 0 (17 preços retidos em `casar`); fora da faixa sem conferência 186
    → 154 antes → 0; não vencedor 18 → 6 antes → 0 (21 preços retidos); linha de PDF de
    dois itens diferentes 184 → 0; publicadas com preço não conferido e sem aviso: 0.
  - Três sinais batendo e não casados (`tres_sinais.py`): 136 (05/12) → 62 antes → 37
    (**meta 0, não alcançada**): 22 `fraco`, 9 "não consta", 6 `sem_preco_igual`. São
    empates entre itens quase iguais em que a linha foi dada a outro item.
  - `export_rows` 8.990 → 8.640 (saíram 401, entraram 51, 166 trocaram de documento ou
    de linha). Publicadas: `igual` 7.836, `sem_preco_no_pdf` 769, `total_como_unitario`
    35; `forte` 7.183, `media` 1.457.
  - Retidos novos: `documento_nao_descreve_item` 355, `preco_diverge` 61,
    `nao_vencedor` 21, `fora_escopo:locacao` (etapa `casar`) 17; `nao_casou` 705 → 988
    (os pulados deixaram de ficar `andando`: `casar andando` 278 → 14).
  - Ligações fracas por motivo (preços): `objeto_generico` 1.113, `preco_diverge` 262,
    `sem_fornecedor_nem_descricao` 35, `atributo_diferente` 14, `linha_de_outro_item` 4.
  - Parte paga: lote de 05/12 recolhido (251 pedidos, custo real US$ 0,076, já contado
    em 05/12); 1.514 preços pulados sem custo; 19 pedidos enviados (US$ 0,013 estimado),
    recolhidos na mesma sessão (rodada 346): 19 respondidos, 13 preços confirmados, 5
    "não consta", custo real US$ 0,020. Depois deles a tabela final ficou com 8.647 linhas.
  - Auditoria C (40 contratos pela capa), pelo critério `describes`: dos 33 confirmados
    passam cerca de 29; dos 7 ruins ficam retidos 5.
  - Testes: 426 → 452.
- Desvios do plano:
  - `mensal_x_n` não "volta para a etapa 3": o item não é reclassificado em `itens`
    (mexeria na previsão); o preço fica retido com `fora_escopo:locacao` na etapa `casar`.
  - "Uma linha, um item" tem exceção: itens gêmeos dividem a linha. Sem ela saíam 9
    linhas certas de B (contrato que soma dois itens numa linha).
  - Escolha do documento: confiança e preço na frente, e a ordem antiga (ata, com linha,
    mais recente) como desempate, no lugar de "o mais recente". E `resolve` herda a
    decisão de outro documento do mesmo preço: sem isso, 134 linhas voltavam para a fila
    do código.
  - `sem_preco_no_pdf` continua publicando (com aviso): reter tiraria 33 linhas certas
    de 38 em B.
  - Tipo do produto (granada × projétil) não entrou nos atributos: a auditoria julgou o
    mesmo padrão ora certo, ora errado. Documento sem fornecedor exige um termo do
    produto em comum, não "descrição parecida" (20 → 10 certas perdidas).
  - Tolerância de preço continua 0,5%; diferença de 2% a 6% ("lance final") é `diverge`.
  - As metas de erro por método fraco dependem do modelo só no que `can_confirm` deixa
    passar: o reenvio dos "643 com preço diferente" não foi feito, porque a conferência de
    preço recusaria a resposta.
- Contratos alterados: resumo; seção 1 (`casar`); seção 3 (`export_rows`); seção 4
  (cinco colunas de `item_matches` em vigor; `pulado`; `fornecedor+preco+gemeos`); seção 5
  (`nao_vencedor`, `documento_nao_descreve_item`, `preco_diverge`, `fora_escopo:locacao`
  na etapa 6, `preco_fora_da_faixa` pela faixa); seção 6 (avisos; `sem_preco_no_pdf`
  novo); seção 7 (`[matching]`); seção 13 nova.
- Fica para a conferência final:
  - Casos 2 e 4 de B: as 83 "a conferir" (`medir`) e as 10 certas que saíram.
  - As 35 linhas com `unitario_corrigido_pelo_pdf`: `select * from export_rows where
    warnings ? 'unitario_corrigido_pelo_pdf'`.
  - Amostra dos retidos novos: `select * from price_status where reason in
    ('preco_diverge', 'documento_nao_descreve_item', 'nao_vencedor')` e os
    `fora_escopo:locacao` com `stage = 'casar'`; e dos 988 `nao_casou` (inclui os
    pulados e os "não consta").
  - Contagem de cada `price_check` e de cada `weak_reason`: linhas 53 a 57 do
    `medir_depois.log`.
  - As 769 publicadas `sem_preco_no_pdf` (preço não conferido, com aviso).
  - Os 37 com três sinais: `data/export/fase5/tres_sinais_depois.log`.
  - As 13 ligações confirmadas pelo modelo no teste pago: as dos 19 pedidos
    respondidos por último em `item_match_requests` (rodada 346 de `collection_runs`).
- Pendências para a próxima sessão:
  - (a) `atualizar` inteiro com as etapas pagas continua para a fase final: 956 preços
    esperam código (`codificar andando`), 1.072 esperam PDF.
  - (b) Backup: o válido é de 05/12, anterior às fases 3 a 5.
  - (c) A fase 6 começa por `fase-6-codigo-descricao.md`, "Para começar". Ela herda:
    descrição pelo PDF quando o PNCP só traz o nome da classe ("Granada"), atributos de
    veículo no conferidor de código, e a troca da mediana por faixa por tipo.
  - (d) 40.483 ligações sem conferência são de compras fora do recorte (não publicam).
- Armadilhas novas: estão no `MAPA_DO_CODIGO.md`, seção 5 (ensaio antes de mudar regra;
  troca de documento muda a chave da decisão; gêmeos; 1 de 3 = 0,33; nome de classe como
  descrição; barra invertida em heredoc).
  - O gasto do dia estava em US$ 4,97 de 5 antes do teste: o teto do dia quase barrou
    os 19 pedidos.

### 2026-12-07 e 08, fase 4, sessão leitura conferida e recuperação
- Entregue (commit `feat(pdfs): ...` de encerramento): as oito entregas.
  1. Conferidor de linha (`extraction_rules.line_flags`): `conta_nao_fecha:<razão>`,
     `nao_e_item`, `sem_nome_produto`, `repetida`, `numero_repetido` e, a mais,
     `sem_valor`. As marcas ficam em `file_extractions.checks.lines` (migração 017); o
     casamento pula `nao_e_item` e `repetida` (`match_rules.Document.ignored`, também no
     pedido ao modelo), e a etapa `casar` revê a compra pelo `lines_changed_at`.
  2. Conferidor de documento (`document_checks`): soma × capa, fornecedor × capa, de
     onde vem o fornecedor, avisos `lista_parcial`, `itens_de_outro_fornecedor`,
     `soma_acima_da_capa`. `ExtractionChecker` roda dentro da etapa `pdfs`, sem custo.
  3. Documento longo em partes: resposta cortada vai em blocos de 5 páginas (depois 2),
     com uma página repetida entre blocos; as listas são juntadas e o documento só vira
     `ok` com todos os blocos (`file_rules.next_route`, `page_blocks`, `merge_extractions`).
  4. Fila de recuperação: `pdf:arquivo` (acima de 18 MB, inteiro pela Files API),
     `texto` (bloqueio "recitation", pelo `pdftotext`; DOCX e TXT), ZIP aberto, PDF em
     base64 decodificado, formato sem conserto registrado como ilegível
     (`checks.unreadable`). `pdf_tools.py` (poppler por subprocesso).
  5. Pedido ajustado (`PROMPT_VERSION` 2): fornecedor do documento sempre; preço
     registrado ou contratado, nunca o de mercado; não calcular total; marca no campo
     próprio; o que não é item (secretarias participantes, histórico de empenho, total).
  6. Tipo real: o modelo informa `tipo` e ele vai para `checks.real_type`. **Só grava**;
     quem usa (não duplicar aditivo, empenho não é contrato) é a fase 5.
  7. Teste pequeno (abaixo) e lista dos 40 PDFs longos (`data/export/fase4/a2_lista.csv`).
  8. Contrato de fornecedor que não venceu nenhum preço-alvo dentro do escopo não é
     baixado nem lido (`file_rules.skip_contract`, `StageRepository.files_to_work`).
  Também: tabela "Leitura dos PDFs" no `medir`; `gemini.read_text`, `generate`,
  `upload_file`, `batch_file_request`; `PNCP_POPPLER_DIR`.
- Medido (`medir` em `data/export/fase4/medir_depois.log`; antes em
  `medir_antes_do_pago.log`):
  - Lotes de 05/12 recolhidos (`avulsos/fase4/recolhe.py`): 1.321 arquivos, 1.180 lidos
    (14.078 itens), 141 erros; custo real US$ 5,52 (estimado no envio: US$ 2,41).
  - Documentos descartados por resposta cortada: 97 → 0 (82 em erro `MAX_TOKENS`, todos
    com caminho; 12 deles no recorte, enviados em 36 blocos).
  - Linhas "não é item" sem marca: 284 → 0 (564 marcadas). Itens com conta que não
    fecha, sem marca: 2.457 → 0 (2.777 marcados: 804 `/12`, 130 `/1000`, 1.719 `outra`).
    Outras marcas: `numero_repetido` 4.077, `repetida` 922, `sem_valor` 167,
    `sem_nome_produto` 49. 29.148 documentos conferidos em 21 s; 1.980 com alguma marca.
  - Atas sem fornecedor no documento nem nos itens: 250 → 261 antes do envio (meta menos
    de 50, **não alcançada**). 280 atas ganharam `reread = sem_fornecedor` (261 `ausente`
    mais as `parcial`); 174 estão no recorte e foram enviadas. Com elas em `enviado`, o
    `medir` mostra 95: é o piso, se toda releitura voltar com fornecedor. As 95 são de
    compras sem preço-alvo dentro do escopo, que a etapa não relê. Atas sem fornecedor do
    documento: 17,0% → 16,7% antes do envio (meta 5%; ver desvios).
  - Envio de 08/12 (`collection_runs` 325 e 326; `envio_recuperacao.log`): 493 arquivos
    em 517 pedidos e 7 lotes, 1,7 GB, 9 minutos, 0 erros. Por caminho: `pdf` 287 (205
    releituras e 82 PDFs de dentro de ZIP), `texto` 130 (99 DOCX, 30 PDFs bloqueados, 1
    TXT), `pdf:arquivo` 64, `pdf:5` 12 (36 blocos). Registrados como ilegíveis, sem
    custo: 92 (74 por formato: 37 RAR, 18 DOC, 14 RTF, 4 ODS, 1 ODT; 18 PDFs bloqueados
    sem texto). Estimado: US$ 1,50. Em erro e fora do recorte, sem envio: 169 (`pdf:5`
    70, `pdf:arquivo` 51, `texto` 48).
  - Conta do teto: rodada 325 com US$ 1,87 (envio 1,50 + testes avulsos 0,37) e rodada
    327 com US$ 3,11 (diferença entre o real e o estimado dos lotes de 05/12,
    `avulsos/fase4/lanca_diferenca.py`). Mês: US$ 8,85 de 20.
  - Custo por arquivo: US$ 0,0018 → 0,0019 (limite 0,0022).
  - Teste pequeno, parte 1 (`teste_pequeno_longos2.json`; junção refeita por
    `refaz_juncao.py`): três contratos de 31, 35 e 27 páginas em blocos de 5: 23 de 23,
    105 de 105 e 36 de 36 itens, nenhum número faltando, soma igual à capa nos três,
    nenhuma linha repetida. Primeira tentativa, sem página repetida (`teste_pequeno.json`):
    28, 189 e 34 itens (5 e 84 linhas de anexo sem preço a mais; 2 itens perdidos).
  - Teste pequeno, parte 2: 13 documentos de A com erro anotado relidos com o pedido novo;
    2 continuam com o erro (`A6-4`, quantidade deslocada uma linha; `A5-6`, documento de
    4 detentoras sem itens). Dos 6 com erro de item pela conta do `GABARITO.md`: 5
    consertados (`A1-1` quantidade e fornecedor; `A2-3` os 10 preços de mercado, conferido
    pelo número do item; `A2-5` os 12 totais calculados e o fornecedor; `A4-5` as 14
    linhas de secretarias; `A5-1`), 1 continua (`A6-4`). Meta: no máximo 2.
  - Contratos pulados (fornecedor que não venceu): 1.668 arquivos no recorte de hoje.
  - Custo dos testes avulsos: US$ 0,21 + 0,16 + 0,002 = US$ 0,37.
  - Efeito previsto no casamento (`avulsos/fase4/efeito_marcas.sql`; a `casar` não rodou):
    47 ligações únicas apontam para linha `nao_e_item` (34 preços) e 108 para `repetida`;
    16 linhas publicadas usam linha `nao_e_item`, 5 delas em B (4 com `linha` apontada, 3
    certas no essencial: saem quando a `casar` rodar, 0,5% das 660).
  - `medir`: medidas de B e de escopo iguais às do fim da fase 3 (nada foi publicado).
  - Testes: 388 → 426.
- Desvios do plano:
  - Marcas em `checks.lines`, não em `items[].flags`: não regrava a coluna `items`.
  - Resposta cortada não repete mais com teto maior (16 → 32 → 64 mil): as três
    tentativas custaram até US$ 0,08 cada sem resultado. Vai direto em blocos.
  - Blocos com uma página repetida e pedido próprio ("linha sem preço e sem quantidade
    não é item"): decidido depois do primeiro teste. A junção foi ajustada **olhando os
    três documentos do teste** (lote comparado pelo número): o resultado 164 de 164 é
    otimista; a fase 8 mede nos 40 da lista.
  - Arquivo grande em blocos de páginas foi escrito, medido e trocado pela Files API.
  - Releitura (`reread`): 422 documentos reprovados (280 `sem_fornecedor`, 142
    `conta_nao_fecha`); só os 205 do recorte foram enviados.
  - "Atas sem fornecedor extraído 17% → 5%" não é meta alcançável como escrita: conta a
    ata de vários fornecedores. A medida que vale é "nem no documento nem nos itens".
  - Termo aditivo e empenho: só o tipo gravado; nenhuma regra muda nesta fase.
  - A etapa `pdfs` inteira não rodou (baixaria 3.056 PDFs novos e enviaria até o teto):
    o envio foi feito por `avulsos/fase4/envia_recuperacao.py`, que chama `PdfsStage.send`
    sem o download e registra a rodada `etapa:pdfs`.
  - `casar` e `publicar` não rodaram: a `casar` envia pedidos pagos ao modelo.
- Contratos alterados: resumo; seção 1 (`pdfs`, quando o `casar` refaz); seção 4
  (`checks`, `lines_changed_at` em vigor; `flags` em `items` não existe); seção 5
  (`sem_arquivo` e `documento_ilegivel` com o contrato pulado e os caminhos); seção 12
  nova (leitura conferida).
- Fica para a conferência final:
  - Auditoria `A2`: `data/export/fase4/a2_lista.csv` (40 PDFs de mais de 10 páginas, 20
    atas e 20 contratos). Os lidos em blocos: `select documento_tipo, documento_id from
    file_extractions where status = 'ok' and (checks->>'chunks')::int > 1`; incluir uma
    amostra deles.
  - Reextraídos de A: os 13 de `teste_pequeno.json` (leitura nova guardada só no arquivo,
    não no banco). No banco, os que tinham `reread` (`A2-3`, `A2-5`) voltam pelo lote.
  - Conferir a volta do lote de 08/12: `avulsos/fase4/andamento.sql`; depois, atas com
    `checks.supplier = 'ausente'` (meta menos de 50) e os `reread_failed`.
  - As 16 linhas publicadas com linha `nao_e_item` e as 3 certas de B que saem.
  - Linhas `sem_valor`, `numero_repetido` e `conta_nao_fecha` publicadas (51 e 70 hoje):
    são da fase 5 (`price_check`).
  - Pedido novo contra o antigo em documento curto que estava certo: não medido (o teste
    só releu os 13 com erro). Amostra dos 48 de A que estavam sem erro.
- Pendências para a próxima sessão:
  - (a) Recolher o lote de 08/12 (`uv run python avulsos/fase4/recolhe.py`, sem custo, e
    `confere.py`), ou deixar para o `atualizar` da fase final.
  - (b) `atualizar` inteiro com as etapas pagas continua para a fase final: 3.056 PDFs a
    baixar e ler (cerca de US$ 6 pela conta do teto), 217 releituras fora do recorte não
    entram.
  - (c) Backup: o válido é de 05/12, anterior ao escopo e à conferência.
  - (d) A fase 5 começa por `fase-5-casamento-preco.md`, "Para começar". Ela lê
    `checks.lines` (`conta_nao_fecha:<razão>` para o `price_check`), `checks.real_type`
    e `checks.warnings`.
- Armadilhas novas: estão no `MAPA_DO_CODIGO.md`, seção 5 (PDF grande não se divide em
  páginas; bloco sem página repetida perde item; lote escrito de formas diferentes; PDF
  em base64; custo real acima do estimado; saída de script longo em arquivo).
  - `uv add` (instalar pacote) foi recusado pelo modo de permissão desta sessão: por isso
    o PDF é tratado pelo poppler, e não por uma biblioteca Python.
  - `collection_runs.dataset` tem 20 caracteres: `arquivos_conferencia` tem exatamente 20.

### 2026-12-07, fase 3, sessão ajuste das outras classes
- Entregue (commit `feat(classificar): ajusta o escopo das outras classes ...`):
  1. Contexto exigido (`[scope.context]`, `scope_source = regra:contexto`, escopo
     `outro`): `requires` tem de aparecer na descrição do item ou no objeto da compra;
     `when` limita a exigência. Ligado em `bicicleta`, `vestuario_operacional` e no
     capacete de `protecao_balistica`. O item fica marcado, não vai para `outros`.
  2. Peça, acessório e serviço por começo de descrição (`[scope.starts]`,
     `[scope.contains]`) em `arma_fogo`, `municao`, `drone_rpas`, `equip_comunicacao`,
     `equip_ti`, `protecao_balistica`, `bicicleta`, `camera_corporal`. Curso, turma e
     treinamento entraram no `servico` geral (`_scope.toml`).
  3. `[exclusion]` novo em `arma_fogo`, `drone_rpas`, `equip_comunicacao`, `equip_ti`,
     `protecao_balistica`, `vestuario_operacional`; ampliado em `arma_nao_letal`.
  4. Scripts: `amostra_classes.py` (com `--regras`, piloto de regra antes de reaplicar),
     `confere_classes.py` (`--regras`, `--banco`), `recupera_amostra.py`.
- Medido:
  - Amostra 1 (`conferencia_classes/`, 1.108 itens que passavam, 1.008 respostas; dois
    subagentes pararam em 50 de 100). Compra do bem da categoria, antes → depois (banco
    reaplicado, entre os que seguem): arma_fogo 76% → 100%; arma_nao_letal 73% → 83%;
    bicicleta 5% → 50% (8 seguem); camera_corporal 69% → 75%; drone_rpas 76% → 99%;
    equip_comunicacao 52% → 64%; equip_ti 76% → 89%; municao 79% → 82%;
    protecao_balistica 65% → 92%; vestuario_operacional 18% → 57%. Certos perdidos: 3 de
    498. As regras foram escritas olhando esta amostra.
  - Amostra 2 (`conferencia_classes2/`, 919 itens novos, sorteados depois das regras: o
    que sairia e o que ficaria; 838 recuperados, ver armadilhas). Entre os que seguem:
    arma_fogo 94%, arma_nao_letal 80%, bicicleta 33% (9), camera_corporal 75% (4),
    drone_rpas 100%, equip_comunicacao 38%, equip_ti 89%, municao 87%,
    protecao_balistica 78%, vestuario_operacional 50%. Entre os 362 que saem: 2 certos
    perdidos ("capacete com adesivação institucional", "projéteis 38SPL treina").
    Três ajustes vieram desta amostra (tirar "processador" das peças de TI, nome de
    classe de peça de arma, aro infantil em bicicleta): ela também ficou um pouco otimista.
  - `medir` (`medir_depois3.log`): viatura 96,3% e 12 de 1.617 (iguais); não letal 79,2%
    → 80,6% (170 de 183 passam; 0 de 137 derrubadas); B certas que saíram 1 de 660;
    `export_rows` 8.990 (igual); PDFs evitados 35,1% → 35,5%; preços-alvo 33.008 →
    32.907. Itens de interesse 184.898 → 179.193. Sem previsão: 0. Testes: 385 → 388.
  - Conferência antiga (`confere_respostas.py --banco`): viatura igual; nas outras, 6
    "compra que saiu" em 167 por `regra:contexto` (4 delas `nao_sei` de categoria).
- Desvios do plano:
  - O ajuste das outras classes era das fases finais; o Diego pediu agora.
  - Celular: a regra de contexto foi escrita e retirada. Os subagentes divergiram (24
    "da categoria", 19 "não sei" em 43) e o Diego decidiu que celular comum entra. Os
    38% e 64% de `equip_comunicacao` contam o celular genérico como erro ou dúvida.
  - Câmera fixa ("Câmera Vídeo tipo: domo") em compra de bodycam ficou passando: é nome
    de classe do catálogo usado para a câmera corporal.
  - Contexto não usa o órgão comprador: bicicleta genérica de compra da Guarda cujo
    objeto não cita a Guarda fica `outro`. **Medido e descartado** (a pedido do Diego,
    `avulsos/fase3/mede_orgao.py`, nos 1.846 itens conferidos, nome do órgão e da unidade
    em atas e contratos): a compra de segurança sai quase sempre em nome de "município
    de X / prefeitura municipal". Órgão de segurança aparece em 7 de 50 uniformes certos,
    52 de 119 em proteção balística, 55 de 128 armas de fogo, 74 de 136 munições, 8 de
    81 em comunicação. Como regra dura perderia mais da metade dos itens bons (43 de 50
    uniformes, 67 de 119 em proteção balística). Como resgate (órgão só salva o que o
    contexto tiraria) trouxe 0 certos e 22 erros (capacete de moto da Aeronáutica,
    bermuda de penitenciária, bicicleta ergométrica de bombeiro). Não usar o órgão.
- Contratos alterados: seção 4 (`regra:objeto`, `regra:contexto` em `scope_source`);
  seção 7 (`[scope.context]`); seção 11 (passo 4a).
- Fica para a conferência final:
  - `vestuario_operacional` (50%), `bicicleta` (33%), `protecao_balistica` (78%): o que
    sobra é uniforme civil que cita "defesa civil" ou "trânsito", colete de
    identificação, capacete de moto em compra de patrulhamento. Passa por rotular e
    retreinar o classificador de categorias, não por mais regra.
  - Itens marcados por contexto: `select predicted_category, count(*) from itens where
    scope_source = 'regra:contexto' group by 1`.
  - `erros.txt` de cada pasta lista o que os subagentes apontaram.
- Armadilhas novas:
  - `amostra_classes.py --regras` regrava `conferencia_classes2/`. Rodei de novo por
    engano e perdi chave e lotes; `recupera_amostra.py` refez 838 dos 919 a partir dos
    registros dos subagentes (os 81 sem par viraram `outros` sem interesse).
  - Subagente pode parar no meio do lote (50 de 100): mandar ler "até o fim" e conferir
    a contagem (`confere_classes.py` avisa).
  - "Processador Intel..." abre descrição de notebook; "(drone)" aparece no nome do
    próprio drone; cartucho de dardos em `municao` é alvo de `arma_nao_letal`.

### 2026-12-07, fase 3, sessão objeto da compra e conferência por subagentes
- Entregue (commit `feat(classificar): usa o objeto da compra ...`), além das seis entregas
  da entrada de baixo:
  1. Regra pelo objeto da compra (`scope_source = regra:objeto`): só quando o item não
     disse nada (texto e unidade), só no começo do objeto depois da fórmula de abertura
     (`scope_rules.object_start`, 80 caracteres), e nunca quando objeto ou item falam em
     aquisição/compra (`object_unless`). A locação só vale como "locação de <bem>", com o
     bem da categoria (`scope.object_nouns`); categoria sem `object_nouns` não usa.
  2. Unidade de tempo ou distância só marca `locacao` em categoria com `object_nouns`.
  3. Trava do modelo (`object_keeps`): objeto que começa por "aquisição de <bem>", sem
     seguro, locação, peça ou manutenção, faz o item ficar `indefinido` em vez de sair.
  4. `[exclusion]` de viatura ampliado (fórmula antes do nome; tanque, carro maca,
     aeronave, imóvel e outros). "caçamba basculante" entrou e saiu (tirava caminhão).
  5. `[scope]` com `nature = "aquisicao"` e `object_nouns` em `equip_ti`,
     `equip_comunicacao`, `drone_rpas`, `bicicleta`; `object_nouns` em `camera_corporal`.
  6. Modelo de escopo retreinado: `escopo-20261207-154315`.
  7. Conferência cega por 11 subagentes Sonnet: `avulsos/fase3/amostra_conferencia.py`
     (sorteio por estrato) e `confere_respostas.py` (`--banco` usa a decisão gravada hoje).
- Medido (`medir` em `data/export/fase3/medir_depois2.log`; antes = entrada de baixo):
  - Viatura que é compra de veículo, no teste: 93,7% → 96,3%; 1.666 de 3.587 passam. Só
    regras: 85,0% → 89,8%.
  - Compras de verdade derrubadas (viatura): 10 → 12 de 1.617 (0,7%, meta até 2%). Das
    12, 4 saem por `regra:objeto` e são locação rotulada como compra ("locação de
    veículos pesados", "locação de ambulância").
  - Não letal: 79,2% → 79,2% (0 de 137 derrubadas). Regra não melhora: o que sobra é
    genérico ("arma não letal", "granada", "spray").
  - Linhas certas de B que saíram: 1 de 660 (a mesma `B04-025`, esperando código). Saíram
    com apontamento: 18 → 21; as 3 novas são `fora` na auditoria (caminhão e ambulância
    em compra de locação, por `regra:objeto`).
  - PDFs evitados: 35,4% → 35,1% (9.407 de 26.763; a trava devolve itens ao PDF).
  - `export_rows`: 9.006 → 8.990. B (792 de 817): sem apontamento 67,4%; certas 94,6%;
    preço errado 2,8%. Tirados só na exportação: 0. Itens sem previsão: 0.
  - Conferência dos subagentes, 1.020 itens de 11 categorias, contra o banco depois da
    reaplicação (`confere_respostas.py --banco --lista`): `regra_objeto` 155 de 155
    confirmados fora (viatura 106, outras 49); `regra_item` 1 compra em 269; `modelo_sai`
    (viatura) 1 compra em 92, 13 "não sei"; excluído de viatura 1 errado em 90; "passa":
    viatura 3 de 111 não são compra, não letal 9 de 104, outras 44 de 199.
  - Previsão do banco: 10.941.805 itens; `publicar`: 2.857 linhas. Testes: 381 → 385.
- Desvios do plano:
  - Regra do objeto sem amarra ao bem errava nas outras classes ("calça tática" em
    "locação de imóvel", "munição" em "locação de estande"): por isso `{bem}`.
  - As três correções finais (unidade, trava, caçamba) vieram de erros apontados pelos
    subagentes na mesma amostra que depois as mede: os números da conferência são um
    pouco otimistas. A fase 8 confere em linhas novas.
  - Mantidos como estão, por decisão do pacote: moto triciclo excluído de viatura;
    "DATAKIT" como peça em não letal.
- Contratos alterados: seção 7 (`object_nouns`; `object_unless`, `object_keeps`,
  `object_keeps_unless`, `[object_starts]` em `_scope.toml`); seção 11 (unidade só em
  categoria alugável, passo `regra:objeto`, trava do modelo).
- Fica para a conferência final:
  - "Passa" nas outras classes: 44 de 199 não são compra do bem (peça e acessório avulso,
    serviço com drone, curso). Lista em `data/export/fase3/conferencia/discordancias.txt`;
    é o ajuste fino das outras classes (`[scope.starts]` de cada uma).
  - Material da conferência em `data/export/fase3/conferencia/` (fora do git): refazer
    com sorteio novo depois das fases 4 e 5.
  - As 12 compras derrubadas no teste e os rótulos "aquisição" que são locação.
- Armadilhas novas: regex de TOML se edita com a ferramenta de arquivo (heredoc perde
  barra); mudar regra de escopo refaz o banco inteiro (1 h 10).

### 2026-12-06 e 07, fase 3, sessão escopo marcado no item
- Entregue: as seis entregas, no commit `feat(classificar): ...` de encerramento.
  1. Escopo como segunda saída: `itens.predicted_scope` e `scope_source` (migração 016).
     O item é marcado, não descartado; a categoria diz a natureza que quer
     (`scope.nature`). Interesse das etapas 4 em diante = nota no limiar **e** natureza
     aceita (`db.in_scope_sql`); `indefinido` e nulo passam.
  2. Regras no arquivo: gerais em `categories/_scope.toml`, da categoria em `[scope]` e
     `[exclusion]`. Módulo puro `scope_rules.py`, com teste. Ordem: começo da descrição,
     contém, unidade, piso de preço estimado, natureza serviço, modelo, `indefinido`.
  3. Modelo de escopo (`scope_classifier.py`, `models/scope_classifier.joblib|json`,
     `escopo-20261207-025647`), treinado na tabela nova `scope_labels` (20.596 itens:
     16.784 de treino, 3.812 de teste; carga por `avulsos/fase3/carrega_rotulos_escopo.py`).
     Cobre só `viatura` (`drop_below` 0,5). Comando oculto `treinar-escopo`.
  4. Correções pontuais: máquina, reboque, triciclo, quadriciclo e lancha saem de `viatura`
     por `[exclusion]`; simulacro, airsoft e escudo saem de não letal; `interest_pattern`
     e `from_categories` (`municao`, `arma_fogo`, `outros`) trazem munição e lançador não
     letal; classe de serviço do catálogo em item `aquisicao` vira `sem_codigo`, não
     `fora` ("Comercialização - Automóvel").
  5. `indefinido` segue para o PDF. 6. Nada mudou no grupo de não letal (é da etapa 7).
  Também: a porta de escopo na `publicar` (`publish_rules.scope_gate`), as etapas 5 a 7
  só nas compras com preço-alvo dentro do escopo, `medir` com a tabela "Escopo (fase 3)".
- Medido (`medir` de 2026-12-07, em `data/export/fase3/medir_depois.log`; antes da
  aplicação o escopo estava gravado em 0 dos 3.812 itens de teste):
  - Viatura que é compra de veículo, no teste: 45,1% → 93,7% (meta 85%); 1.716 de 3.587
    passam. Só com as regras, sem o modelo: 85,0% (`avulsos/fase3/treina_offline.py`).
  - Compras de verdade derrubadas (viatura): 10 de 1.617 = 0,6% (meta até 2%).
  - Não letal do escopo, no teste: 74,9% → 79,2% (meta 90%, **não alcançada**); 173 de
    183 passam; 0 de 137 compras derrubadas.
  - Gabarito humano de 300: 0,9567 → 0,9567 (`avulsos/fase3/simula.py`).
  - Linhas certas de B que saíram: 1 de 660 = 0,2% (meta até 1%). É a `B04-025`, que
    não saiu pelo escopo (`aquisicao`): está `andando` em `codificar`, esperando código.
    Antes eram 5 de 660, herdadas da fase 1.
  - Linhas de B que saíram com apontamento: 18, todas `fora_escopo:locacao` pelo modelo
    (15 com escopo `duvida`, 3 `fora`). A conferir: 3 (as mesmas da fase 1).
  - Preços tirados por regra só na exportação: 4.079 → 0. Sem motivo gravado: 0.
  - PDFs evitados: 35,4% (9.682 de 27.369 documentos; meta 40%, **não alcançada**).
    14.063 de 33.295 preços-alvo seguem.
  - `price_status` retido na etapa `classificar`: viatura 19.130 (`outro` 9.573, `seguro`
    4.368, `locacao` 3.200, `servico` 920, `usado` 558, `peca` 511); não letal 81 (`peca`).
  - `export_rows`: 9.087 → 9.006. Medidas de B (795 de 817 linhas): sem apontamento 67,1%
    → 67,4%; certas no essencial 94,1% → 94,5%; preço errado 3,4% → 2,9%.
  - Itens de interesse no banco, por escopo (`avulsos/fase3/depois.sql`): `indefinido`
    102.255, `servico` 32.977, `aquisicao` 20.084, `outro` 17.651, `locacao` 9.353,
    `seguro` 7.080, `usado` 4.184, `peca` 941.
  - Previsão do banco inteiro: 10.940.484 itens em cerca de 1 h 10. `publicar`: 22.141
    linhas alteradas. Itens sem previsão: 0. Testes: 356 → 381.
- Desvios do plano:
  - Escopo marca e não descarta (decisão do Diego): valores a mais que o plano, `seguro`
    e `outro`; a categoria escolhe a natureza. Regras gerais valem para todas as
    categorias; o modelo só para as que têm rótulo.
  - Não letal ficou em 79,2%: o que passa e não é do escopo é nome genérico ("arma não
    letal", "granada"), que só a linha do PDF decide. O modelo não cobre a categoria
    (978 rótulos; derrubou 8,8% das compras no teste; `MIN_ROWS` = 300 por classe).
  - PDFs evitados em 35,4%: o resto é `indefinido`, que por regra segue para o PDF.
  - Duas escolhas foram feitas **depois de olhar erros do teste**, então o número do
    teste é um pouco otimista: tirar a unidade "serviço" das regras gerais e treinar
    `outro_bem` como `aquisicao`. A fase 8 confere em linhas novas.
  - Exclusão pelo objeto da compra (airsoft, paintball) foi retirada: tirava bastão de
    verdade. `service_field_excludes` (proposta da fase 0) não foi usado: o campo
    material/serviço entra só como entrada do modelo.
  - Rótulo `duvidoso` (223 itens: `preco_fora_da_faixa` ou nota de preço atípico) não
    treina nem mede.
  - `predicted_model` passou a levar o modelo de escopo e as assinaturas das regras:
    mudar regra de escopo ou de categoria refaz a previsão do banco inteiro (1 h).
  - Limite: o classificador de categorias foi rotulado com "locação vai para `outros`".
    Uma classe de locação acha marcados só os itens que hoje caem em `viatura`
    (5.019 com `locacao`); os que caem em `outros` precisam do caminho de classe nova
    (fase 7).
- Contratos alterados: resumo; seção 1 (interesse com escopo; recorte das etapas 5 a 7);
  seção 3 (`scope_labels`); seção 4 (`predicted_scope`, `scope_source`,
  `predicted_model`); seção 5 (`fora_escopo:<escopo>` na etapa `classificar` e `precos`);
  seção 7 (`[scope]`, `[exclusion]`, `interest_pattern`, `_scope.toml`); seção 9
  (`treinar-escopo`); seção 11 nova (escopo).
- Fica para a conferência final:
  - Conferência nova das linhas que saíram por escopo: `select * from price_status where
    stage = 'classificar' and reason like 'fora_escopo:%'` (19.211), com amostra por
    motivo; atenção ao `outro` (9.573, quase tudo piso de preço estimado) e ao `usado`.
  - As 18 linhas de B que saíram e a certa que espera código:
    `avulsos/fase3/b_que_sairam.sql`. As 15 com escopo `duvida` são de três compras
    (`13783279000179-1-000022/2026`, `05058466000161-1-000104/2025`,
    `07684756000146-1-000091/2025`): conferir no PDF se são locação.
  - As 10 compras de verdade derrubadas no teste: `data/export/fase3/erros_teste.txt`.
  - Não letal e PDFs evitados abaixo da meta: medir de novo depois das fases 4 e 5.
  - Escopo das outras categorias (só regras gerais): amostra de `locacao`, `seguro` e
    `servico` por categoria quando rodar para tudo.
- Pendências para a próxima sessão:
  - (a) `atualizar` inteiro com as etapas pagas fica para a fase final (decisão do
    Diego): 2.035 preços `andando` ou `esperando` em `pdfs`, 84 em `codificar`.
  - (b) Backup só no disco C (pendência (c) da fase 2). O de 05/12 é de antes do escopo;
    a cópia do classificador anterior está em `models/backup-itens-20261205-173455/`.
  - (c) A fase 4 começa por `fase-4-extracao.md`, "Para começar".
- Armadilhas novas:
  - Regex nos arquivos de categoria usa texto sem acento e minúsculo e `\y` como limite
    de palavra; `start_of` ignora número, marcador e "item 3 -" / "lote 01:".
  - `db.upsert` não serve para `scope_labels` (sem `updated_at`): usar `insert` em lotes.
  - Rótulo `aquisicao` de `package_reviews` tem ruído (locação e seguro marcados
    "dentro"): por isso o `duvidoso`.
  - Unidade "serviço" não é sinal de serviço em viatura (ônibus e sedan de verdade).

### 2026-12-05 e 06, fase 2, sessão coleta incremental inteira
- Entregue: as seis entregas, em `feat(coleta): ...` (`9bc5d3c`), mais o aviso da fase 3
  (`0f89ad2`) e o commit de encerramento.
  1 e 2. Contratos e atas por diferença, pelo mesmo caminho: a API tem busca por data de
     atualização (`/atas/atualizacao`, `/contratos/atualizacao`, filtro em
     `dataAtualizacaoGlobal`). `collect_rules.py` (puro, com teste), `Collector.
     collect_delta`, etapa `capas` nova. Varredura completa virou manutenção (`atas`,
     `contratos`); o `atualizar` não a chama.
  3. Etapa `itens`: a capa nova cria a compra (`db.seed_compras`, antes só a triagem
     antiga criava) e ela nasce na fila; a compra de capa nova ou alterada volta à fila
     se tem item de interesse.
  4. Capa alterada reabre: passo A (`detail_status` pendente), itens, e o casamento
     (`capa_changed_at`, migração 015; `match_pending_compras`). Item que mudou pede
     previsão e resultado de novo. Ata cancelada: gravada como cancelada e o preço sai
     com o motivo novo `documento_cancelado`.
  5. `classificar` já só tocava item sem previsão do modelo atual: nada a mudar.
  6. Recuperação: `atualizar --ate precos` iniciada em 2026-12-05 22:28, em segundo plano.
- Medido:
  - Atas perdidas nos três dias de amostra (01 a 03/12; `avulsos/fase2/mede_atas.py`,
    resultado em `data/export/fase2/medicao_atas.json`): 0 de 12.577 (meta: menos de
    0,5%). Verdade usada: varredura completa do dia de vigência 04/12 (484.047 atas, 969
    chamadas), filtrada pelas que têm `dataAtualizacaoGlobal` nos dias de amostra. A busca
    por atualização ainda achou 546 atas desses dias que a varredura de vigência não
    devolve. Contratos: 0 perdidos de 30.497 contra a busca por publicação.
  - Contratos no banco: publicação até 24/09 → 04/12, a véspera (`medir`). Atas:
    atualização até 11/11 → 04/12.
  - Chamadas de listagem (`collection_runs` 294 a 296): 1.389 para 144 dias (atas 325,
    contratos 1.064) = 0,31% de uma varredura completa (447 mil). Rodada diária esperada:
    3 dias por conjunto (ontem mais a cauda de 2), cerca de 110 chamadas (0,02%).
  - Rodada 294 (`etapa:capas`): 22:28 a 02:39, com a medição disputando o limite do PNCP.
    Atas: 35.151 novas, 14.725 alteradas, 79.857 iguais, 259 canceladas gravadas, 1.298
    compras devolvidas à fila. Contratos: 405.560 novos, 18.667 alterados, 42.331 iguais,
    3.223 compras devolvidas. Cerca de 113 mil compras novas.
  - Comparação "capa igual" com dado real, antes de ligar (`confere_igual.py`, dia
    22/09): de 5.189 capas no banco, 13 diferentes, todas mudança de verdade.
  - Etapa `itens` (rodada 297, desde 02:39): cerca de 380 compras por minuto; às 03:31
    faltavam 102,5 mil.
  - Testes: 324 → 355, todos passando.
- Desvios do plano:
  - Sem cauda de 15 dias para contratos: a retificação aparece no dia em que foi feita.
    Cauda única de 2 dias (`capas_rescan_days`), para a página que anda durante a leitura.
  - A alternativa "varrer só vigência futura e últimos N dias" não foi medida: a primeira
    saída (busca por atualização) existe e não perdeu nada.
  - "Duas rodadas em dias seguidos" não coube numa sessão: a segunda rodada é a do
    próximo `atualizar`; o `medir` mostra as chamadas e o percentual.
  - Compra de capa alterada só volta à fila de itens se tem item de interesse (53,6 mil
    de 724 mil compras tinham): baixar de novo as outras não muda nenhum preço.
  - "Capa mudou" = payload diferente do `raw` gravado, não uma lista de campos.
  - A fase fechou com a recuperação ainda rodando (o plano permite). "Compras novas sem
    itens" e "itens novos sem previsão" só zeram quando ela terminar.
- Contratos alterados: seção 1 (`capas`, `itens`, quando o `casar` refaz); seção 4
  (`capa_changed_at`, em vigor); seção 5 (`documento_cancelado`); seção 8
  (`capas_rescan_days`; some o `contracts_rescan_days` proposto); seção 9 (`atas` e
  `contratos` como manutenção); seção 10 nova (coleta incremental).
- Fica para a conferência final: repetir `avulsos/fase2/mede_atas.py` com 30 dias de
  amostra (argumentos = os dias; escolher um dia de vigência logo depois do último) e
  ler `perda_pct` de atas e contratos; conferir que cada dia de `collection_days`
  (`atas_alteradas`, `contratos_alterados`) tem três linhas depois de assentar; conferir
  o motivo `documento_cancelado` nos preços das 259 atas canceladas depois do primeiro
  `publicar`; decidir se a varredura completa de manutenção é necessária (se a perda em
  30 dias for 0, não é).
- Pendências para a próxima sessão:
  - (a) Confirmar que a recuperação terminou (aviso no painel) e apagar o aviso. Se
    parou: `uv run pncp-collector atualizar --ate precos`.
  - (b) Rodar `atualizar` inteiro: recolhe os lotes pagos da fase 1 (pendência (a) de lá),
    refaz o casamento das compras com capa alterada e publica. Conferir no `medir` a
    rodada diária de capas e as medidas de B (não podem piorar).
  - (c) Backup: o válido é `data/backup/pncp_local_2026-12-05.dump` (1,83 GB, conferido
    com `pg_restore -f NUL`). Copiar para fora do disco C quando o disco externo for
    confiável.
  - (d) Atualizar os números de linhas das tabelas em `MAPA_DO_CODIGO.md`, seção 2.
- Armadilhas novas:
  - O disco externo (D:) corrompe o que é gravado, sem acusar erro: dois `pg_dump`
    direto nele e uma cópia de arquivo bom saíram com o conteúdo estragado (hash
    diferente). `pg_dump` devolve 0 mesmo assim: sempre conferir com `pg_restore -f NUL`.
  - O banco tem 55 GB, mas o backup comprimido tem 1,83 GB: a tabela `itens` (47 GB)
    está inchada pelas previsões refeitas.
  - A API de consulta leva uns 15 s por página de 500 e, sob carga, devolve 429 e fica
    sem responder. As últimas páginas de um dia de vigência (perto da 970) não respondem
    em 60 s: a medição precisou de espera de 300 s.
  - `collection_runs.dataset` tem 20 caracteres: `contratos_alterados` tem 19.
  - Demais (primeiro dia define o ponto de partida; página que anda) estão no
    `MAPA_DO_CODIGO.md`, seção 5.

### 2026-12-06, fase 2, fim da recuperação do atraso (mesma conversa)
- Entregue: recuperação terminada às 11:38; `fix(banco): ...` (`8394ac7`); aviso da fase 3
  retirado do painel.
- Medido (`medir`, tabela "Coleta"; `collection_runs` 297 a 309):
  - Contratos: publicação até 05/12 (a véspera). Atas: atualização até 05/12.
  - Compras sem itens: 0. Itens sem previsão: 0.
  - Rodada diária de capas (302, a segunda em dias seguidos): 75 chamadas para 6 dias
    (3 por conjunto) = 0,017% de uma varredura completa; 17 minutos; 275 capas novas e
    88 alteradas. Etapas 1 a 4 do dia, sem atraso acumulado: capas 17 min, itens e
    classificar 3 min (140 compras, 2.703 itens).
  - `itens` (297): 121.544 compras em 5h23, 0 falhas, 1.245.666 itens gravados, 127
    itens com resultado a buscar de novo. `classificar` (298): 1.003.148 itens em 9 min.
    `precos` (300 e 308): cerca de 14,6 mil preços buscados; lista de arquivos de 2.307
    atas e 32.290 contratos (81.086 arquivos gravados), 0 erros.
  - Preços-alvo: 30.369 → 33.974. 3.609 ainda sem linha em `price_status`: são os
    novos, e ganham estado no próximo `publicar` (o `medir` os mostra como "sem estado"
    até lá; não é regressão). Medidas de B iguais às do fim da fase 1 (807 de 817).
  - Testes: 355 → 356.
- Desvios do plano: nenhum novo.
- Contratos alterados: nenhum.
- Pendências para a próxima sessão: (b), (c) e (d) da entrada abaixo. A (a) fechou.
- Armadilhas novas:
  - `db.upsert` media o lote pelas colunas enviadas, mas o SQLAlchemy acrescenta um
    parâmetro por linha para coluna com default em Python que não veio
    (`arquivos.download_attempts`): 5.959 arquivos num lote do passo A passaram dos
    65.535 parâmetros e a etapa `precos` parou (rodada 300). Corrigido: mede pelo total
    de colunas do modelo.
  - Rodar `atualizar` depois da meia-noite faz a rodada diária de capas antes de
    retomar o resto: é o esperado.

### 2026-12-05, entre as fases 1 e 2, sessão plano com conferência final
- Entregue: só documentação, nenhum código. Fase nova `fase-8-conferencia-final.md`;
  `fase-8-operacao.md` virou `fase-9-operacao.md` (`git mv`). Fases 2 a 7 ganharam a
  seção "Fica para a conferência final (fase 8)", o "Pronto quando" passou a pedir só a
  medição curta e o "Para encerrar" grava "pronta, falta conferência final". README do
  plano (ideia 4, tabela e ordem das fases, corte mínimo) e `GABARITO.md` (seção 4:
  conferência nova única e regra da medição curta) acertados. Commit
  `docs(plano): concentra a conferencia completa na fase 8 ...`, a pedido do Diego.
- Medido: nada.
- Desvios do plano: é a própria mudança. O que saiu de cada fase:
  - 1: interrupção ao vivo no meio de etapa → fase 8, entrega 3.
  - 2: controle de atas em 30 dias → fase 8, entrega 7 (na fase ficam os três dias).
  - 3, 5 e 6: conferência nova por subagente → uma só, fase 8, entrega 4 (300 linhas
    novas mais as de B que mudaram). Na 6, a medida de fechamento é o conferidor de
    atributos por código; na 5, a amostra dos "não consta" foi para a entrega 6 da fase 8.
  - 4: auditoria dos 40 PDFs longos (`A2`) → fase 8, entrega 5; na fase fica um teste
    pequeno (3 PDFs longos em blocos e os 9 documentos de A com erro reextraídos).
  - 7: conferência das 100 linhas do piloto, `ativar` e carga da categoria de teste →
    fase 8, entrega 8; a fase fecha com a categoria de teste em `piloto`.
  - Não saíram das fases: testes automáticos, `medir`, consultas, a previsão do banco
    (fase 3), a recuperação do atraso (fase 2), a medição dos três candidatos em 500
    descrições (fase 6) e o teste pequeno das etapas pagas.
- Contratos alterados: só o número da fase no motivo `alarme_qualidade` (8 → 9).
- Pendências para a próxima sessão: as da entrada abaixo continuam; a fase 2 começa por
  `fase-2-coleta-incremental.md`, "Para começar". Os comentários `Fase 7`/`Fase 8` em
  `src/` são da numeração antiga do ciclo de novembro, não deste plano: não mexer.
- Armadilhas novas: nenhuma.

### 2026-12-05, fase 1, sessão primeira rodada paga (mesma conversa)
- Entregue: teto liberado pelo Diego (`budget_usd_day` = 5, `budget_usd_month` = 20) e a
  parte paga das três etapas exercitada com o Gemini. Correção em `codificar` (commit
  `fix(codificar): ...`).
- Medido (`collection_runs` 283 a 293):
  - `pdfs`: 547 arquivos enviados com teto de 1 dólar (estimado US$ 1,00; real na coleta
    US$ 1,06, 2.706 itens), depois 1.321 em 12 lotes (estimado US$ 2,41). 64 falhas
    (erro de extração ou de envio; voltam até o máximo de tentativas).
  - `casar`: regras em 60 compras que ganharam extração; modelo: 3 pedidos enviados e
    recolhidos na rodada seguinte, depois 251 enviados (estimado US$ 0,17).
  - `codificar`: 20 decisões gravadas, 599 descrições enviadas ao catálogo (US$ 0,21).
  - Gasto registrado no dia: cerca de US$ 3,86. `price_status`: publicado 9.087, retido
    17.656, esperando 2.367, andando 1.259. `export_rows` 9.087 (as linhas novas dependem
    do lote do catálogo voltar).
- Desvios do plano: nenhum novo. A ressalva "etapas pagas não rodaram" da entrada abaixo
  deixou de valer para envio e coleta de `pdfs` e de `casar` e para o envio de
  `codificar`; a coleta de `codificar` ainda não rodou (lote não voltou).
- Contratos alterados: nenhum.
- Pendências para a próxima sessão:
  - (a) Rodar `atualizar` para recolher 1.321 arquivos, 251 pedidos de casamento e 599
    descrições; conferir a coleta de `codificar`, o gasto real e rodar o `medir`.
  - (b) Pergunta 5 do painel (metas) sem resposta.
- Armadilhas novas:
  - `CatalogClassifier._embed_descriptions` e `_embed_classes` refazem o vetor de tudo
    cujo `embedding_model` tem outro nome. As 25 mil descrições respondidas em 28/11 estão
    como `google/gemini-embedding-2` (OpenRouter) e a configuração diz
    `gemini-embedding-2`: a primeira rodada paga refez as 15.265 classes e 800 descrições
    fora do teto (cerca de US$ 0,07) antes de ser interrompida. Corrigido: `codificar` só
    calcula vetor da fila sem resposta (`StageRepository.catalog_queue_to_embed`). O
    comando antigo `classificar-catalogo` continua com o comportamento caro: não rodar.
  - Custo de vetor não passa pela conta "cabe no teto" antes de acontecer; só é somado
    depois. Pequeno, mas a fase 6 deve estimar antes.
  - O Gemini devolve 403 ao apagar o arquivo de um lote de casamento já recolhido: é só
    aviso, nada se perde.
  - A rodada 286 (`etapa:codificar`) foi fechada à mão como `interrompido`, com custo
    estimado de US$ 0,07, para o gasto entrar na conta do teto.

### 2026-12-05, fase 1, sessão esqueleto inteiro em uma sessão
- Entregue: as oito entregas da fase, num commit (`feat(pipeline): ...`, o seguinte a
  `672d482`).
  1. Contrato de etapa: pacote `stages/` (`base.py` com `Stage`, `Scope`, `Budget`,
     `StageResult`; um arquivo por etapa; `run_pipeline`).
  2. `atualizar [--ate | --so]`. Preço-alvo decidido por item (`publish_rules.
     target_category`); as etapas 5 a 7 trabalham nas compras que têm preço-alvo.
  3. Etapas que não esperam lote: `pdfs`, `casar` e `codificar` coletam o que voltou,
     enviam o que cabe no teto e devolvem.
  4. `price_status` (30.369 linhas) e 5. `export_rows` (9.087), gravadas pela diferença;
     `exportar` despeja `export_rows` (`data/export/itens_plaseg.xlsx` e `.csv`).
  6. Regras do pacote em `publish_rules.py`, com teste. Decisões de `package_reviews` em
     `description_decisions` (`avulsos/pacote_2026-11-29/carrega_decisoes.py`, já rodado:
     15.471); descrição nova entra pela etapa automática (5.029 decisões gravadas).
  7. `status` (funil) e `medir`. 8. Rodadas em `collection_runs` como `etapa:<nome>`.
  Também: `scripts/baixar_itens.py` e os dois temporários do OpenRouter foram para
  `avulsos/`; README da raiz com os comandos novos.
- Medido (comandos entre parênteses):
  - Entrega de 29/11 refeita (`avulsos/fase1/confere_entrega.py`; lista em
    `data/export/fase1/diferencas.csv`): das 9.091 linhas, 9.072 idênticas nas 28 colunas
    e 4 com coluna diferente; 15 saíram e 11 entraram; `export_rows` = 9.087.
    - 15 saíram: o classificador de 05/12 (rodada da câmera corporal) tirou o item do
      alvo. 12 de não letal (7 cartuchos de taser e 5 munições de borracha, hoje `outros`
      ou com interesse abaixo de 0,5) e 3 veículos (2 "automóvel básico com
      acessibilidade" e 1 Fiat Strada), hoje `outros`.
    - 11 entraram: 8 de viatura, 2 de não letal e 1 de câmera corporal. Compras que
      entraram no recorte depois de 05/12 e foram casadas agora; 10 com decisão da etapa
      automática (confiança `baixa`) e 1 que caiu numa descrição já decidida no pacote.
    - 4 com coluna diferente: 3 só em "Outros PDFs" (a compra ganhou mais uma ligação) e
      1 em que o casamento refeito apontou outra linha do PDF (ver "Armadilhas").
  - Preços-alvo com estado: 0 → 30.369 de 30.369 (`medir`; `select status, count(*) from
    price_status`): publicado 9.087, retido 17.517, andando 3.765; retido sem motivo: 0.
    O plano dizia 29.309: era a fatia de 29/11; hoje são 30.369 (viatura 28.991, não
    letal 1.358, câmera 20) por causa da previsão de 05/12 e da câmera corporal.
  - Preços que saíam sem explicação: 5.267 → 0. Os de classe de serviço têm decisão
    `fora` gravada pela etapa automática: 5.088 hoje (`fora_escopo:seguro` 3.733,
    `servico` 869, `locacao` 486), mais 102 de classe de outra família (`outro`).
  - Segunda execução seguida: nenhuma linha alterada em `price_status`, `export_rows`,
    `description_decisions`, `item_matches`, `item_match_status`, `arquivos`,
    `file_extractions`, `item_catalog_matches` (contagem, maior `updated_at` e md5 do
    conteúdo, antes e depois) e US$ 0,00. Ressalva: 3 arquivos que o PNCP recusa (erro
    422) foram tentados de novo até a terceira tentativa; só depois disso a repetição
    ficou sem nenhuma alteração.
  - `medir`: 67,1% (sem peso 57,7%), 94,1% (sem peso 80,9%), viatura 45,0% (8.845 de
    19.670), preço errado 3,4%, código contraditório 19,1%. Contados em 807 das 817 linhas
    de B; 3 "a conferir" (mesmo documento e código, outro `extracted_index`) e 7 fora da
    publicação (2 com apontamento, 5 certas no essencial: são dos 15 que o classificador
    tirou).
  - Comandos na ajuda: 18 → 5 (`init-db`, `atualizar`, `status`, `medir`, `exportar`).
  - Testes: 284 → 324, todos passando (`uv run pytest`).
  - Trabalho real da primeira rodada: 1.732 PDFs baixados (2,0 GB, sem custo), 866
    compras casadas pelas regras, 5.029 decisões automáticas.
- Desvios do plano:
  - **Etapas pagas não rodaram de verdade.** O teto nasce em 0 e ninguém o mudou; rodou
    só o caminho "sem teto" (para e informa a estimativa). Envio e coleta de lote em
    `pdfs`, `casar` e `codificar` chamam métodos que já existiam e tinham teste
    (`submit_batches`, `collect_batches`, `ModelMatcher._submit` e `_collect`,
    `CatalogClassifier._submit` e `_collect`), mas a costura nova não foi exercitada com o
    Gemini. A primeira rodada com teto deve ser acompanhada, com teto pequeno.
  - Interrupção no meio de uma etapa não foi ensaiada ao vivo: há teste do registro
    `interrompido` e a retomada é a das classes de baixo, que já a tinham.
  - `capas` só retoma varredura incompleta; começar varredura nova ficou para a fase 2
    (até lá, comandos `atas` e `contratos`).
  - `description_key` é a chave do pacote (`base` e `rework`), não o md5 de descrição
    específica + categoria: é o que faz as 15.471 decisões valerem. A chave única é da
    fase 6.
  - Campo novo no arquivo de categoria: `[target]` (só em `arma_nao_letal`), com o recorte
    da fatia de 28 e 29/11. A munição que o classificador põe em `municao` vale por item em
    qualquer compra (215 preços), não só nas compras da fatia antiga (189).
  - Motivo novo na lista fechada: `preco_fora_da_faixa` (o filtro de preço do pacote).
  - Custo conta no envio, pelo custo médio já pago da unidade; o real aparece na coleta.
  - Comandos antigos escondidos da ajuda, não levados para `avulsos/` (as etapas os usam e
    a varredura nova depende deles). `categoria` é da fase 7: por isso 4 comandos do
    caminho principal mais o `init-db`, e não 5.
  - `exportar` não traz `tipo_comparacao` nem `match_confidence` (vazias até as fases 5 e 6).
  - Consultas novas em `stage_db.py` (`StageRepository`), não em `db.py`, que já tinha
    1.660 linhas.
  - `medir` usa a conta ponderada; README do plano e `GABARITO.md` acertados (pendência (b)
    da fase 0). As metas não mudaram: pergunta 6 do painel.
  - Etapa `itens` pega toda compra com itens pendentes, sem a ordem pela triagem de capa.
  - `fase-1-esqueleto.md` ganhou a situação no resumo e a linha do `medir` acertada.
- Contratos alterados: seção 1 (etapas em vigor; `Scope`, `Budget`, `StageResult` como
  ficaram; preço-alvo); seção 2 (`description_key`); seção 3 (`price_status` com
  `description_key`; `export_rows` tipada; `description_decisions` com `descricao`,
  `note`, `catalog_tipo`, `code_source`, `item_kind` e o valor `catalogo_automatico`);
  seção 5 (`preco_fora_da_faixa` e como a fase 1 preenche cada motivo); seção 6 (dois
  avisos em uso); seção 7 (`[target]`; o que o código lê); seção 8 (`budget_usd_day`,
  `budget_usd_month`); seção 9 (comandos em vigor, antigos escondidos, `status-detalhe`).
- Pendências para a próxima sessão:
  - (a) Perguntas 1 a 6 do painel sem resposta; valem os padrões (teto 0).
  - (b) Quando houver teto: rodar `atualizar` com `budget_usd_day` pequeno (1 dólar) e
    acompanhar `pdfs` (envia), a rodada seguinte (coleta), `casar` e `codificar`.
  - (c) Preço em aberto para o modelo cuja compra não gera pedido (`ModelMatcher` pula)
    fica `andando` em `casar` para sempre: a fase 5 precisa gravar que foi pulado.
  - (d) `select_files_to_extract` não filtra pelo recorte: 7 dos 1.914 PDFs a ler são de
    fora das categorias ativas (pilotos antigos).
  - (e) Os 15 itens que o classificador de 05/12 tirou do alvo (lista em
    `diferencas.csv`) são caso de teste para a fase 3.
  - (f) Câmera corporal: 1 de 20 preços publicado; 15 esperam o código automático (pago)
    e 4 o casamento.
  - (g) A fase 2 começa por `fase-2-coleta-incremental.md`, "Para começar".
- Armadilhas novas:
  - O casamento por regras é da compra inteira: quando a compra ganha preço novo, a linha
    do PDF de um preço já casado pode mudar, e com ela a chave da decisão. Aconteceu em
    `00394452000103-1-019652/2025`, item 53: "caminhão tanque" virou "caminhão basculante"
    e a decisão do pacote deixou de valer (hoje sai com código automático).
  - `rows.pkl` da auditoria tem 9.089 chaves para 9.091 linhas: três preços idênticos do
    mesmo item (sequenciais 1, 2 e 3) foram religados ao sequencial 1. São três preços.
  - `package_reviews.enriched_description` não é a enriquecida entregue (é a dos passos 2
    e 2rw); a entregue é a do passo 3, que só existia em CSV (`data/`, fora do git). Agora
    está em `description_decisions`.
  - Script passado ao Bash do Claude por heredoc perde uma barra invertida de cada par:
    arquivo com regex se escreve com a ferramenta de arquivo.
  - `status` leva cerca de 1 minuto (recalcula o que falta em cada etapa).
  - Etapa paga parada pelo teto deixa uma linha `etapa:<nome>` em `collection_runs` a
    cada `atualizar`; é esperado.

### 2026-12-05, fase 0, sessão fundação inteira em uma sessão
- Entregue: as sete entregas da fase.
  1. Commit do pendente da câmera corporal, como estava (`5c9299f`), depois do sim do Diego.
  2. `avulsos/` com LEIAME: pilotos, fatias, utilitários, os 32 scripts do pacote de 29/11
     e os da auditoria, movidos sem edição (`da31fb9`). Em `scripts/` ficou só
     `baixar_itens.py` (o pipeline usa até a fase 1).
  3. `categories/<nome>.toml` (15 categorias, `outros.toml`, `_cover_groups.toml`) e o
     módulo `categories`; `item_rules` e `triage_rules` montam os dicionários dele (`ff6b39f`).
  4. Tabela `categories`: 3 `ativa`, 12 `treinada` (migração 014).
  5. `package_reviews` em `models.py`; `audit_verdicts` carregada por
     `avulsos/auditoria/carrega_vereditos.py`.
  6. `migrations/` 001 a 014, aplicadas pelo `init-db`, com `schema_migrations` (`2799434`).
  7. Poppler 26.09.0 instalado pelo winget; `pdftoppm` renderizou páginas de um PDF de
     `data/arquivos`.
- Medido:
  - Arquivos alterados sem commit: 11 → 0 (`git status`).
  - Testes: 269 → 284, todos passando (`uv run pytest`); os 269 antigos sem alteração.
  - Lugares onde se define uma categoria: 6 → 1 (com as duas ressalvas de "Desvios").
  - Scripts fora de `avulsos/` que o pipeline não usa: 9 em `scripts/` mais os de `data/` → 0.
  - Previsão com as categorias lidas do TOML: 101.995 itens refeitos sem gravar (8.870
    compras sorteadas por md5 mais as 22 com câmera corporal, 24 itens pela regra de
    texto), 0 diferentes do gravado, antes e depois da troca. Script descartável, não
    guardado.
  - Dicionários: `CATEGORIAS`, `CATEGORY_RULES`, os textos de `GRUPOS` e as perguntas
    enviadas ao Jev (item e capa) idênticos byte a byte aos de antes; `SIEVE_PATTERN` com
    as mesmas 90 alternativas em outra ordem.
  - `select name, status from categories`: 15 linhas, 3 `ativa`.
  - `select audit, count(*) from audit_verdicts group by 1`: B 817, A 48, C 40. Soma dos
    pesos de B: 8.209. Taxas ponderadas refeitas pelo banco batem com o levantamento
    (código contraditório 19,0%, preço errado 3,4%, casamento errado 0,6%, sem base 1,4%).
  - `init-db` ensaiado num banco vazio criado e apagado na hora: banco novo (roda as 14),
    segunda vez (nada), banco antigo sem controle (13 como `base` e roda a 014), banco
    antigo incompleto (para com instrução). No banco real: 13 `base`, 1 `aplicada`.
- Desvios do plano:
  - `scripts/baixar_itens.py` não foi para `avulsos/`: o pipeline ainda o usa (passo B).
  - `catalog_openrouter.py` e `openrouter.py` (temporários de 28/11) continuam em `src/`:
    a CLI os importa, e mexer em comando da CLI está fora da fase. Ficam para a fase 1.
  - Ressalva 1 de "um lugar só": a coluna `catalog_classes.category` do banco continua
    carregada como estava (122 classes, iguais às do TOML) e
    `docs/catalogo_classes_categorias.csv` foi mantido como registro com o nome das classes;
    um teste exige que CSV e TOML batam. Ninguém em `src/` lê essa coluna hoje.
  - Ressalva 2: `[scope]`, `export_group`, `[catalog]` estão gravados no TOML e nenhum
    código os lê ainda (fases 3 e 6). Os valores de `[scope]` de viatura vêm do remendo de
    29/11 (`passo1_lotes.py`); `service_field_excludes` é proposta, não medida.
  - A lista de categorias do grupo `drone_bicicleta` saiu em outra ordem
    (`bicicleta`, `drone_rpas`); nada depende dela.
  - README e `GABARITO.md` também foram corrigidos (caminhos novos), além do que a seção
    "Para encerrar" pede.
- Contratos alterados: seção 3, `categories`, `audit_verdicts` (ganhou `details` e
  `extracted_index`; tabela de colunas) e `package_reviews` em vigor, e tabela nova
  `schema_migrations`; seção 7 em vigor, com `order`, `secondary_groups`,
  `scope.nature = "ambos"`, `catalog.classes` como lista de tabelas, `_cover_groups.toml`
  e a regra de montagem do critério e da peneira; seção 9, o que o `init-db` faz.
  `Settings.categories_dir` (`PNCP_CATEGORIES_DIR`) é novo.
- Pendências para a próxima sessão:
  - (a) As quatro perguntas do painel continuam sem resposta; valem os padrões.
  - (b) Os pontos de partida "58% sem apontamento" e "81% certas em escopo, casamento e
    preço" são conta bruta na amostra; a ponderada dá 67,1% e 94,1% (ver `GABARITO.md`,
    seção 1, "Atenção"). A fase 1 decide qual conta o `medir` usa e acerta o README do plano.
  - (c) A fase 1 começa por `fase-1-esqueleto.md`, "Para começar".
- Armadilhas novas:
  - A tabela `tmp_pred_before_20261205` já não existia no começo da sessão (a outra sessão
    a removeu); `avulsos/auditoria/build.py` a consulta e não roda mais como está.
  - Qualquer comando da CLI chama o `create_all` e cria tabela nova vazia: por isso o
    controle de migrações é "tabela com registro", não "tabela existe".
  - Arquivo SQL com `%` pelo `exec_driver_sql` do SQLAlchemy falha; usar o cursor do psycopg.
  - Os CSV dos subagentes têm `;` dentro da `obs` em algumas linhas: o leitor tem de juntar
    os campos a mais na última coluna (`carrega_vereditos.read`).
  - Terminal aberto antes da instalação do poppler não enxerga o `pdftoppm`; reabrir.
  - Os scripts de `avulsos/pacote_2026-11-29/` que usam `Path(__file__).parent` esperam os
    dados ao lado: para rodar, copiar de volta para `data/export/pacote_dados/`.

### 2026-12-05, antes da fase 0, plano e documentação
- Entregue: `docs/plano_pipeline/` (README, fases 0 a 8, ESTADO, CONTRATOS,
  MAPA_DO_CODIGO, GABARITO) e `CLAUDE.md` na raiz. Nada de código alterado.
- Medido: nada novo. Os pontos de partida das metas são os de
  `docs/PONTOS_DE_FALHA_2026-12-05.md`.
- Desvios do plano: nenhum.
- Contratos alterados: versão inicial, toda ela **proposta**; nenhum nome existe no código.
- Pendências para a próxima sessão: (a) confirmar com o Diego que a rodada da câmera
  corporal terminou antes de tocar em `item_rules.py`; (b) há 10 arquivos alterados e 3
  itens novos sem commit (`git status`): parte é da câmera corporal (outra sessão), parte
  é desta (`docs/PONTOS_DE_FALHA_2026-12-05.md`, `docs/plano_pipeline/`, `CLAUDE.md`);
  (c) as quatro perguntas do painel estão sem resposta.
- Armadilhas novas: a tabela `tmp_pred_before_20261205` guarda as previsões de antes da
  rodada da câmera corporal; não apagar sem perguntar.
