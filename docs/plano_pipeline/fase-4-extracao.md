# Fase 4: extração dos PDFs

## Resumo para o Diego

A leitura dos PDFs é boa em documento simples, mas erra em tabela complicada e joga fora
os documentos mais longos. Esta fase põe uma conferência automática em cada linha lida e
recupera os documentos perdidos. Custo: alguns dólares de Gemini
para reler o que foi perdido; eu aviso o valor antes de gastar. A fase fecha com a
medição curta; a conferência dos documentos longos, um a um, fica para a conferência
final (fase 8).

**Situação (2026-12-08): pronta, falta a conferência final.** Todo documento lido passa
por uma conferência automática, sem custo: nenhuma linha "não é item" ou com conta errada
fica sem marca (eram 284 e 2.457). Documento longo cortado não é mais jogado fora: vai em
partes. No teste, três contratos de 27 a 35 páginas lidos em partes saíram iguais à
leitura inteira (164 itens de 164), e dos 13 documentos com erro conhecido só 2 continuam
com erro. A releitura de 493 documentos que falharam ou foram reprovados foi enviada em
08/12 e volta em até 24 h. Gasto da fase: cerca de US$ 1,90. Os números estão no
`ESTADO.md`.

## Para começar (agente)

- Ler, nesta ordem: `CLAUDE.md` (raiz), `ESTADO.md`, este arquivo, `CONTRATOS.md`,
  `MAPA_DO_CODIGO.md` e `GABARITO.md`.
- Conferir no `ESTADO.md` se há resposta nova do Diego nas perguntas do painel.
- `git status` e `uv run pytest`: árvore e testes no estado que a fase anterior deixou.
- Fase 1 pronta. Poppler instalado (fase 0), para ler PDF com mais de 10 páginas.
- Estimar o custo da recuperação (97 documentos longos + bloqueados + grandes) e dizer
  ao Diego antes de enviar.
- Os validadores rodam sobre o que já está gravado: não reextrair os 27.332 documentos.

# Detalhe (para o agente)

**Objetivo:** a etapa `pdfs` entrega linhas conferidas, diz quando não confia nelas e não
perde documento.

## Ponto de partida (seção 2 do levantamento)

- Em documento limpo a extração é boa: 0 item faltando em 554; em 93% dos contratos a soma
  dos itens bate com a capa.
- 9 de 48 documentos conferidos tinham erro de item: coluna errada ("preço de mercado"),
  total calculado errado, quantidade deslocada uma linha, tabela de secretarias lida como
  itens.
- Na base: 2,1% dos itens com unitário × quantidade ≠ total; 284 linhas que não são item;
  5,8% de descrições com até 15 caracteres; 889 documentos com número de item repetido.
- Fornecedor ausente em 17% das atas e 8% dos contratos.
- 97 respostas cortadas no teto de tokens foram jogadas fora inteiras (as atas mais
  longas). 104 bloqueios "recitation", cerca de 100 PDFs acima de 18 MB e 562 arquivos que
  não são PDF nunca foram reenviados.
- A conferência só cobriu PDFs de até 10 páginas. Tabela longa não foi testada.

## Entregas

1. **Validador de linha, por código, depois de cada extração.** Marca em cada item:
   conta que não fecha (e se a razão é 12, 100 ou 1.000), descrição que não nomeia produto,
   linha que não é item (total, texto de empenho, número de processo), linha repetida,
   número de item repetido. Nada é apagado; o casamento passa a ler as marcas.
2. **Validador de documento.** Soma dos itens contra o valor da capa; fornecedor do PDF
   contra o da capa; aviso de "lista parcial" ou "itens de outro fornecedor".
3. **Documento longo em partes.** Resposta cortada não se descarta: o PDF é reenviado em
   blocos de páginas e as listas são juntadas. Vale para os 97 perdidos e para os próximos.
4. **Fila de recuperação** para o resto: arquivo acima de 18 MB pela API de arquivos do
   Google; "recitation" com segunda tentativa por texto extraído do PDF; arquivo que não é
   PDF (imagem, DOCX, ZIP) convertido quando der, registrado como ilegível quando não der.
5. **Pedido ajustado** nos pontos medidos: fornecedor do documento sempre (inclusive ata de
   detentora única); em tabela com mais de uma coluna de preço, o preço registrado ou
   contratado; não calcular total que o documento não traz; marca e modelo no campo próprio.
6. **Termo aditivo e nota de empenho reconhecidos pelo tipo real**, para não duplicar itens
   da ata original nem tratar empenho como contrato.
7. **Teste pequeno de documento longo.** Três PDFs de mais de 10 páginas lidos em blocos
   e comparados por código: número de itens, itens repetidos na quebra de bloco, soma
   contra a capa. Os 9 documentos de A com erro de item são reextraídos com o pedido
   ajustado e comparados por código com os erros anotados em `details`. A auditoria dos
   40 PDFs longos (`A2`) passou para a fase 8, entrega 5; aqui só se sorteiam os 40 e se
   deixa a lista pronta.
8. **Pular antes de pagar.** Contrato de fornecedor que não venceu nenhum item ativo da
   compra não vai para o Gemini (3.138 documentos e US$ 5,00 na fatia).

## Metas

| Medida | Hoje | Meta |
|---|---|---|
| Documentos descartados por resposta cortada | 97 | 0 |
| Atas sem fornecedor no documento nem nos itens | 250 | menos de 50 |
| Atas sem fornecedor extraído | 17% | 5% |
| Linhas "não é item" que chegam ao casamento sem marca | 284 | 0 |
| Itens com conta que não fecha, sem marca | 2.457 | 0 |
| Dos 9 documentos de A com erro de item, os que continuam com o erro anotado depois de reextraídos | 9 | no máximo 2 |
| Documentos com erro de item na conferência (48 curtos + 40 longos) (**confirmada na fase 8**) | 9 de 48 | no máximo 1 em 20 |
| Itens faltando em documento longo (**confirmada na fase 8**) | não medido | no máximo 2% |
| Custo por arquivo | US$ 0,0018 | não sobe mais de 20% |

## Como ficou (2026-12-08)

O que mudou em relação ao desenho acima, com o motivo (detalhe no diário do `ESTADO.md`
e em `CONTRATOS.md`, seção 12):

- As marcas de linha ficam em `file_extractions.checks.lines`, pela posição, e não numa
  chave `flags` dentro de cada item: a lista `items` continua sendo o que o modelo
  devolveu, e o conferidor é refeito sem regravar a leitura.
- Marca a mais: `sem_valor` (linha sem preço nem quantidade em documento que tem preço).
- Resposta cortada vai direto em blocos de 5 páginas (depois 2), sem repetir com teto
  maior. Cada bloco repete uma página do anterior: sem isso o teste perdeu 2 de 36 itens.
- Arquivo acima de 18 MB vai inteiro pela Files API, como previsto. Dividir em páginas
  foi tentado e não serve (cada página separada sai do tamanho do arquivo).
- "Só volta ao Gemini o que o validador reprovar" = ata com itens sem fornecedor no
  documento nem em todos os itens, e documento com 30% ou mais das linhas com a conta
  errada; só o que foi lido com o pedido antigo, uma vez.
- A meta "atas sem fornecedor extraído: 17% → 5%" mede o fornecedor **do documento**, que
  na ata de vários fornecedores é vazio de propósito (o CNPJ vem em cada item). A medida
  que vale para o casamento é a de cima ("nem no documento nem nos itens").
- Os documentos de A com erro de item, pela conta do `GABARITO.md`, são 6 (não 9); com
  qualquer erro anotado, 13. O teste releu os 13.

## Fora desta fase

Trocar o `gemini-3.5-flash-lite` por outro modelo. Reextrair os 27.332 documentos já
lidos: o validador roda sobre o que está gravado; só volta ao Gemini o que ele reprovar.

## Riscos

- A conta do Gemini é pré-paga e tem teto mensal: a recuperação entra na fila normal, com
  o teto em `settings`.
- Juntar blocos de páginas pode duplicar a linha que cai na quebra; o validador de linha
  repetida cobre isso; o teste pequeno da entrega 7 olha a quebra e a conferência de
  documento longo da fase 8 mede.

## Pronto quando

- Consulta: nenhum documento com resposta cortada descartado.
- Consulta: todo item com conta que não fecha ou "não é item" tem `flags`.
- Teste pequeno da entrega 7 feito: três PDFs longos em blocos sem item repetido na
  quebra; no máximo 2 dos 9 documentos de A ainda com o erro anotado.
- Lista dos 40 PDFs longos sorteada e guardada para a fase 8.

## Fica para a conferência final (fase 8)

- Auditoria dos 40 PDFs longos (`A2`) e a taxa de documentos com erro de item (meta de 1
  em 20) e de itens faltando em documento longo (2%).
- Deixar no diário: onde está a lista dos 40, quais documentos foram recuperados em
  blocos e quais dos 48 de A foram reextraídos.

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
