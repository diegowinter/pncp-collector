import csv
from collections import Counter
from pathlib import Path

base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
print("linhas", len(rows), "| sem link:", sum(1 for r in rows if not r["Link PDF"]), "| sem codigo:", sum(1 for r in rows if not r["Codigo CATMAT/CATSER"]))
generic = [r for r in rows if "NOME:" in r["Descricao Base"] and r["Descricao Base"].count(":") == 1]
print("codigo generico (so NOME):", len(generic), Counter(r["Nome"] for r in generic).most_common(8))
print("descricao especifica ate 40 caracteres:", sum(1 for r in rows if len(r["Descricao Especifica"]) <= 40))
tse = [r for r in rows if r["Num Controle PNCP"] == "00509018000113-2-004890/2025"]
for r in tse:
    for k in ("Codigo CATMAT/CATSER", "Nome", "Descricao Base", "Descricao Especifica", "Descricao Enriquecida", "Tipo do Item", "Confianca do Codigo"):
        print(f"  {k}: {r[k][:260]}")
