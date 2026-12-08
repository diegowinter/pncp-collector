-- Fase 4: a fila de recuperacao, por tipo de problema (so leitura).
select case when e.error like '%limite do envio inline%' then 'grande'
            when e.error like '%MAX_TOKENS%' then 'cortada'
            when e.error ilike '%recitation%' then 'bloqueada'
            when e.error like '%invalid argument%' then 'argumento'
            else left(e.error, 60) end problema,
       e.attempts, count(*) n, round(avg(e.input_tokens)) ent, round(avg(e.output_tokens)) sai,
       round(sum(e.cost_usd)::numeric, 2) usd, round(avg(a.size_bytes) / 1048576.0, 1) mb
from file_extractions e join arquivos a using (documento_tipo, documento_id, sequencial_documento)
where e.status = 'erro' group by 1, 2 order by 1, 2;

select documento_tipo, count(*) n from file_extractions
where status = 'erro' and error like '%MAX_TOKENS%' group by 1;
