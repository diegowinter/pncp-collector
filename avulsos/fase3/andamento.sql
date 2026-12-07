-- Fase 3: andamento da previsao com escopo (itens ja regravados). So leitura.
select count(*) as com_escopo, now()::time(0) as hora from itens where predicted_scope is not null
