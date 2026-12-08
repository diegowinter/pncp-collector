"""Fase 6: o que a etapa `publicar` gravaria agora, com o conferidor de codigo e os tipos
de comparacao, SEM gravar (so leitura). Compara com `export_rows` de hoje e com a
auditoria B, e imprime as medidas da fase.

  python avulsos/fase6/ensaio.py             resumo
  python avulsos/fase6/ensaio.py --base      com as regras da fase 6 desligadas
"""
import sys
from collections import Counter

from rich.console import Console
from sqlalchemy import text

from pncp_collector import publish
from pncp_collector.item_rules import normalize_descricao
from pncp_collector.measure import b_report, collect
from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.publicar import PublicarStage

BASE = "--base" in sys.argv
if BASE:
    publish.load_families = lambda *args, **kwargs: {}

context = StageContext(console=Console(quiet=True))
scope = build_scope(context)
stage = PublicarStage(context)
with context.repository_factory() as repo:
    outcomes = stage.outcomes(repo, scope)
    print("gravaria:", stage._sync(repo, outcomes, dry_run=True))
    before = {
        tuple(row[:3]): row
        for row in repo.session.execute(text("select compra_key, numero_item, sequencial_resultado, codigo_catalogo, confianca_codigo, category from export_rows"))
    }
    measured = collect(repo, stage.prices(scope))
    verdicts = measured["verdicts"] if "verdicts" in measured else None

rows = {o.price.key: o.row for o in outcomes if o.row is not None}
print(f"linhas publicadas: {len(before)} -> {len(rows)}")
print("mudam de codigo:", sum(1 for key, row in rows.items() if key in before and before[key][3] != row["codigo_catalogo"]))
print("\nCONFIANCA DO CODIGO (antes -> depois)")
old, new = Counter(r[4] for r in before.values()), Counter(r["confianca_codigo"] for r in rows.values())
for name in sorted(set(old) | set(new), key=str):
    print(f"  {name or '(vazio)':12} {old[name]:6} -> {new[name]:6}")
print("\nQUEM DEU O CODIGO")
for name, n in Counter(r["codigo_atribuido_por"] for r in rows.values()).most_common():
    print(f"  {name or '(vazio)':16} {n}")
print("\nAVISOS DE CODIGO")
for name in ("codigo_generico", "codigo_nao_conferido"):
    print(f"  {name}: {sum(1 for r in rows.values() if name in r['warnings'])}")
print("\nsem tipo de comparacao:", sum(1 for r in rows.values() if not r["tipo_comparacao"]))
kinds = Counter((r["category"], r["tipo_comparacao"]) for r in rows.values())
for (category, kind), n in sorted(kinds.items(), key=lambda kv: (kv[0][0], -kv[1])):
    print(f"  {n:5}  {category} | {kind}")

groups: dict = {}
for r in rows.values():
    groups.setdefault((r["category"], normalize_descricao(r["descricao_especifica"] or "")), set()).add(r["codigo_catalogo"])
print("\ndescricoes identicas com codigos diferentes:", sum(1 for key, codes in groups.items() if key[1] and len(codes) > 1))

if verdicts is not None:
    published = {key: {"documento_id": r["documento_id"], "extracted_index": r["extracted_index"], "codigo_catalogo": r["codigo_catalogo"], "warnings": r["warnings"]} for key, r in rows.items()}
    report = b_report(verdicts, published)
    print(f"\nAUDITORIA B: iguais {report.kept}; mudaram de linha {report.changed}; mudaram so de codigo {report.code_changed}; certas que sairam {report.removed_right} de {report.essential_right}")
    for name, value in report.rates.items():
        print(f"  {name:24} {value if value is None else round(value, 2)}")
    by_verdict = Counter()
    for v in verdicts:
        row = published.get(v.key)
        state = "fora" if row is None else ("mesmo codigo" if (v.codigo or "") == str(row["codigo_catalogo"] or "") else ("generico" if "codigo_generico" in row["warnings"] else "outro codigo"))
        by_verdict[(v.answers.get("codigo"), state)] += 1
    print("\nveredito do codigo em B x o que acontece com a linha")
    for key, n in sorted(by_verdict.items()):
        print(f"  {n:5}  {key[0]:24} {key[1]}")
