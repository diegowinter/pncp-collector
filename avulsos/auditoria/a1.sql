select source, item_group, decision, count(*) n, sum(offers) offers from package_reviews group by 1,2,3 order by 1,2,3;
select predicted_model, count(*) from tmp_pred_before_20261205 group by 1;
select predicted_model, count(*) from itens where predicted_interest>=0.5 group by 1;
select status, reason, stage, count(*) from item_match_status group by 1,2,3 order by 4 desc;
select kind, stage, method, count(*) from item_matches group by 1,2,3 order by 4 desc;
select status, empty_reason, count(*), sum(item_count) from file_extractions group by 1,2 order by 3 desc;
select status, confidence, catalog_tipo, count(*), count(item_code) with_item from item_catalog_matches group by 1,2,3 order by 4 desc;
select stage, status, count(*) from item_match_requests group by 1,2
