import csv
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = [r for r in csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")) if not r["Link PDF"]]
docs = sorted({r["Num Controle PNCP"] for r in rows})
print("linhas sem link:", len(rows), "| origem:", Counter(r["Origem"] for r in rows), "| documentos:", len(docs))
with build_engine(settings).connect() as c:
    q = lambda sql, **p: c.execute(text(sql), p).all()
    files = {r[0]: r[1:] for r in q("""select documento_id, count(*), count(*) filter (where download_status='ok'),
        string_agg(distinct coalesce(tipo_documento_nome, '(sem tipo)'), ', ') from arquivos where documento_id = any(:d) group by 1""", d=docs)}
    ext = {r[0]: r[1] for r in q("select documento_id, string_agg(distinct status || coalesce(':' || empty_reason, ''), ', ') from file_extractions where documento_id = any(:d) group by 1", d=docs)}
    st = {r[0]: r[1] for r in q("select numero_controle_pncp, detail_status from contratos where numero_controle_pncp = any(:d)", d=docs)}
    methods = Counter(r[0] for r in q("""select m.method from item_matches m where m.kind='unico' and m.sequencial_documento = 0 and m.documento_id = any(:d)""", d=docs))
tally = Counter()
for d in docs:
    if d not in files:
        tally[f"contrato sem nenhum arquivo no PNCP (status {st.get(d)})"] += 1
    elif files[d][1] == 0:
        tally[f"tem arquivo listado, nenhum baixado: {files[d][2][:60]}"] += 1
    else:
        tally[f"tem arquivo baixado ({files[d][2][:50]}); extracao: {ext.get(d)}"] += 1
for k, v in tally.most_common(12):
    print(f"{v:>5}  {k}")
print("regra das ligacoes sem arquivo:", methods.most_common())
