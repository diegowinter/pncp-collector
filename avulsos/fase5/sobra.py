"""Fase 5: das linhas de B que CONTINUAM publicadas no ensaio, as que tem apontamento de
preco ou de casamento. Le b_linhas.jsonl e ensaio_novo_chaves.json."""
import json
from collections import Counter
from pathlib import Path
from pncp_collector.match_rules import similarity
from pncp_collector.price_rules import check_price
OUT = Path("data/export/fase5")
rows = [json.loads(l) for l in (OUT / "b_linhas.jsonl").read_text(encoding="utf-8").splitlines()]
gone = {tuple(k) for k in json.loads((OUT / "ensaio_novo_chaves.json").read_text(encoding="utf-8"))["saiu"]}
f = lambda v: None if v is None else float(v)
table = Counter()
for r in rows:
    key = (r["compra_key"], r["numero_item"], r["sequencial_resultado"])
    if key in gone or r["now_doc"] is None:
        continue
    if r["preco"] == "ok" and r["casamento"] == "ok":
        continue
    line = r["line"] or {}
    c = check_price(f(r["valor_unitario_homologado"]), f(r["quantidade_homologada"]), f(r["valor_total_homologado"]), r["line"], r["flags"] or (), r["unidade_medida"], f(r["valor_unitario_estimado"]))
    table[(r["stratum"], r["casamento"], r["preco"], c.check)] += float(r["weight"])
    print(f"{r['row_id']} peso={float(r['weight']):.0f} {r['match_method']} cas={r['casamento']} preco={r['preco']} chk={c.check} q={c.quantity} sim={similarity(line.get('desc'), r['descricao']):.2f} vu={r['valor_unitario_homologado']} pdf={line.get('vu')}/{line.get('qtd')}/{line.get('vt')} | {r['obs']}"[:330])
print()
for key, weight in sorted(table.items(), key=lambda kv: -kv[1]):
    print(f"{weight:6.0f}  " + " | ".join(key))
