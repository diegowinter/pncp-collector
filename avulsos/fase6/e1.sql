select decided_by, scope_final, code_confidence, count(*) from description_decisions group by 1,2,3 order by 1,2,3;
select category, codigo_atribuido_por, confianca_codigo, count(*) from export_rows group by 1,2,3 order by 1,2,3;
select codigo, count(*), round(sum(weight)) w from audit_verdicts where audit='B' group by 1 order by 2 desc;
select enriquecida, count(*), round(sum(weight)) w from audit_verdicts where audit='B' group by 1 order by 2 desc;
select count(*) total, count(distinct description_key) keys, count(*) filter (where codigo_catalogo is null) semcod, count(*) filter (where descricao_enriquecida is null or descricao_enriquecida='') semenr from export_rows;
select column_name, data_type from information_schema.columns where table_name='description_decisions' order by ordinal_position;
select column_name, data_type from information_schema.columns where table_name='catalog_items' order by ordinal_position;
select column_name, data_type from information_schema.columns where table_name='catalog_classes' order by ordinal_position;
select key, value from settings;
select date_trunc('day', started_at)::date d, round(sum(cost_usd)::numeric,2) from collection_runs where dataset like 'etapa:%' and started_at >= date_trunc('month', now()) group by 1 order by 1
