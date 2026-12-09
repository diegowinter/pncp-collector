"""Fase 8: situacao de agora de casos da amostra dos precos de fora (F###) ou de B2:
price_status, ligacoes (metodo, conferencia de preco, valores do PDF) e o preco do PNCP.
So leitura.

    uv run python avulsos/fase8/caso_fora.py F088 F111 F115
"""
import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

keymap = json.loads(Path("data/export/fase8/fora/keymap.json").read_text(encoding="utf-8"))
with build_engine(settings).connect() as conn:
    m_cols = [r[0] for r in conn.execute(text(
        "select column_name from information_schema.columns where table_name = 'item_matches' order by ordinal_position"))]
    for fid in sys.argv[1:]:
        c, n, s = keymap[fid]["key"]
        p = {"c": c, "n": n, "s": s}
        r = conn.execute(text(
            "select r.valor_unitario_homologado, r.quantidade_homologada, r.valor_total_homologado, i.valor_unitario_estimado, "
            "i.quantidade, i.unidade_medida, left(i.descricao, 80) from itens_resultados r join itens i using (compra_key, numero_item) "
            "where r.compra_key = :c and r.numero_item = :n and r.sequencial_resultado = :s"), p).first()
        st = conn.execute(text(
            "select status, reason from price_status where compra_key = :c and numero_item = :n and sequencial_resultado = :s"), p).first()
        print(f"== {fid} {c} {n} {s}\n   PNCP vu={r[0]} q={r[1]} vt={r[2]} est={r[3]} q_item={r[4]} un={r[5]} | {r[6]}\n   status={st}")
        for m in conn.execute(text(
                "select * from item_matches where compra_key = :c and numero_item = :n and sequencial_resultado = :s"), p).mappings():
            keep = {k: m[k] for k in m_cols if k in ("documento_id", "method", "confidence", "price_check", "status", "why",
                                                    "pdf_unit", "pdf_total", "pdf_quantity", "extracted_index", "valor_unitario_pdf",
                                                    "quantidade_pdf", "valor_total_pdf") and m[k] is not None}
            print("   lig:", keep)
