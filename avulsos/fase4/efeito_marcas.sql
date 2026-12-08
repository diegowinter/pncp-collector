-- Fase 4: o que as marcas do conferidor mudam no casamento ja gravado (so leitura).
-- Ligacoes que apontam para uma linha que o casamento passa a pular.
with ignorada as (
    select e.documento_tipo, e.documento_id, e.sequencial_documento, l.key::int idx, l.value flags
    from file_extractions e, jsonb_each(e.checks->'lines') l
    where e.status = 'ok' and (l.value ? 'nao_e_item' or l.value ? 'repetida')
)
select case when i.flags ? 'nao_e_item' then 'nao_e_item' else 'repetida' end marca, m.kind, count(*) ligacoes,
       count(distinct (m.compra_key, m.numero_item, m.sequencial_resultado)) precos
from item_matches m join ignorada i
  on i.documento_tipo = m.documento_tipo and i.documento_id = m.documento_id
 and i.sequencial_documento = m.sequencial_documento and i.idx = m.extracted_index
group by 1, 2 order by 1, 2;

-- Linhas publicadas que usam uma linha marcada, e o que a auditoria B disse delas.
with ignorada as (
    select e.documento_tipo, e.documento_id, e.sequencial_documento, l.key::int idx, l.value flags
    from file_extractions e, jsonb_each(e.checks->'lines') l
    where e.status = 'ok' and (l.value ? 'nao_e_item' or l.value ? 'repetida')
)
select case when i.flags ? 'nao_e_item' then 'nao_e_item' else 'repetida' end marca,
       count(*) publicadas, count(v.row_id) em_b,
       count(*) filter (where v.linha <> 'ok') b_linha_apontada,
       count(*) filter (where v.escopo = 'ok' and v.casamento = 'ok' and v.preco = 'ok') b_essencial_ok
from export_rows x join ignorada i
  on i.documento_tipo = x.documento_tipo and i.documento_id = x.documento_id
 and i.sequencial_documento = x.sequencial_documento and i.idx = x.extracted_index
left join audit_verdicts v on v.audit = 'B' and v.compra_key = x.compra_key
 and v.numero_item = x.numero_item and v.sequencial_resultado = x.sequencial_resultado
group by 1;

-- Linhas publicadas com outras marcas (so aviso; o casamento nao muda).
select f.flag, count(*) publicadas
from export_rows x
join file_extractions e on e.documento_tipo = x.documento_tipo and e.documento_id = x.documento_id
 and e.sequencial_documento = x.sequencial_documento
cross join lateral jsonb_array_elements_text(e.checks->'lines'->(x.extracted_index::text)) f(flag)
where x.extracted_index is not null
group by 1 order by 2 desc;
