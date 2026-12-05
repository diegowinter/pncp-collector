with r as (select distinct compra_key, numero_item from itens_resultados where is_valid),
x as (select i.compra_key, i.numero_item, i.descricao, coalesce(t.predicted_category,i.predicted_category) cat,
   exists(select 1 from item_match_status s where s.compra_key=i.compra_key and s.numero_item=i.numero_item) na_fatia
  from r join itens i using (compra_key, numero_item) left join tmp_pred_before_20261205 t using (compra_key, numero_item)
  where i.descricao ~* '(espargidor|pimenta|granada|elast[oô]mero|lacrimog|tonfa|cassetete|bast[aã]o (retr|anti|polic)|menos letal|n[aã]o letal|impacto controlado|40 ?mm|muni[cç][aã]o qu[ií]mica|fum[ií]gen|luz e som)')
select cat, na_fatia, count(*) from x group by 1,2 order by 3 desc;
with r as (select distinct compra_key, numero_item from itens_resultados where is_valid)
select coalesce(t.predicted_category,i.predicted_category) cat, left(regexp_replace(i.descricao,'\s+',' ','g'),130) d
  from r join itens i using (compra_key, numero_item) left join tmp_pred_before_20261205 t using (compra_key, numero_item)
  where i.descricao ~* '(espargidor|granada|elast[oô]mero|lacrimog|menos letal|n[aã]o letal|impacto controlado|muni[cç][aã]o qu[ií]mica)'
  and not exists(select 1 from item_match_status s where s.compra_key=i.compra_key and s.numero_item=i.numero_item) order by md5(i.descricao) limit 40
