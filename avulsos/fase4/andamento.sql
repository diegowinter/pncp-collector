-- Fase 4: andamento do envio e da volta dos lotes (so leitura).
select status, checks->>'route' caminho, count(*) n, max(updated_at) ultimo
from file_extractions
where updated_at > now() - interval '36 hours' and (status = 'enviado' or checks ? 'route')
group by 1, 2 order by 1, 2;

select batch_name, count(*) arquivos, min(updated_at) enviado_em
from file_extractions where status = 'enviado' group by 1 order by 3;

select id, dataset, started_at, finished_at, stats->>'cost_usd' usd, left(stats::text, 300) stats
from collection_runs where started_at > now() - interval '36 hours' order by id desc limit 8;
