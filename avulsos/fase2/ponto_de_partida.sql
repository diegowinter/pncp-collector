-- Fase 2, ponto de partida: ate onde o banco vai e como esta o controle da varredura.
-- Rodar: uv run python avulsos/auditoria/q.py avulsos/fase2/ponto_de_partida.sql
select max(data_publicacao_pncp) as contratos_max_publicacao, count(*) as contratos from contratos;
select max(data_publicacao_pncp) as atas_max_publicacao, max(data_assinatura) as atas_max_assinatura,
       max(vigencia_fim) as atas_max_vigencia_fim, count(*) as atas from atas;
select dataset, reference, count(*) as dias, min(day) as primeiro, max(day) as ultimo, sum(records) as registros,
       min(finished_at)::date as comecou, max(finished_at)::date as terminou
  from collection_days group by 1, 2 order by 2, 1;
select dataset, reference, count(*) as dias_em_andamento, sum(pages_done) as paginas
  from collection_day_progress group by 1, 2 order by 2, 1;
select data_publicacao_pncp, count(*) from contratos
 where data_publicacao_pncp >= date '2026-09-10' group by 1 order by 1;
select count(*) as compras, count(*) filter (where items_status = 'pendente') as itens_pendentes,
       count(*) filter (where items_status = 'erro') as itens_erro from compras;
select count(distinct a.numero_controle_pncp_compra) as compras_de_ata_sem_linha
  from atas a left join compras c on c.compra_key = a.numero_controle_pncp_compra
 where a.numero_controle_pncp_compra is not null and c.compra_key is null;
select count(distinct k.numero_controle_pncp_compra) as compras_de_contrato_sem_linha
  from contratos k left join compras c on c.compra_key = k.numero_controle_pncp_compra
 where k.numero_controle_pncp_compra is not null and c.compra_key is null;
select count(*) filter (where data_atualizacao is not null) as atas_com_atualizacao,
       count(*) filter (where data_atualizacao_global is not null) as atas_com_atualizacao_global,
       max(data_atualizacao) as max_atualizacao, max(data_atualizacao_global) as max_atualizacao_global,
       max(data_inclusao) as max_inclusao
  from atas;
select id, dataset, started_at::timestamp(0), finished_at::timestamp(0), window_start, window_end
  from collection_runs where dataset in ('atas', 'contratos') order by id desc limit 12;
select key, value from settings order by 1
