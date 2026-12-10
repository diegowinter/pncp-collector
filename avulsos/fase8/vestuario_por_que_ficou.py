"""Fase 8, vestuario: por que linhas que a exclusao nova deveria barrar (SAMU, administrativo,
acessorio avulso) seguem publicadas no piloto. Mostra a decisao de cada uma. So leitura.

    uv run python avulsos/fase8/vestuario_por_que_ficou.py
"""
import re

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.item_rules import excluded, normalize_descricao

PATTERNS = ["%BLUSA GOLA POLO MASCULINA E FEMININA%", "%CALÇA E CAMISA OPERACIONAL%", "%PADRÃO SAMU%", "%administrativ%"]

with build_engine(settings).connect() as conn:
    for pattern in PATTERNS:
        rows = conn.execute(text(
            """select category, decided_by, scope_final, source_text, note, descricao_especifica
                 from description_decisions where descricao_especifica ilike :p"""),
            {"p": pattern}).all()
        print(f"\n== {pattern}: {len(rows)}")
        for cat, by, scope, src, note, spec in rows:
            plain = normalize_descricao(spec or "")
            hit = re.search(r"administrativ|samu", plain)
            print(f"  {cat} | {by} | {scope} | {src} | {note} | excl={excluded('vestuario_operacional', spec or '')}"
                  f" | {(spec or '')[:80]} | ...{plain[max(0, hit.start() - 50):hit.end() + 20] if hit else ''}")
