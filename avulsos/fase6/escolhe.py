"""Fase 6: o que a escolha de codigo por regra (`code_rules.Family.choose`) faria com cada
linha publicada, e como isso fica contra a auditoria B. Le os despejos de despeja.py.

  python avulsos/fase6/escolhe.py            resumo
  python avulsos/fase6/escolhe.py amostra N  N linhas sorteadas de cada desfecho
"""
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pncp_collector import categories as category_files
from pncp_collector import code_rules

OUT = Path("data/export/fase6")
load = lambda name: [json.loads(line) for line in (OUT / name).open(encoding="utf-8")]
cats = category_files.load()
catalog = load("catalogo.jsonl")
families = {}
for name in ("viatura", "arma_nao_letal", "camera_corporal"):
    category = cats[name]
    classes = set(category_files.family_classes(category))
    items = [code_rules.CatalogItem(c["codigo"], c["class_code"], c["class_name"], c["descricao"], c["tipo"]) for c in catalog if (c["tipo"], c["class_code"]) in classes]
    families[name] = code_rules.Family({i.code: i for i in items}.values(), category_files.code_rules_for(category, 2026))
    print(name, "itens da familia:", len(families[name].profiles))

rows = load("linhas.jsonl")
how = Counter()
kinds = Counter()
samples = defaultdict(list)
changed = 0
by_key = {}
for r in rows:
    family = families[r["category"]]
    choice = family.choose(r["descricao_especifica"], r["codigo_catalogo"], [r["pncp_desc"]])
    r["choice"] = choice
    by_key[(r["compra_key"], r["numero_item"], r["sequencial_resultado"])] = r
    outside = r["codigo_catalogo"] not in family.profiles
    label = choice.how + (" (codigo de fora da familia)" if outside else "")
    how[(r["category"], r["codigo_atribuido_por"] == "package_reviews" and "pacote" or "automatica", label)] += 1
    kinds[(r["category"], choice.kind)] += 1
    changed += (choice.item.code if choice.item else None) != r["codigo_catalogo"]
    samples[(r["category"], choice.how)].append(r)

print()
for key, n in sorted(how.items()):
    print(f"{n:5}  " + " | ".join(key))
print("\nlinhas que mudam de codigo:", changed, "de", len(rows))
print("\nTIPOS")
for key, n in sorted(kinds.items(), key=lambda kv: (kv[0][0], -kv[1])):
    print(f"{n:5}  {key[0]} | {key[1]}")

print("\nCONTRA A AUDITORIA B (veredito do codigo antigo x desfecho)")
table = Counter()
for b in load("b.jsonl"):
    r = by_key.get((b["compra_key"], b["numero_item"], b["sequencial_resultado"]))
    if r is None:
        table[(b["codigo"], "nao publicada")] += 1
    elif r["codigo_catalogo"] != b["codigo_julgado"]:
        table[(b["codigo"], "codigo ja era outro")] += 1
    else:
        table[(b["codigo"], r["choice"].how)] += 1
for key, n in sorted(table.items()):
    print(f"{n:5}  {key[0]:24} {key[1]}")

if len(sys.argv) > 2 and sys.argv[1] == "amostra":
    random.seed(7)
    for key, group in sorted(samples.items()):
        print(f"\n===== {key} ({len(group)})")
        for r in random.sample(group, min(int(sys.argv[2]), len(group))):
            c = r["choice"]
            print(f"\n  ESP: {(r['descricao_especifica'] or '')[:300]}")
            print(f"  ERA: {r['codigo_catalogo']} {(r['cat_desc'] or '')[:200]}")
            print(f"  FICA: {c.how} tipo={c.kind} derrubou={list(c.dropped)} bate={c.agreed} -> {c.item.code if c.item else None} {(c.item.description if c.item else '')[:200]}")
