"""Fase 4: amostra das linhas marcadas pelo conferidor, por marca, para ver erro de regra
(so leitura).

    uv run python avulsos/fase4/amostra_marcas.py [quantas por marca]
"""

import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
size = int(sys.argv[1]) if len(sys.argv) > 1 else 40
flat = lambda s, n=120: " ".join(str(s or "").split())[:n]  # noqa: E731

rows = con.execute(
    "select documento_tipo, documento_id, items, checks from file_extractions "
    "where status = 'ok' and checks->'lines' <> '{}'::jsonb"
).fetchall()
by_flag = defaultdict(list)
docs = Counter()
for tipo, doc_id, items, checks in rows:
    seen = set()
    for index, flags in checks["lines"].items():
        for flag in flags:
            name = flag.split(":")[0]
            by_flag[flag if name == "conta_nao_fecha" else name].append((tipo, doc_id, items[int(index)]))
            seen.add(name)
    docs.update(seen)
print("documentos por marca:", dict(docs))
print("linhas por marca:", {k: len(v) for k, v in sorted(by_flag.items())})
rng = random.Random(7)
for flag in sorted(by_flag):
    sample = rng.sample(by_flag[flag], min(size, len(by_flag[flag])))
    print(f"\n== {flag} ({len(by_flag[flag])})")
    for tipo, doc_id, item in sample:
        print(f"  {tipo[:3]} n={flat(item.get('n'), 6):6} vu={item.get('vu')} qtd={item.get('qtd')} vt={item.get('vt')} | {flat(item.get('desc'))}")
