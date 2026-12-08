-- Fase 4: ponto de partida da extracao (so leitura). Rodar com avulsos/auditoria/q.py.
select documento_tipo, status, count(*) n, sum(cost_usd) usd
from file_extractions group by 1, 2 order by 1, 2;

select status, attempts, count(*) n from file_extractions group by 1, 2 order by 1, 2;

select left(regexp_replace(error, '[0-9]+', 'N', 'g'), 110) erro, count(*) n
from file_extractions where status = 'erro' group by 1 order by 2 desc limit 40;

select empty_reason, count(*) n from file_extractions where status = 'ok' and item_count = 0 group by 1;

select a.download_status, a.file_ext, count(*) n
from arquivos a where a.download_status is not null group by 1, 2 order by 3 desc limit 30;

select model, count(*) n, round(avg(cost_usd)::numeric, 5) media, round(sum(cost_usd)::numeric, 2) total
from file_extractions where cost_usd is not null group by 1;
