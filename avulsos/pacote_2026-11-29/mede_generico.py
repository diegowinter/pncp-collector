"""Linhas do pacote com codigo generico (so NOME) ou sem codigo: que texto existe para melhorar."""
import csv
import json
import random
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

random.seed(4)
OUT = Path(__file__).parent
base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
refused = json.load(open(OUT / "pdf_recusado.json", encoding="utf-8"))
generic = lambda r: (not r["Codigo CATMAT/CATSER"]) or ("NOME:" in r["Descricao Base"] and r["Descricao Base"].count(":") == 1)
with_link = [r for r in rows if r["Link PDF"]]
print("linhas com link:", len(with_link), "| sem link (sairiam):", len(rows) - len(with_link))
gen = [r for r in with_link if generic(r)]
print("com link e codigo generico ou sem codigo:", len(gen), Counter(r["Grupo PLASEG"] for r in gen))
docs = sorted({r["Num Controle PNCP"] for r in gen})
with build_engine(settings).connect() as c:
    obj = {r[0]: r[1] for r in c.execute(text("""select numero_controle_pncp, objeto_contrato from contratos where numero_controle_pncp = any(:d)
        union all select numero_controle_pncp_ata, objeto_contratacao from atas where numero_controle_pncp_ata = any(:d)"""), {"d": docs})}
richer = [r for r in gen if len(obj.get(r["Num Controle PNCP"]) or "") > len(r["Descricao Especifica"]) + 20]
print("  com objeto do documento mais longo que a descricao:", len(richer))
print("  descricao especifica curta (<=40):", sum(1 for r in gen if len(r["Descricao Especifica"]) <= 40))
for r in random.sample(richer, 10):
    print(f"\n  [{r['Tipo do Item']}] DESC: {r['Descricao Especifica'][:80]!r}\n     OBJETO: {(obj.get(r['Num Controle PNCP']) or '')[:200]!r}")
print("\nsem codigo:")
for r in with_link:
    if not r["Codigo CATMAT/CATSER"]:
        print(f"  [{r['Grupo PLASEG']}|{r['Tipo do Item']}] R$ {r['Valor Homologado']} | {r['Descricao Especifica'][:160]}")
