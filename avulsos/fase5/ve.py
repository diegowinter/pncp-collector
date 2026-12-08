"""Fase 5: lista linhas de B por filtro simples. uv run python avulsos/fase5/ve.py <estrato> [casamento ...]"""
import json, sys
from pathlib import Path
from pncp_collector.match_rules import similarity, item_number
from pncp_collector.price_rules import check_price
rows = [json.loads(l) for l in Path("data/export/fase5/b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
stratum, wanted = sys.argv[1], set(sys.argv[2:])
f = lambda v: None if v is None else float(v)
for r in rows:
    if r["stratum"] != stratum and r["match_method"] != stratum: continue
    if wanted and r["casamento"] not in wanted and r["preco"] not in wanted: continue
    line = r["line"] or {}
    c = check_price(f(r["valor_unitario_homologado"]), f(r["quantidade_homologada"]), f(r["valor_total_homologado"]), r["line"], r["flags"] or (), r["unidade_medida"])
    print(f"{r['row_id']} {r['match_method']} cas={r['casamento']} preco={r['preco']} esc={r['escopo']} chk={c.check} q={c.quantity} n={line.get('n')}/{r['numero_item']} lote={line.get('lote')} sim={similarity(line.get('desc'), r['descricao']):.2f} itens={r['total_items']} docitens={r['item_count']} forn_doc={r['supplier_ni']} forn_linha={line.get('forn')} est={r['valor_unitario_estimado']} vu={r['valor_unitario_homologado']} pdfvu={line.get('vu')} qtd={r['quantidade_homologada']}/{line.get('qtd')} flags={r['flags']} | {r['obs']}")
    print(f"    PNCP: {(r['descricao'] or '')[:120]}\n    PDF:  {(line.get('desc') or '')[:120]}")
