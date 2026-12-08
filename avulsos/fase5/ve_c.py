"""Fase 5: as 40 linhas da auditoria C (casamento pela capa) com o objeto do contrato."""
import json
from pathlib import Path
from sqlalchemy import text
from pncp_collector.config import Settings
from pncp_collector.db import build_engine
from pncp_collector.match_rules import similarity, tokens
rows = [json.loads(l) for l in Path("data/export/fase5/c_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
with build_engine(Settings()).connect() as conn:
    det = {r[0]: r[1] for r in conn.execute(text("select row_id, details from audit_verdicts where audit='C'"))}
for r in rows:
    d = det[r["row_id"]]
    sim = similarity(r["objeto"], r["descricao"])
    common = sorted(tokens(r["objeto"]) & tokens(r["descricao"]))
    print(f"{r['row_id']} {r['stratum']} {d.get('veredito')} lista={d.get('lista_itens')} tipo={d.get('tipo_real')} docitens={r['item_count']} sim={sim:.2f} comuns={common[:8]} itens_compra={r['total_items']} | {r['obs']}")
    print(f"    ITEM: {(r['descricao'] or '')[:140]}\n    OBJ:  {(r['objeto'] or '')[:200]}")
