import sys, re, json, csv, pickle
from pathlib import Path
import psycopg
sys.path.insert(0, r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export\pacote_dados")
S = Path(sys.argv[1])
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
def q(sql): 
    cur = con.execute(sql); cols=[d.name for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
offers = q("""select s.compra_key, s.numero_item, s.sequencial_resultado seq, s.status, s.reason, s.stage, s.match_count,
  i.descricao, i.unidade_medida un, i.quantidade qtd_item, i.valor_unitario_estimado est, i.material_ou_servico ms,
  coalesce(t.predicted_category, i.predicted_category) cat, coalesce(t.predicted_interest, i.predicted_interest) interest,
  i.predicted_confidence conf, r.ni_fornecedor forn, r.nome_razao_social_fornecedor forn_nome, r.quantidade_homologada qtd, r.valor_unitario_homologado vu,
  r.valor_total_homologado vt, r.ordem_classificacao_srp ordem, r.is_winner, r.is_valid,
  (select count(*) from itens x where x.compra_key=s.compra_key) n_itens_compra
  from item_match_status s join itens i using (compra_key, numero_item)
  join itens_resultados r on r.compra_key=s.compra_key and r.numero_item=s.numero_item and r.sequencial_resultado=s.sequencial_resultado
  left join tmp_pred_before_20261205 t on t.compra_key=s.compra_key and t.numero_item=s.numero_item""")
print("offers", len(offers))
matches = q("""select m.compra_key, m.numero_item, m.sequencial_resultado seq, m.documento_tipo, m.documento_id, m.sequencial_documento sd,
  m.extracted_index idx, m.method, m.kind, m.stage, e.supplier_ni doc_forn, e.item_count, e.global_value,
  case when m.extracted_index is not null then e.items->m.extracted_index end item
  from item_matches m left join file_extractions e on e.documento_tipo=m.documento_tipo and e.documento_id=m.documento_id and e.sequencial_documento=m.sequencial_documento""")
print("matches", len(matches))
pickle.dump({"offers": offers, "matches": matches}, open(S/"base.pkl","wb"))
