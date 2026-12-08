"""Fase 5: nas linhas de B casadas sem fornecedor no documento (preco+numero), o que separa
a certa da apontada: descricao parecida (um terco dos termos) ou um termo do produto em comum."""
import json, sys
from collections import Counter
from pathlib import Path
from pncp_collector.match_rules import MIN_SIMILARITY, similarity, specific_tokens
rows = [json.loads(l) for l in Path("data/export/fase5/b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
table = Counter()
for r in rows:
    if not (r["match_method"] or "").startswith("preco"):
        continue
    line = r["line"] or {}
    alike = similarity(line.get("desc"), r["descricao"]) >= MIN_SIMILARITY
    shared = specific_tokens(line.get("desc")) & specific_tokens(r["descricao"])
    right = r["casamento"] == "ok" and r["preco"] == "ok" and r["escopo"] == "ok"
    table[("parecida" if alike else "nao parecida", "termo em comum" if shared else "sem termo", "certa" if right else r["casamento"])] += 1
    if "--lista" in sys.argv and not alike:
        print(f"{r['row_id']} {'CERTA' if right else r['casamento']:9} comum={sorted(shared)} | {(r['descricao'] or '')[:60]} || {(line.get('desc') or '')[:70]}")
for key, count in sorted(table.items()):
    print(" | ".join(key), count)
