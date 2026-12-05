# Fase 4: extração dos PDFs

## Resumo para o Diego

A leitura dos PDFs é boa em documento simples, mas erra em tabela complicada e joga fora
os documentos mais longos. Esta fase põe uma conferência automática em cada linha lida e
recupera os documentos perdidos. Custo: alguns dólares de Gemini
para reler o que foi perdido; eu aviso o valor antes de gastar.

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
7. **Conferência de documento longo.** Com a leitura paginada funcionando (fase 0), repetir
   a auditoria em 40 PDFs de mais de 10 páginas e somar ao gabarito.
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
| Documentos com erro de item na conferência (48 curtos + 40 longos) | 9 de 48 | no máximo 1 em 20 |
| Itens faltando em documento longo | não medido | no máximo 2% |
| Custo por arquivo | US$ 0,0018 | não sobe mais de 20% |

## Fora desta fase

Trocar o `gemini-3.5-flash-lite` por outro modelo. Reextrair os 27.332 documentos já
lidos: o validador roda sobre o que está gravado; só volta ao Gemini o que ele reprovar.

## Riscos

- A conta do Gemini é pré-paga e tem teto mensal: a recuperação entra na fila normal, com
  o teto em `settings`.
- Juntar blocos de páginas pode duplicar a linha que cai na quebra; o validador de linha
  repetida cobre isso, e a conferência de documento longo mede.

## Pronto quando

- Consulta: nenhum documento com resposta cortada descartado.
- Consulta: todo item com conta que não fecha ou "não é item" tem `flags`.
- Conferência de 40 PDFs longos feita e carregada em `audit_verdicts` (audit `A2`).
- `medir`: documentos com erro de item em no máximo 1 a cada 20.

## Para encerrar (agente)

1. Rodar os testes e as medições das metas; anotar antes → depois.
2. Corrigir `CONTRATOS.md` e `MAPA_DO_CODIGO.md` no que o código passou a fazer diferente.
3. `ESTADO.md`: mudar a situação da fase no painel, acrescentar a entrada no diário
   técnico (molde lá) e atualizar "Preciso de você" se surgiu decisão.
4. Commit com as entregas da fase (convenção em `CLAUDE.md`; sem push).
5. Mensagem final ao Diego no molde curto de `CLAUDE.md`: feito, funcionou, preciso de
   você, próximo passo.
