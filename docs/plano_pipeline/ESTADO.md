# Estado do plano

Atualizado ao fim de cada sessão. A parte 1 é para o Diego ler em um minuto. A parte 2 é
a memória técnica das sessões.

## 1. Painel do Diego

**Hoje:** plano e documentação de apoio escritos (2026-12-05). Nenhuma fase começou.
**Próximo passo:** fase 0, depois que a rodada da câmera corporal da outra sessão terminar.

| Fase | O que entrega | Situação |
|---|---|---|
| 0 | Casa arrumada | não começou |
| 1 | Um comando roda tudo, do começo à tabela final | não começou |
| 2 | Baixa só o que é novo no PNCP | não começou |
| 3 | Para de confundir compra com seguro, locação e peça | não começou |
| 4 | Leitura dos PDFs conferida | não começou |
| 5 | Ligação com o documento e preço conferidos | não começou |
| 6 | Código do catálogo e descrição sem trabalho manual | não começou |
| 7 | Categoria nova por comando | não começou |
| 8 | Roda sozinho todo dia | não começou |

Situações possíveis: não começou, em andamento, pronta, pronta com ressalva (dizer qual).

### Preciso de você

Responda com o número e a letra (exemplo: "1a, 2a"). Enquanto não houver resposta, vale a
opção marcada como padrão.

1. **Posso usar um modelo pago, na rotina, para escolher o código do catálogo?**
   a) Sim (recomendo: paga uma vez por descrição, custo medido antes). b) Não: o código
   fica o da etapa atual, com aviso de confiança baixa. *Padrão: decide-se na fase 6.*
2. **Preço ligado a um contrato que não descreve o item (882 linhas hoje): entrego?**
   a) Não entrego, guardo com o motivo (recomendo). b) Entrego com aviso. *Padrão: a.*
3. **Quem valida a lista de tipos para comparar preço (sedan, picape, van...)?**
   a) Você. b) Prof. Pedro. Eu proponho a lista na fase 6. *Padrão: a.*
4. **Contrato derivado de ata: descartar ou só marcar?**
   Pendência antiga. *Padrão: só marcar, como hoje.*

### Decisões já tomadas

| Data | Decisão |
|---|---|
| 2026-12-05 | Fazer o plano em fases, um arquivo por fase, com documentação para cada fase rodar numa sessão separada |
| 2026-12-05 | Plano sem datas nem estimativa de tempo de implementação: quem implementa são agentes |
| 2026-12-05 | Comunicação em duas camadas: versão simples para o Diego, versão completa para o agente |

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
