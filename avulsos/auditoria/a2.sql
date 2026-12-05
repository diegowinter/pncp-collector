select documento_tipo, documento_id, sequencial_documento, supplier_ni, global_value, item_count, items from file_extractions where item_count between 2 and 4 and status='ok' limit 3;
select jsonb_object_keys(e) k, count(*) from (select jsonb_array_elements(items) e from file_extractions where status='ok' and item_count>0 limit 20000) t group by 1 order by 2 desc
