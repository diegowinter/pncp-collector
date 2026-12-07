-- Fase 3: linhas da auditoria B que nao estao mais publicadas, com o motivo. So leitura.
-- uv run python avulsos/auditoria/q.py avulsos/fase3/b_que_sairam.sql
select v.row_id, v.compra_key, v.numero_item, v.sequencial_resultado,
       v.escopo, v.casamento, v.preco, p.status, p.stage, p.reason,
       i.predicted_category, i.predicted_scope, i.scope_source,
       left(i.descricao, 70) as descricao
  from audit_verdicts v
  left join export_rows e
    on e.compra_key = v.compra_key and e.numero_item = v.numero_item
   and e.sequencial_resultado = v.sequencial_resultado
  left join price_status p
    on p.compra_key = v.compra_key and p.numero_item = v.numero_item
   and p.sequencial_resultado = v.sequencial_resultado
  left join itens i on i.compra_key = v.compra_key and i.numero_item = v.numero_item
 where v.audit = 'B' and e.compra_key is null
 order by v.escopo, p.reason
