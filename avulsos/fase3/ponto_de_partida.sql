-- Fase 3, ponto de partida: o que existe para treinar e medir o escopo. So leitura.
-- uv run python avulsos/auditoria/q.py avulsos/fase3/ponto_de_partida.sql

-- 1. precos com decisao, por categoria, quem decidiu e dentro/fora
select p.category, d.decided_by, d.scope_final, count(*) as precos,
       count(distinct (p.compra_key, p.numero_item)) as itens
  from price_status p join description_decisions d using (description_key)
 group by 1, 2, 3 order by 1, 2, 3;

-- 2. motivo gravado no preco quando a decisao e fora
select p.category, p.reason, count(*) as precos, count(distinct (p.compra_key, p.numero_item)) as itens
  from price_status p join description_decisions d using (description_key)
 where d.scope_final = 'fora'
 group by 1, 2 order by 1, 3 desc;

-- 3. item com decisoes que discordam entre os precos dele
select count(*) as itens_com_decisao,
       count(*) filter (where n_dentro > 0 and n_fora > 0) as itens_mistos
  from (
    select p.compra_key, p.numero_item,
           count(*) filter (where d.scope_final = 'dentro') as n_dentro,
           count(*) filter (where d.scope_final = 'fora') as n_fora
      from price_status p join description_decisions d using (description_key)
     group by 1, 2
  ) t;

-- 4. campo material/servico do PNCP contra a decisao (por item)
select p.category, i.material_ou_servico, d.scope_final, count(distinct (p.compra_key, p.numero_item)) as itens
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
 group by 1, 2, 3 order by 1, 2, 3;

-- 5. unidades mais comuns contra a decisao, em viatura
select lower(trim(i.unidade_medida)) as unidade,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'dentro') as dentro,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'fora') as fora
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
 where p.category = 'viatura'
 group by 1 order by 2 + 3 desc limit 40;

-- 6. estado dos precos-alvo hoje
select category, status, count(*) from price_status group by 1, 2 order by 1, 2;

-- 7. itens de interesse por categoria prevista (o tamanho do que o escopo vai tocar)
select predicted_category, count(*) as itens,
       count(*) filter (where material_ou_servico = 'S') as campo_servico
  from itens
 where predicted_interest >= 0.5
 group by 1 order by 2 desc
