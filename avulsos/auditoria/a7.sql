select left(raw::text, 1500) from file_extractions where status='ok' and item_count>3 limit 1;
select left(error, 90) e, count(*), max(attempts) from file_extractions where status='erro' group by 1 order by 2 desc limit 15;
select model, count(*), sum(cost_usd), max(output_tokens), count(*) filter (where output_tokens>=15000) big from file_extractions group by 1;
select a.tipo_documento_nome, e.documento_tipo, e.empty_reason, count(*) from file_extractions e join arquivos a using (documento_tipo, documento_id, sequencial_documento) where e.status='ok' group by 1,2,3 order by 4 desc limit 30;
select a.file_ext, a.download_status, count(*) from arquivos a where download_status is not null group by 1,2 order by 3 desc limit 20
