-- Fase 2: andamento da recuperacao do atraso (so leitura).
-- Rodar: uv run python avulsos/auditoria/q.py avulsos/fase2/andamento.sql
select dataset, count(*) as dias_buscados, min(day) as primeiro, max(day) as ultimo, sum(records) as capas_gravadas
  from collection_days where dataset in ('atas_alteradas', 'contratos_alterados') group by 1 order by 1;
select dataset, count(*) as dias_em_andamento, sum(pages_done) as paginas_feitas, sum(total_pages) as paginas
  from collection_day_progress where dataset in ('atas_alteradas', 'contratos_alterados') group by 1 order by 1;
select 'atas' as tabela, count(*) as capas_novas_ou_alteradas,
       count(*) filter (where collected_at >= current_date) as novas,
       count(*) filter (where cancelado or data_cancelamento is not null) as canceladas,
       max(data_atualizacao_global) as atualizacao_ate
  from atas where capa_changed_at is not null
 union all
select 'contratos', count(*), count(*) filter (where collected_at >= current_date), 0, max(data_atualizacao_global)
  from contratos where capa_changed_at is not null;
select max(data_publicacao_pncp) as contratos_publicacao_ate from contratos;
select items_status, count(*) from compras group by 1 order by 1;
select count(*) as compras_novas_hoje from compras where collected_at >= current_date;
select id, dataset, started_at::timestamp(0) as comecou, finished_at::timestamp(0) as terminou,
       stats->>'processed' as feito, stats->>'failed' as falhou, stats->>'stopped' as parou,
       stats->'details'->>'calls' as chamadas, stats->>'calls' as chamadas_conjunto,
       stats->>'new' as novas, stats->>'changed' as alteradas, stats->>'unchanged' as iguais,
       stats->>'compras_reopened' as compras_reabertas
  from collection_runs where id > 293 order by id
