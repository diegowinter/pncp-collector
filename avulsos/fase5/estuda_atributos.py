"""Fase 5: conflito de atributo (attribute_rules) nas linhas de B, contra o veredito de casamento."""
import json, sys
from collections import Counter
from pathlib import Path
from pncp_collector.attribute_rules import conflicts
rows = [json.loads(l) for l in Path("data/export/fase5/b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
NL = ("calibre", "agente", "ativo_inerte", "capacidade")
table = Counter()
for r in rows:
    line = r["line"] or {}
    names = ("lugares",) if r["predicted_category"] == "viatura" else NL
    bad = conflicts(r["descricao"], line.get("desc"), names)
    group = "viatura" if r["predicted_category"] == "viatura" else "nao_letal"
    table[(group, bool(bad), r["casamento"])] += 1
    if bad and "--lista" in sys.argv:
        print(f"{r['row_id']} {group} cas={r['casamento']} {bad} | {r['obs']}\n    PNCP: {(r['descricao'] or '')[:150]}\n    PDF:  {(line.get('desc') or '')[:150]}")
for key, count in sorted(table.items()):
    print(key, count)
