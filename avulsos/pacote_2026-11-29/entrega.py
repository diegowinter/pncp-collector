"""Arquivos de entrega (CSV e XLSX), numa subpasta propria: as 24 colunas do formato PLASEG,
com a descricao enriquecida logo depois da especifica e sem as colunas de controle
(grupo, tipo do item, confianca). O XLSX tem a aba "Itens PLASEG", como o export antigo,
com o Link PDF clicavel."""
import csv
from pathlib import Path

from openpyxl import Workbook

base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
src = base / "pacote_plaseg_viatura_nao_letal.csv"
out = base / "entrega"
out.mkdir(exist_ok=True)
NAME = "itens_plaseg_viatura_nao_letal"

rows = list(csv.DictReader(src.open(encoding="utf-8-sig", newline="")))
control = {"Grupo PLASEG", "Tipo do Item", "Confianca do Codigo", "Descricao Enriquecida"}
columns = []
for c in rows[0]:
    if c in control:
        continue
    columns.append(c)
    if c == "Descricao Especifica":
        columns.append("Descricao Enriquecida")

with (out / f"{NAME}.csv").open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)

book = Workbook()
sheet = book.active
sheet.title = "Itens PLASEG"
sheet.append(columns)
link_col = columns.index("Link PDF") + 1
for n, row in enumerate(rows, start=2):
    sheet.append([row[c] for c in columns])
    if row["Link PDF"]:
        cell = sheet.cell(row=n, column=link_col)
        cell.hyperlink = row["Link PDF"]
        cell.style = "Hyperlink"
book.save(out / f"{NAME}.xlsx")

check = list(csv.DictReader((out / f"{NAME}.csv").open(encoding="utf-8-sig", newline="")))
print(len(check), "linhas,", len(columns), "colunas")
print("vazias na enriquecida:", sum(1 for r in check if not r["Descricao Enriquecida"]), "| sem link:", sum(1 for r in check if not r["Link PDF"]))
for p in sorted(out.iterdir()):
    print(p, f"{p.stat().st_size / 1e6:.1f} MB")
