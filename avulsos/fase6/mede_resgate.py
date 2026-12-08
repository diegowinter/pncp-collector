"""Fase 6: da medicao recolhida (mede_modelo.py), o que o modelo faz so nas descricoes em
que o codigo de antes caiu para o generico: e ai que ele seria usado. Sem rede."""
import json
from collections import Counter
from pathlib import Path

from pncp_collector import code_rules

from mede_modelo import OUT, families, load

keymap = json.loads((OUT / "chaves.json").read_text(encoding="utf-8"))
import sys

answers = json.loads((OUT / (sys.argv[1] if len(sys.argv) > 1 else "respostas.json")).read_text(encoding="utf-8"))
fams = families()
b = {row["row_id"]: row for row in load("b.jsonl")}
table = Counter()
shown = 0
for key, entries in keymap.items():
    for number, entry in enumerate(entries):
        family = fams[entry["category"]]
        row = b[entry["rows"][0]]
        if family.choose(entry["descricao"], row["codigo_julgado"]).how != code_rules.GENERIC:
            continue
        code = (answers.get(f"{key}|{number}") or [None])[0]
        if code is None:
            table["sem codigo"] += 1
            continue
        after = family.choose(entry["descricao"], code)
        profile = family.profiles[code]
        state = "contradiz" if after.how != code_rules.KEPT else ("generico" if profile.generic else "especifico sem contradicao")
        table[state] += 1
        if state.startswith("especifico") and shown < 12:
            shown += 1
            print(f"\nESP: {entry['descricao'][:260]}\n  ERA ({row['codigo']}): {row['cat_desc'][:200]}\n  MODELO: {code} {profile.item.description[:220]}")
print()
for state, n in table.most_common():
    print(f"{n:4}  {state}")
