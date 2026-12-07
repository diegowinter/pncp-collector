-- Fase 3, depois da aplicacao: como ficou o banco. So leitura.
-- uv run python avulsos/auditoria/q.py avulsos/fase3/depois.sql

-- 1. escopo gravado nos itens de interesse, por categoria ativa
select predicted_category, predicted_scope, split_part(scope_source, ':', 1) as fonte, count(*) as itens
  from itens
 where predicted_interest >= 0.5
   and predicted_category in ('viatura', 'arma_nao_letal', 'camera_corporal')
 group by 1, 2, 3 order by 1, 4 desc;

-- 2. escopo no banco inteiro (itens de interesse de todas as categorias)
select predicted_scope, count(*) as itens
  from itens where predicted_interest >= 0.5 group by 1 order by 2 desc;

-- 3. estado dos precos-alvo
select category, status, stage, reason, count(*) as precos
  from price_status group by 1, 2, 3, 4 order by 1, 5 desc;

-- 4. modelo gravado
select predicted_model, count(*) from itens group by 1 order by 2 desc limit 5;

-- 5. colunas da tabela de vereditos (para achar as linhas de B que sairam)
select column_name from information_schema.columns where table_name = 'audit_verdicts' order by ordinal_position
