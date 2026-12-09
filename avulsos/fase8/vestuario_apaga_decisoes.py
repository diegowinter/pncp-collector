"""Fase 8, vestuario redefinido (Diego: "Vestuario", 2026-12-09): apaga as decisoes
automaticas `fora` por "classe do catalogo de outra familia" cuja classe agora e da
categoria, para o `codificar` do piloto decidir de novo. A categoria nao esta ativa: nada
publicado depende delas.

    uv run python avulsos/fase8/vestuario_apaga_decisoes.py            # so conta
    uv run python avulsos/fase8/vestuario_apaga_decisoes.py --gravar
"""
import sys

from sqlalchemy import text

from pncp_collector import categories
from pncp_collector.config import settings
from pncp_collector.db import build_engine

listed = [r["class_code"] for r in categories.catalog_class_rows() if r["category"] == "vestuario_operacional"]
WHERE = """category = 'vestuario_operacional' and decided_by = 'catalogo_automatico' and scope_final = 'fora'
           and note like 'classe do catalogo de outra familia%' and class_code = any(:c)"""
with build_engine(settings).begin() as conn:
    n = conn.execute(text(f"select count(*) from description_decisions where {WHERE}"), {"c": listed}).scalar()
    published = conn.execute(text(
        f"select count(*) from export_rows where description_key in (select description_key from description_decisions where {WHERE})"),
        {"c": listed}).scalar()
    print(f"decisoes: {n}; linhas publicadas que usam: {published}")
    if "--gravar" in sys.argv:
        if published:
            sys.exit("ha linha publicada usando: parado")
        print("apagadas:", conn.execute(text(f"delete from description_decisions where {WHERE}"), {"c": listed}).rowcount)
