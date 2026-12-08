# Avulsos

## Resumo para o Diego

Aqui fica tudo o que foi feito uma vez só, para resolver algo pontual: testes de modelo,
rodadas em um recorte de compras, a montagem manual da entrega de 29/11 e a conferência de
05/12. Nada disto faz parte do sistema que roda todo dia. Está guardado como registro, para
consulta, e nada foi apagado. Você não precisa fazer nada com esta pasta.

## Detalhe (para o agente)

Regra da pasta (fase 0 do plano, `docs/plano_pipeline/fase-0-fundacao.md`): o que o
pipeline não chama mora aqui, **como estava**, sem reescrever. A pasta `scripts/` ficou vazia
na fase 1 (o `baixar_itens.py` virou a etapa `itens` e veio para cá). Script novo
descartável nasce aqui, nunca em `src/` nem em `scripts/`.

Os arquivos foram movidos sem edição. Consequências:

- Os textos de uso no topo de cada script ainda dizem `scripts/...` ou
  `data/export/pacote_dados/...`: troque pelo caminho novo ao rodar.
- Os scripts do pacote e da auditoria esperam os **dados** onde sempre estiveram
  (`data/`, fora do git, só no PC do Diego). Os que usam `Path(__file__).parent` procuram
  os dados ao lado do próprio arquivo: para rodar de novo, copie o script de volta para a
  pasta de dados indicada abaixo. Vários têm o caminho `c:\Users\diego\...` escrito.
- Nenhum tem teste. Antes de reaproveitar uma regra daqui, leve-a para `src/` como função
  pura com teste (é o que as fases 1 a 6 fazem com os remendos listados em
  `docs/plano_pipeline/MAPA_DO_CODIGO.md`, seção 4).

### `pilotos/` (vieram de `scripts/`)

| Arquivo | O que foi |
|---|---|
| `piloto_pdfs_baixar.py`, `piloto_pdfs_medir.py` | Piloto da leitura de PDFs: baixa uma amostra por tipo de documento e mede páginas e tamanho |
| `piloto_lote_gemini.py` | Piloto do modo de lote do Gemini: valida o formato, envia e confere um lote pequeno |
| `piloto_comparar_modelo.py` | Compara a extração de itens entre modelos do Gemini numa amostra |

### `fatias/` (vieram de `scripts/`)

| Arquivo | O que foi |
|---|---|
| `fatia_viatura_nao_letal.py` | Rodada de 28 e 29/11 só nas compras com viatura ou arma não letal: monta a lista de `compra_keys` e chama download, casamento, catálogo e export |
| `fatia_camera_corporal.py` | A mesma ideia para câmera corporal (2026-12-05): medir, baixar, casar |

Substituídas pela categoria ativa (tabela `categories`) quando a fase 1 fechar.

### `utilitarios/` (vieram de `scripts/`)

| Arquivo | O que foi |
|---|---|
| `copiar_banco.py` | Cópia do banco entre dois servidores (Railway → local, 2026-11-16) |
| `patch_ni_fornecedor.py` | Aplicava a migração do `ni_fornecedor` com `--dry-run`. Aponta para `docs/MIGRACAO_NI_FORNECEDOR.sql`, que hoje é `migrations/003_ni_fornecedor.sql` e é aplicada pelo `init-db` |
| `memprobe.py` | Roda a CLI com uma sonda de memória (medição da TV box de 1 GB; ver README, "Memória") |
| `baixar_itens.py` | Passo B (itens) para todas as compras, na ordem da triagem de capa. Substituído pela etapa `itens` do `atualizar` (fase 1), que baixa os itens de toda compra pendente. Veio de `scripts/` |

### `temporarios_openrouter/` (vieram de `src/pncp_collector/`, na fase 1)

| Arquivo | O que foi |
|---|---|
| `catalog_openrouter.py`, `openrouter.py` | Variante da classificação no catálogo pelo OpenRouter, de 28/11, quando o Gemini ficou sem crédito. Usam importação relativa (`from .openrouter`), então não rodam daqui: são registro. Só `fatias/fatia_viatura_nao_letal.py` os chamava |

### `fase1/` (plano do pipeline, fase 1)

| Arquivo | O que foi |
|---|---|
| `confere_entrega.py` | Compara `export_rows` com a entrega de 29/11, linha a linha, e grava `data/export/fase1/diferencas.csv` com o porquê de cada diferença. Só lê |

### `fase2/` (plano do pipeline, fase 2)

Medições que decidiram a coleta incremental. Todas só leem (API pública do PNCP e banco).

| Arquivo | O que foi |
|---|---|
| `ponto_de_partida.sql`, `volume.sql` | Até onde o banco ia, como estava o controle da varredura e os volumes (compras novas por dia, ritmo da busca de itens). Rodam com `auditoria/q.py` |
| `sonda_api.py` | Uma chamada por caminho da API: mostrou que existe busca por data de atualização para atas e contratos |
| `mede_atas.py` | A medição da entrega 2: três dias de amostra, busca por atualização contra uma varredura completa de um dia de vigência (atas) e contra a busca por publicação (contratos). Grava em `data/export/fase2/`; o resultado é `medicao_atas.json`. É a medição que a fase 8 repete em 30 dias |
| `confere_igual.py` | Confere, num dia antigo, que a capa que não mudou chega idêntica ao `raw` gravado |
| `plano_de_dias.py` | Mostra que dias a etapa `capas` buscaria agora |

### `fase3/` (plano do pipeline, fase 3)

O que serviu para montar e conferir o escopo. Só o `carrega_rotulos_escopo.py --gravar`
grava no banco (na tabela `scope_labels`); o resto só lê.

| Arquivo | O que foi |
|---|---|
| `ponto_de_partida.sql`, `olha_rotulos.sql`, `olha_correcoes.sql`, `andamento.sql` | Consultas do começo da fase: decisões por categoria, motivos do "fora", campo material/serviço e preço contra a decisão; e o andamento da previsão. Rodam com `auditoria/q.py` |
| `carrega_rotulos_escopo.py` | Das decisões gravadas (`price_status` + `description_decisions`) para `scope_labels`, um rótulo por item, com treino e teste separados. **Não dá para rodar de novo depois da primeira `publicar` com o escopo ligado** (o preço fora do escopo perde a ligação com a decisão) |
| `despeja_rotulos.py` | Grava `data/export/fase3/rotulos.jsonl` (os rótulos com os campos do item), para explorar sem ir ao banco |
| `explora_regras.py`, `lista_rotulos.py` | Medem uma regra candidata **só no treino**: em quantos itens bate e como os rótulos se repartem; listam as descrições de um rótulo |
| `treina_offline.py` | Ensaio do treino do modelo de escopo a partir do arquivo, sem gravar modelo; com `--erros`, lista as compras derrubadas e o que passou indevidamente no teste |
| `explora_objeto.py`, `passam_no_treino.py` | Medem **só no treino** regra candidata sobre o objeto da compra e o que ainda passa pelas regras sem ser o bem da categoria (de onde saiu a exclusão ampliada de viatura) |
| `amostra_conferencia.py`, `confere_respostas.py` | Conferência em lote por subagentes Sonnet (2026-12-07): sorteia itens de interesse de todas as categorias por estrato (excluído, regra do item, regra do objeto, modelo, passa), sem mostrar a decisão do sistema, e compara as respostas (`data/export/fase3/conferencia/`). `--banco` compara com o que está gravado hoje |
| `mede_orgao.py` | Mede se o órgão comprador separa o item de segurança do civil, nos itens conferidos (2026-12-07). Resultado: não separa; registrado no `ESTADO.md` |
| `amostra_classes.py`, `confere_classes.py` | Conferência das classes fora de viatura (2026-12-07): sorteia por categoria o que segue em frente e monta a tabela de quantos são a compra do bem da categoria, com os erros por tipo (`data/export/fase3/conferencia_classes/`). `--regras` é o piloto de regra nova: sorteia o que sairia e o que ficaria com as regras do disco (`conferencia_classes2/`) e simula o efeito nas respostas |
| `b_que_sairam.sql`, `depois.sql` | Linhas da auditoria B fora da publicação, com o motivo; como ficou o banco depois da aplicação |
| `simula.py` | Refaz em memória a previsão dos itens que têm preço e diz o que mudaria: gabarito humano, preços-alvo por destino, linhas publicadas e da auditoria B que sairiam, documentos de compra que sai do caminho. **É o que se roda antes de mudar regra de escopo ou de exclusão** |

### `pacote_2026-11-29/` (vieram de `data/export/pacote_dados/`)

A montagem manual do pacote entregue em 29/11, com subagentes Sonnet. O `carrega_decisoes.py` é da
fase 1 do plano: leva as decisões de `package_reviews` e a descrição enriquecida do passo 3
para a tabela `description_decisions` (pode rodar de novo). Os dados (lotes,
decisões em CSV, catálogos compactos, `descricoes.json`) continuam em
`data/export/pacote_dados/`; os catálogos compactos são reaproveitados na fase 6.

| Arquivos | O que foram |
|---|---|
| `prepara.py`, `retrabalho_prepara.py`, `compacta_catalogo.py` | Montam o material dos subagentes: descrições distintas da rodada e o catálogo das famílias. `prepara.py` descarta sem revisão o preço cuja classe é de serviço (5.267) |
| `lotes.py`, `passo1_lotes.py`, `passo2_lotes.py`, `p3_lotes.py`, `retrabalho_p2_lotes.py` | Cortam o trabalho em lotes por passo. `passo1_lotes.py` tem a regra de preço abaixo de R$ 5 mil e de unidade de locação (hoje em `categories/viatura.toml`, `[scope]`) |
| `decisoes.py`, `marcas.py`, `p3_completa.py`, `p3_faltantes.py` | Juntam as decisões dos subagentes |
| `monta_pacote.py`, `entrega.py` | Montam o XLSX e o CSV finais e gravam `package_reviews`; `monta_pacote.py` tem o filtro de preço (20 vezes a mediana da classe) e os nomes dos grupos |
| `confere_*.py`, `retrabalho_confere.py`, `mede_*.py`, `p3_mede.py`, `investiga_linha.py`, `busca_sem_codigo.py` | Conferências e medições feitas durante a rodada |

### `auditoria/` (vieram de `data/export/auditoria_2026-12-05/scripts/`)

O levantamento de `docs/PONTOS_DE_FALHA_2026-12-05.md`. Os dados (lotes, instruções,
vereditos `out_*.csv`, `*_keymap.pkl`, `scripts/rows.pkl`, `scripts/offers2.pkl`)
continuam em `data/export/auditoria_2026-12-05/`.

| Arquivos | O que foram |
|---|---|
| `build.py`, `build2.py`, `prep.py`, `prepA.py`, `p0.py` | Montaram as amostras A, B e C e os lotes dos subagentes |
| `tallyB.py`, `tally.py` | Somam os vereditos; `tallyB.py` tem a função `strat` (estratos da amostra B) |
| `an0.py` a `an9.py`, `a*.sql`, `show.py` | Medições de base inteira citadas no levantamento |
| `q.py` | Auxiliar de consulta, só leitura |
| `carrega_vereditos.py` | **Escrito na fase 0.** Leva os vereditos para a tabela `audit_verdicts` (B 817, A 48, C 40). Já rodou; é idempotente. Daqui em diante a fonte é o banco |
