"""Fase 5: nas linhas de B, sinais do casamento (descricao parecida, quantidade) por metodo e veredito."""
import json
from collections import Counter
from pathlib import Path
from pncp_collector.match_rules import MIN_SIMILARITY, similarity
from pncp_collector.price_rules import quantity_check
rows = [json.loads(l) for l in Path("data/export/fase5/b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
f = lambda v: None if v is None else float(v)
table = Counter()
for r in rows:
    line = r["line"] or {}
    alike = similarity(line.get("desc"), r["descricao"]) >= MIN_SIMILARITY
    q = quantity_check(f(r["quantidade_homologada"]), line)
    good = "ok" if r["casamento"] == "ok" else r["casamento"]
    table[(r["match_method"] or "(saiu)", "parecida" if alike else "nao_parecida", q, good)] += 1
for key, count in sorted(table.items()):
    print(" | ".join(key), count)
