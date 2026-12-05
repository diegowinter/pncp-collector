import sys, re, pickle
from pathlib import Path
import psycopg
S = Path(sys.argv[1])
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
cur = con.execute("""select e.documento_tipo, e.documento_id, e.sequencial_documento sd, e.status, e.supplier_ni, e.items, e.item_count, e.output_tokens, e.global_value, e.empty_reason, e.attempts,
  a.tipo_documento_nome, a.titulo, a.size_bytes, a.storage_key, a.url,
  e.raw->'candidates'->0->>'finishReason' fin
  from file_extractions e join arquivos a using (documento_tipo, documento_id, sequencial_documento)""")
cols = [d.name for d in cur.description]
rows = [dict(zip(cols, r)) for r in cur.fetchall()]
pickle.dump(rows, open(S/"ext.pkl","wb")); print(len(rows))
