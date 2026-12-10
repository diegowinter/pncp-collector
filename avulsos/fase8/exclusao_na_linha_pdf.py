"""Fase 8: quantas linhas publicadas das categorias ativas, de decisao automatica com a
linha do PDF, cairiam na exclusao por texto da categoria se fossem decididas de novo
(`publish_rules.automatic_decision`, regra da linha do PDF). So leitura.

    uv run python avulsos/fase8/exclusao_na_linha_pdf.py
"""
from collections import Counter

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.item_rules import excluded

with build_engine(settings).connect() as conn:
    rows = conn.execute(text(
        """select r.category, d.descricao_especifica from export_rows r
             join description_decisions d on d.description_key = r.description_key
            where d.decided_by = 'catalogo_automatico' and d.source_text = 'pdf'""")).all()
hits = Counter()
for cat, specific in rows:
    if excluded(cat, specific or ""):
        hits[cat] += 1
        print(cat, "|", (specific or "")[:140].replace("\n", " "))
print(len(rows), "linhas automaticas com linha do PDF;", dict(hits))
