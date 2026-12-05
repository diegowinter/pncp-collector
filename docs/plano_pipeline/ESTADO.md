# Estado do plano

Atualizado ao fim de cada sessão. A parte 1 é para o Diego ler em um minuto. A parte 2 é
a memória técnica das sessões.

## 1. Painel do Diego

**Hoje:** fase 0 pronta (2026-12-05). A casa está arrumada: tudo guardado no git, o que foi
pontual separado numa pasta própria, cada categoria definida num arquivo só e as
conferências de 05/12 guardadas no banco. Nenhum resultado mudou e não houve custo.
**Próximo passo:** fase 1 (um comando roda tudo), numa sessão nova.

| Fase | O que entrega | Situação |
|---|---|---|
| 0 | Casa arrumada | pronta |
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
| 2026-12-05 | A rodada da câmera corporal terminou: fase 0 liberada, e os arquivos dela foram para o git |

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
