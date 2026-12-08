-- Fase 4: o que esta na fila de recuperacao (so leitura).
select batch_name, count(*) n, min(updated_at) desde, max(attempts) tent
from file_extractions where status = 'enviado' group by 1 order by 3;

select e.status, coalesce(e.raw->'candidates'->0->>'finishReason', e.raw->>'status') fin, count(*) n,
       round(avg(e.input_tokens)) ent, round(avg(e.output_tokens)) sai, round(sum(e.cost_usd)::numeric, 2) usd
from file_extractions e group by 1, 2 order by 3 desc;

select width_bucket(a.size_bytes / 1048576.0, 0, 100, 10) faixa_10mb, count(*) n, round(max(a.size_bytes) / 1048576.0) maior_mb
from arquivos a join file_extractions e using (documento_tipo, documento_id, sequencial_documento)
where e.error like '%limite do envio inline%' group by 1 order by 1;

select count(*) atas_ok,
       count(*) filter (where supplier_ni is null) sem_forn_doc,
       count(*) filter (where supplier_ni is null and item_count > 0
                        and not exists (select 1 from jsonb_array_elements(items) it where it->>'forn' is not null)) sem_nenhum,
       count(*) filter (where supplier_ni is null and item_count > 0
                        and exists (select 1 from jsonb_array_elements(items) it where it->>'forn' is null)) algum_item_sem,
       count(*) filter (where supplier_ni is null and item_count = 0) sem_itens
from file_extractions where documento_tipo = 'ata' and status = 'ok';

select count(*) contratos_ok, count(*) filter (where supplier_ni is null) sem_forn_doc,
       count(*) filter (where supplier_ni is null and item_count > 0) com_itens
from file_extractions where documento_tipo = 'contrato' and status = 'ok';

select a.tipo_documento_nome, count(*) n
from arquivos a join file_extractions e using (documento_tipo, documento_id, sequencial_documento)
group by 1 order by 2 desc;
