# pncp-collector

Pesquisa de preços de itens de segurança pública (PLASEG) a partir de atas e contratos do
PNCP. O projeto é do Diego Winter. Este arquivo é lido no começo de toda sessão.

## 1. Como falar com o Diego (vale antes de tudo)

O Diego cuida de muitos projetos. Texto longo ou técnico custa caro para ele. A regra é
**duas camadas**: uma versão curta e simples para ele, e a versão completa para o agente.
A versão completa não deixa de existir; ela só não vai para a frente do Diego.

**Na conversa (toda resposta ao Diego):**

- Em português, frases curtas, palavras do dia a dia. Sem nome de arquivo, função, tabela
  ou coluna, a não ser que ele pergunte.
- Comece pelo resultado. No máximo cerca de 10 linhas, neste molde:
  - **Feito:** o que mudou, em uma ou duas frases.
  - **Funcionou?** sim, não ou em parte, com no máximo três números (antes → depois).
  - **Preciso de você:** só se houver decisão dele. Senão, omita.
  - **Próximo passo:** uma linha.
- O detalhe não vai na conversa: vai para o arquivo certo (seção 2 do `ESTADO.md`, o
  arquivo da fase, um documento em `docs/`). Na conversa, diga só que está guardado.
- Se ele pedir detalhe, dê. Se ele não entender, recapitule do zero, sem jargão.

**Quando precisar de uma decisão dele:**

- Uma pergunta por vez, que se responda com "sim", "não" ou uma letra.
- Diga a sua recomendação e o que acontece em cada resposta, em uma linha cada.
- Diga o que você fará se ele não responder (o padrão seguro) e siga com o que não depende
  da resposta.

**Em todo documento que você escrever ou alterar** (`docs/`, plano, relatórios):

- Comece com um bloco `## Resumo para o Diego`: até 8 linhas, linguagem simples, o que o
  documento diz e o que ele precisa fazer, se algo.
- Depois, `## Detalhe (para o agente)`: aqui vale a linguagem técnica, completa e precisa.
  É a memória de trabalho das sessões; não simplifique nem corte esta parte.
- Ao alterar o detalhe, confira se o resumo continua verdadeiro.

**Palavras:** prefira "preço que saiu sem explicação" a "descarte silencioso"; "conferir"
a "validar"; "lista de conferência" a "gabarito" (na conversa); "etapa" a "stage". Escolha
um nome para cada coisa e mantenha.

Mensagens de commit, comentários de código e nomes seguem as convenções técnicas da seção
5, não esta regra.

## 2. Onde estamos

O trabalho segue o plano em `docs/plano_pipeline/`. Ordem de leitura numa sessão nova:

1. `docs/plano_pipeline/ESTADO.md`: fase atual, o que já foi feito, decisões do Diego.
2. O arquivo da fase atual (`fase-N-*.md`): começar pela seção "Para começar".
3. `docs/plano_pipeline/CONTRATOS.md`: nomes de tabelas, colunas, estados e o formato do
   arquivo de categoria. Não invente nome novo sem registrar lá.
4. `docs/plano_pipeline/MAPA_DO_CODIGO.md`: onde cada coisa mora.
5. `docs/plano_pipeline/GABARITO.md`: como cada meta é medida.

Uma sessão cuida de **uma fase**. Não adiante trabalho de fase seguinte. Ao terminar,
siga a seção "Para encerrar" do arquivo da fase.

`docs/CONTINUAR_AQUI.md`, `docs/OBSTACULOS_CICLO_2026-11-29.md` e
`docs/PONTOS_DE_FALHA_2026-12-05.md` são histórico e medições: consulte, não atualize.

## 3. Como rodar

```
uv sync
uv run pytest                      # sem rede e sem banco
uv run pncp-collector status       # precisa do banco
```

- Windows. Use `PYTHONUTF8=1` se o console reclamar de codificação.
- Banco: PostgreSQL 16 local, porta 5433, banco `pncp` (o 15 na 5432 é de outros
  projetos). A URL está no `.env` (`PNCP_DATABASE_URL`).
- O `.env` tem chaves pagas. Nunca imprima, copie para arquivo ou envie o conteúdo dele.
- Não há pandas no ambiente. Scripts de medição: Python puro + SQL.
- Script longo: grave num arquivo e rode; não use heredoc com `python -` (já travou).
- `data/` e `models/` estão fora do git.

## 4. Regras já decididas (não rediscutir sem o Diego pedir)

- O item decide, não a capa da compra. Nada marcado `fora_por_ora` é descartado.
- O Jev (endpoint de decisões) serve para gerar rótulo de treino. A operação diária roda
  no classificador local. Exceção aceita: ler PDF com o Gemini. A segunda exceção (modelo
  pago novo para escolher o código do catálogo) foi medida e recusada em 2026-12-08: o
  código errado cai para o genérico do tipo por regra. A etapa automática que já existia
  (classe do catálogo para descrição nova) continua.
- Preço só entra na entrega se estiver ligado a um documento com arquivo no PNCP.
- No casamento, mesmo fornecedor e mesmo preço não bastam: precisa de mais um sinal do item.
- Categoria com poucas dezenas de exemplos é decidida por regra de texto, não pelo modelo.
- Subagente = subagente do Claude Code com Sonnet, não chamada de API. Piloto antes de
  espalhar. O catálogo compacto vai na frente do subagente, e ele precisa ser instruído a
  ler o arquivo em partes.
- Contrato derivado de ata: hoje é só marcado; descartar ou não é decisão em aberto.

## 5. Convenções

- Colunas e variáveis nossas em inglês. Campos do PNCP em snake_case do nome original.
  **Valores** de classificação e de estado em português (`viatura`, `retido`).
- Regras de negócio em funções puras (`*_rules.py`), sem rede e sem banco, com teste.
- Toda etapa é retomável: olha o banco, faz o que falta, pode ser interrompida.
- Commits: `<tipo>(<escopo>): <resumo imperativo minúsculo>`, em português, **sem linha
  de coautoria**. Só commit quando o Diego pedir ou quando a seção "Para encerrar" da fase
  mandar; nunca push sem ele pedir.

## 6. Cuidados

- **Custo.** Antes de qualquer chamada paga (Gemini, OpenRouter), estime o gasto e diga ao
  Diego em uma linha. A conta do Gemini é pré-paga e tem teto mensal.
- **Banco.** Leitura à vontade. Antes de apagar, recriar tabela ou reescrever coluna em
  massa, diga o que vai mudar e espere o sim. Previsão do banco inteiro leva cerca de 1 h.
- **Outra sessão.** Pode haver outra sessão do Claude rodando no mesmo banco. Antes de
  rodar algo que reescreve `itens.predicted_*` ou mexe em `item_rules.py`, pergunte.
- **PDF.** A leitura paginada de PDF só funciona com o poppler instalado (fase 0).
- Planos e documentos não levam data de entrega nem estimativa de tempo de implementação
  (quem implementa são agentes). Tempo de máquina medido e custo em dólar podem aparecer.
- Não crie documento novo fora do que o plano pede. O que for descartável vai para
  `avulsos/`, nunca para `src/` nem `scripts/`.
