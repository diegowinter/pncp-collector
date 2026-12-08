-- linhas de PDF ligadas como unica a mais de um preco: de que etapas e metodos vem
with d as (
  select documento_tipo, documento_id, sequencial_documento, extracted_index, count(*) n,
         count(distinct numero_item) itens, string_agg(distinct stage, ',') stages,
         string_agg(distinct method, ' | ') methods
    from item_matches where kind = 'unico' and extracted_index is not null
   group by 1,2,3,4 having count(*) > 1)
select stages, itens > 1 as itens_diferentes, count(*) linhas, sum(n) ligacoes from d group by 1,2 order by 3 desc;

with d as (
  select documento_tipo, documento_id, sequencial_documento, extracted_index, count(*) n,
         count(distinct numero_item) itens, string_agg(distinct method, ' | ') methods
    from item_matches where kind = 'unico' and extracted_index is not null
   group by 1,2,3,4 having count(distinct numero_item) > 1)
select methods, count(*) from d group by 1 order by 2 desc limit 25;

-- quantos documentos por preco (ligacao unica)
select n_docs, count(*) from (select compra_key, numero_item, sequencial_resultado, count(distinct documento_id) n_docs
  from item_matches where kind='unico' group by 1,2,3) t group by 1 order by 1 desc limit 8;

select is_valid, is_winner, count(*) from itens_resultados group by 1,2;

select count(*) publicadas_nao_vencedor from export_rows x join itens_resultados r using (compra_key, numero_item, sequencial_resultado) where not r.is_winner;
