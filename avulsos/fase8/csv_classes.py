"""Fase 8: acrescenta a docs/catalogo_classes_categorias.csv as classes que o passo
`categoria ... catalogo` gravou nos arquivos de categoria (servicos que nao tinham classe),
para o CSV de origem continuar igual aos TOML (tests/test_categories.py). Nome e contexto
vem de `catalog_classes` no banco.

    uv run python avulsos/fase8/csv_classes.py
"""
import csv
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories
from pncp_collector.config import settings
from pncp_collector.db import build_engine

PATH = Path("docs/catalogo_classes_categorias.csv")

with PATH.open(encoding="utf-8") as handle:
    reader = csv.DictReader(handle)
    fields = reader.fieldnames
    existing = {(r["tipo"], int(r["class_code"])) for r in reader}
missing = [r for r in categories.catalog_class_rows() if (r["tipo"], r["class_code"]) not in existing]
names = {}
with build_engine(settings).connect() as conn:
    cols = [r[0] for r in conn.execute(text("select column_name from information_schema.columns where table_name = 'catalog_classes'"))]
    name_col = "name" if "name" in cols else "nome"
    ctx_col = "context" if "context" in cols else None
    for r in conn.execute(text(f"select tipo, class_code, {name_col}{', ' + ctx_col if ctx_col else ''} from catalog_classes")):
        names[(r[0], int(r[1]))] = (r[2], r[3] if ctx_col else "")
with PATH.open("a", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
    for r in missing:
        name, context = names.get((r["tipo"], r["class_code"]), (r.get("name") or "", ""))
        writer.writerow({"tipo": r["tipo"], "class_code": r["class_code"], "name": name, "context": context or "",
                         "category": r["category"], "confidence": r["confidence"]})
print(len(missing), "classes acrescentadas:", [(r["category"], r["class_code"]) for r in missing])
