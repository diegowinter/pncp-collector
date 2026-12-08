-- Fase 5: ponto de partida (so leitura).
select casamento, preco, count(*), round(sum(weight)) peso from audit_verdicts where audit='B' group by 1,2 order by 3 desc;

select x.match_method, count(*) publicadas, count(v.row_id) em_b,
       count(*) filter (where v.casamento = 'errado') errado,
       count(*) filter (where v.casamento = 'sem_base') sem_base,
       count(*) filter (where v.preco <> 'ok') preco_ruim
from export_rows x
left join audit_verdicts v on v.audit = 'B' and v.compra_key = x.compra_key
 and v.numero_item = x.numero_item and v.sequencial_resultado = x.sequencial_resultado
group by 1 order by 2 desc;

select status, reason, stage, count(*) from item_match_status group by 1,2,3 order by 4 desc;

select stage, status, reason, count(*) from price_status group by 1,2,3 order by 4 desc;

select details->>'veredito' v, stratum, count(*) from audit_verdicts where audit='C' group by 1,2 order by 1,2;

select status, count(*), round(sum(cost_usd)::numeric,4) custo, round(avg(cost_usd)::numeric,5) medio from item_match_requests group by 1;
