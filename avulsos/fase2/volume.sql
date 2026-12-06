-- Fase 2: volumes que decidem o desenho (quantas compras reabrir, ritmo da busca de itens).
select count(*) filter (where cancelado) as atas_canceladas, count(*) filter (where data_cancelamento is not null) as com_data
  from atas;
select count(distinct compra_key) as compras_com_item_de_interesse
  from itens where predicted_interest >= 0.5;
select count(*) as itens, count(*) filter (where predicted_model is null) as sem_previsao,
       count(distinct predicted_model) as modelos from itens;
select date_trunc('day', items_fetched_at)::date as dia, count(*) as compras,
       round(extract(epoch from max(items_fetched_at) - min(items_fetched_at)) / 3600.0, 1) as horas
  from compras where items_fetched_at is not null group by 1 order by 2 desc limit 8;
-- compras novas por dia de publicacao de contrato (quantas o dia traz que nenhum dia anterior trouxe)
select first_day, count(*) as compras_novas from (
    select numero_controle_pncp_compra, min(data_publicacao_pncp) as first_day
      from contratos where numero_controle_pncp_compra is not null group by 1) x
 where first_day >= date '2026-09-14' group by 1 order by 1;
select id, dataset, started_at::timestamp(0), finished_at::timestamp(0), stats->>'processed' as processed,
       stats->'details'->>'calls' as calls
  from collection_runs where dataset in ('etapa:itens', 'etapa:classificar', 'etapa:precos', 'etapa:capas') order by id desc limit 10
