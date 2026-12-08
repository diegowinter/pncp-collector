"""Fase 6: a trava da enriquecida (`code_rules.invented`, `is_cut`) contra o veredito
`enriquecida` da auditoria B. Le b.jsonl. Sem banco. `python ... ver` lista os casos."""
import json
import sys
from collections import Counter
from pathlib import Path

from pncp_collector import categories as category_files
from pncp_collector import code_rules

rows = [json.loads(line) for line in Path("data/export/fase6/b.jsonl").open(encoding="utf-8")]
cats = category_files.load()
table = Counter()
for r in rows:
    if not r["descricao_enriquecida"]:
        table[("sem enriquecida", r["enriquecida"])] += 1
        continue
    rules = category_files.code_rules_for(cats[r["category"]], 2026)
    found = code_rules.invented([r["descricao_especifica"], r["pncp_desc"]], r["descricao_enriquecida"], rules)
    cut = False
    state = "inventa" if found else ("cortada" if cut else "passa")
    table[(state, r["enriquecida"])] += 1
    if len(sys.argv) > 1 and ((found and r["enriquecida"] == "ok") or (not found and r["enriquecida"] == "inventa")):
        print(f"\n# {r['row_id']} {r['enriquecida']} {found} cortada={cut}\n  ESP: {(r['descricao_especifica'] or '')[:400]}\n  PNCP: {(r['pncp_desc'] or '')[:300]}\n  ENR: {r['descricao_enriquecida'][:400]}\n  OBS: {(r['obs'] or '')[:200]}")
for key, n in sorted(table.items()):
    print(f"{key[0]:16} {key[1]:10} {n}")
