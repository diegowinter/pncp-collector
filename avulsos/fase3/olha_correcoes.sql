-- Fase 3: as correcoes pontuais da entrega 4. So leitura.

-- 1. classes de servico do catalogo que derrubaram preco em viatura: as que parecem compra
select left(d.note, 80) as nota, count(*) as precos,
       count(*) filter (where i.valor_unitario_estimado >= 60000) as estimado_60mil_ou_mais,
       count(*) filter (where i.material_ou_servico = 'M') as campo_material
  from price_status p
  join description_decisions d using (description_key)
  join itens i on i.compra_key = p.compra_key and i.numero_item = p.numero_item
 where d.decided_by = 'catalogo_automatico' and d.scope_final = 'fora' and d.catalog_tipo = 'servico'
 group by 1 order by 3 desc, 2 desc limit 25;

-- 2. linhas publicadas com preco homologado abaixo do piso de viatura
select count(*) filter (where valor_homologado < 5000) as abaixo_5mil,
       count(*) filter (where valor_homologado < 10000) as abaixo_10mil, count(*) as total
  from export_rows where category = 'viatura';

-- 3. lancador 40 mm e projetil nao letal: onde o classificador os poe hoje
select predicted_category, predicted_interest >= 0.5 as interesse, count(*)
  from itens
 where descricao ~* 'lan[cç]ador' and descricao ~* '40 ?mm'
 group by 1, 2 order by 3 desc;

select predicted_category, predicted_interest >= 0.5 as interesse, count(*)
  from itens
 where descricao ~* 'proj[eé]t(il|eis)' and descricao ~* 'n[aã]o[ -]?leta|borracha|elast[oô]mero'
 group by 1, 2 order by 3 desc
