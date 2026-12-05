import csv
import random
from pathlib import Path

random.seed(12)
base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal_entrega.csv").open(encoding="utf-8-sig", newline="")))
print(len(rows), "linhas,", len(rows[0]), "colunas | vazias:", sum(1 for r in rows if not r["Descricao Enriquecida"]),
      "| sem produto:", sum(1 for r in rows if r["Descricao Enriquecida"].startswith("Sem descrição do produto")))
print("\nviatura descaracterizada (texto curto):")
for r in [r for r in rows if "descaracterizad" in r["Descricao Especifica"].lower() and len(r["Descricao Especifica"]) < 80][:6]:
    print(f"  ESP: {r['Descricao Especifica']!r}\n  ENR: {r['Descricao Enriquecida']!r} | catmat: {r['Nome']}")
print("\namostra:")
for r in random.sample(rows, 6):
    print(f"  ESP: {r['Descricao Especifica'][:150]!r}\n  ENR: {r['Descricao Enriquecida'][:150]!r}\n")
