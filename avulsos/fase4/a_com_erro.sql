-- Fase 4: os documentos da auditoria A com erro de item, e os erros anotados (so leitura).
select v.row_id, v.documento_tipo, v.documento_id, v.sequencial_documento,
       v.details->>'tipo_real' tipo_real, v.details->>'paginas' pag,
       v.details->>'itens_extraidos' extr, v.details->>'faltando' falt, v.details->>'inventados' inv,
       v.details->>'erros_valor' ev, v.details->>'erros_qtd' eq, v.details->>'erros_desc' ed,
       v.details->>'erros_numero' en, v.details->>'fornecedor' forn, jsonb_array_length(coalesce(v.details->'itens', '[]')) anot,
       e.status, e.item_count, e.attempts, e.checks->>'reread' reler
from audit_verdicts v
left join file_extractions e using (documento_tipo, documento_id, sequencial_documento)
where v.audit = 'A'
  and coalesce((v.details->>'faltando')::int, 0) + coalesce((v.details->>'inventados')::int, 0)
    + coalesce((v.details->>'erros_valor')::int, 0) + coalesce((v.details->>'erros_qtd')::int, 0) > 0
order by v.row_id;

select v.row_id, i.value
from audit_verdicts v, jsonb_array_elements(v.details->'itens') i
where v.audit = 'A'
  and coalesce((v.details->>'faltando')::int, 0) + coalesce((v.details->>'inventados')::int, 0)
    + coalesce((v.details->>'erros_valor')::int, 0) + coalesce((v.details->>'erros_qtd')::int, 0) > 0
order by v.row_id limit 40;

select count(*) a_total, count(*) filter (where v.details->>'fornecedor' is not null) com_obs_forn,
       count(distinct v.details->>'fornecedor') valores
from audit_verdicts v where v.audit = 'A';
select v.details->>'fornecedor' fornecedor, count(*) from audit_verdicts v where v.audit = 'A' group by 1 order by 2 desc limit 12;
