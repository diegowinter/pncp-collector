-- ligacoes por etapa
select stage, kind, count(*), count(distinct compra_key) compras from item_matches group by 1,2 order by 1,2;
-- compras com ligacao do modelo sem resposta guardada
select count(distinct m.compra_key) from item_matches m
 where m.stage = 'llm_texto' and not exists (select 1 from item_match_requests q where q.compra_key = m.compra_key and q.raw is not null);
-- ligacoes de regra cujo preco nao e mais valido/de interesse
select count(*), count(distinct m.compra_key) from item_matches m
 where not exists (select 1 from itens_resultados r where r.compra_key = m.compra_key and r.numero_item = m.numero_item
                    and r.sequencial_resultado = m.sequencial_resultado and r.is_valid);
