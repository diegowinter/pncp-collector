-- Fase 3: olhar de perto as decisoes que viram rotulo de escopo. So leitura.

-- 1. textos mais comuns de quem decidiu "fora" e caiu em fora_escopo:outro (viatura)
select left(coalesce(d.item_kind, '') || ' | ' || coalesce(d.note, ''), 90) as texto, d.decided_by,
       count(distinct (p.compra_key, p.numero_item)) as itens
  from price_status p join description_decisions d using (description_key)
 where p.category = 'viatura' and d.scope_final = 'fora' and p.reason = 'fora_escopo:outro'
 group by 1, 2 order by 3 desc limit 45;

-- 2. idem, nao letal
select left(coalesce(d.item_kind, '') || ' | ' || coalesce(d.note, ''), 90) as texto, d.decided_by,
       count(distinct (p.compra_key, p.numero_item)) as itens
  from price_status p join description_decisions d using (description_key)
 where p.category = 'arma_nao_letal' and d.scope_final = 'fora'
 group by 1, 2 order by 3 desc limit 30;

-- 3. viatura: campo do PNCP diz servico e a decisao e dentro (amostra)
select left(i.descricao, 80) as descricao, i.unidade_medida, i.valor_unitario_estimado, i.item_categoria_nome,
       left(c.objeto, 70) as objeto
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
  join compras c on c.compra_key = i.compra_key
 where p.category = 'viatura' and d.scope_final = 'dentro' and i.material_ou_servico = 'S'
 order by md5(i.compra_key || i.numero_item::text) limit 25;

-- 4. item_categoria_nome contra a decisao (viatura)
select i.item_categoria_nome,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'dentro') as dentro,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'fora') as fora
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
 where p.category = 'viatura'
 group by 1 order by 2 + 3 desc;

-- 5. preco estimado contra a decisao (viatura), por faixa
select case when i.valor_unitario_estimado is null or i.valor_unitario_estimado <= 0 then '0 sem valor'
            when i.valor_unitario_estimado < 1000 then '1 ate 1 mil'
            when i.valor_unitario_estimado < 5000 then '2 1 a 5 mil'
            when i.valor_unitario_estimado < 20000 then '3 5 a 20 mil'
            when i.valor_unitario_estimado < 60000 then '4 20 a 60 mil'
            else '5 60 mil ou mais' end as faixa,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'dentro') as dentro,
       count(distinct (p.compra_key, p.numero_item)) filter (where d.scope_final = 'fora') as fora
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
 where p.category = 'viatura'
 group by 1 order by 1;

-- 6. as fontes das decisoes do pacote e o tamanho do teste (md5 terminando em 0, 1 ou 2)
select d.decided_by, right(md5(d.description_key), 1) in ('0', '1', '2') as teste, d.scope_final, count(*)
  from description_decisions d group by 1, 2, 3 order by 1, 2, 3
