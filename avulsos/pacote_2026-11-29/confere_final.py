import csv
import random
from collections import Counter
from pathlib import Path

random.seed(9)
base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
num = lambda v: float(v.replace(".", "").replace(",", "."))
print("linhas", len(rows), "colunas", len(rows[0]))
print("vazios:", {c: n for c in rows[0] if (n := sum(1 for r in rows if not r[c]))})
print("tipos de item mais comuns:", Counter(r["Tipo do Item"] for r in rows).most_common(14))
print("viaturas abaixo de 20 mil:", sum(1 for r in rows if r["Grupo PLASEG"] == "Viatura" and num(r["Valor Homologado"]) < 20000),
      "| acima de 3 milhoes:", sum(1 for r in rows if r["Grupo PLASEG"] == "Viatura" and num(r["Valor Homologado"]) > 3e6))
print("\nresumo (18 maiores)")
for r in list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal_resumo.csv").open(encoding="utf-8-sig", newline="")))[:18]:
    print(f"  {r['Grupo PLASEG'][:9]:9} {r['Nome'][:34]:34} {r['Linhas']:>5} a/m/b {r['Confianca alta']:>4}/{r['Confianca media']:>4}/{r['Confianca baixa']:>3} {r['Menor']:>12} {r['Mediana']:>13} {r['Maior']:>15}")
for r in random.sample(rows, 4):
    print()
    for k in ("Grupo PLASEG", "Tipo do Item", "Codigo CATMAT/CATSER", "Nome", "Descricao Base", "Descricao Especifica", "Descricao Enriquecida", "Unidade", "Valor Homologado", "Origem", "Confianca do Codigo"):
        print(f"  {k}: {r[k][:170]}")
