"""Fase 6: o conferidor de atributos contra o veredito `codigo` da auditoria B.
Le data/export/fase6/b.jsonl (despeja.py). Sem banco.

  python avulsos/fase6/calibra.py            resumo
  python avulsos/fase6/calibra.py perdidas   as contraditorias de B que o conferidor nao acusa
  python avulsos/fase6/calibra.py acusadas   as `ok` de B que o conferidor acusa
"""
import json
import sys
from collections import Counter
from pathlib import Path

from pncp_collector import categories as category_files
from pncp_collector import code_rules

OUT = Path("data/export/fase6")
rows = [json.loads(line) for line in (OUT / "b.jsonl").open(encoding="utf-8")]
cats = category_files.load()
mode = sys.argv[1] if len(sys.argv) > 1 else ""
only = sys.argv[2] if len(sys.argv) > 2 else None

table: Counter = Counter()
weight: Counter = Counter()
by_attr: Counter = Counter()
shown = 0
for r in rows:
    if not r["cat_desc"] or not r["descricao_especifica"]:
        table[("sem texto", r["codigo"])] += 1
        continue
    category = cats[r["category"]]
    rules = category_files.code_rules_for(category, 2026)
    item = code_rules.CatalogItem(r["codigo_julgado"], r["class_code"], r["class_name"], r["cat_desc"])
    found = code_rules.check_code(r["descricao_especifica"], item, rules)
    generic = code_rules.is_generic(r["cat_desc"], r["class_name"])
    verdict = r["codigo"]
    state = "generico" if generic else ("acusa" if found else "passa")
    table[(state, verdict)] += 1
    weight[(state, verdict)] += float(r["weight"])
    for name in found:
        by_attr[(name, verdict)] += 1
    wanted = (mode == "perdidas" and verdict == "atributo_contraditorio" and not found) or (mode == "acusadas" and verdict == "ok" and found)
    if wanted and (only is None or only in found):
        shown += 1
        print(f"\n# {r['row_id']} {found} cod={r['codigo_julgado']} {r['class_name']}\n  CAT: {r['cat_desc'][:400]}\n  ESP: {r['descricao_especifica'][:500]}\n  OBS: {(r['obs'] or '')[:200]}")

print()
for key, n in sorted(table.items()):
    print(f"{key[0]:10} {key[1]:24} {n:4}  peso {weight[key]:6.0f}")
print()
for key, n in sorted(by_attr.items()):
    print(f"{key[0]:12} {key[1]:24} {n}")
