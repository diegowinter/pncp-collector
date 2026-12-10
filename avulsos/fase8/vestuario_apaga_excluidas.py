"""Fase 8, vestuario: apaga as decisoes automaticas `dentro` do vestuario cuja linha do PDF
cai agora na exclusao da categoria (SAMU, administrativo, insignia...), para o `codificar`
do piloto decidir de novo com a regra nova (`publish_rules.automatic_decision`). A
categoria nao esta ativa: nada publicado depende delas (conferido abaixo).

    uv run python avulsos/fase8/vestuario_apaga_excluidas.py            # so conta
    uv run python avulsos/fase8/vestuario_apaga_excluidas.py --gravar
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.item_rules import excluded

with build_engine(settings).begin() as conn:
    rows = conn.execute(text(
        """select description_key, descricao_especifica from description_decisions
            where category = 'vestuario_operacional' and decided_by = 'catalogo_automatico'
              and scope_final = 'dentro' and source_text = 'pdf'""")).all()
    keys = [k for k, specific in rows if excluded("vestuario_operacional", specific or "")]
    for k, specific in rows:
        if k in keys:
            print(" ", (specific or "")[:120].replace("\n", " "))
    published = conn.execute(text("select count(*) from export_rows where description_key = any(:k)"), {"k": keys}).scalar()
    print(f"decisoes: {len(keys)} de {len(rows)}; linhas publicadas que usam: {published}")
    if "--gravar" in sys.argv:
        if published:
            sys.exit("ha linha publicada usando: parado")
        print("apagadas:", conn.execute(text("delete from description_decisions where description_key = any(:k)"), {"k": keys}).rowcount)
