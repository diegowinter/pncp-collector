"""Fase 8, entrega 5: carrega a auditoria A2 (PDF x extracao) em `audit_verdicts` e imprime
as duas metas da leitura.

Le data/export/fase8/a2/out_A2-*.csv (um por documento), out_A2-*_itens.csv (um por
erro) e keymap.json (doc -> chave do documento e estrato `longo`/`curto`). Mesmo formato
da auditoria A (avulsos/auditoria/carrega_vereditos.py): contagens e erros por item em
`details`. Idempotente pela chave (audit, row_id).

    uv run python avulsos/fase8/carrega_a2.py --dry-run
    uv run python avulsos/fase8/carrega_a2.py
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "auditoria"))
from carrega_vereditos import A_COUNTS, clean, empty_row, number, read  # noqa: E402

from pncp_collector.config import settings  # noqa: E402
from pncp_collector.db import build_engine, build_session_factory, upsert  # noqa: E402
from pncp_collector.models import AuditVerdict  # noqa: E402

DIR = Path("data/export/fase8/a2")
ITEM_ERRORS = ("faltando", "inventados", "erros_valor", "erros_qtd")


def build():
    keymap = json.loads((DIR / "keymap.json").read_text(encoding="utf-8-sig"))
    errors = {}
    for path in sorted(DIR.glob("out_A2-*_itens.csv")):
        for r in read(path):
            if r.get("doc"):
                errors.setdefault(r["doc"].strip(), []).append({k: clean(v) for k, v in r.items() if k != "doc"})
    rows, problems = [], []
    for path in sorted(p for p in DIR.glob("out_A2-*.csv") if not p.name.endswith("_itens.csv")):
        for r in read(path):
            doc = (r.get("doc") or "").strip()
            if doc not in keymap:
                problems.append(f"{path.name}: doc {doc!r} fora do keymap")
                continue
            entry = keymap[doc]
            tipo, documento_id, sequencial = entry["key"]
            details = {k: clean(v) for k, v in r.items() if k not in ("doc", "obs")}
            details.update({k: number(r.get(k)) for k in A_COUNTS})
            details["itens"] = errors.get(doc, [])
            row = empty_row("A2", doc, path)
            row.update(documento_tipo=tipo, documento_id=documento_id, sequencial_documento=sequencial,
                       stratum=entry["stratum"], weight=1, obs=clean(r.get("obs")), details=details)
            rows.append(row)
    missing = sorted(set(keymap) - {r["row_id"] for r in rows})
    if missing:
        problems.append(f"sem veredito: {missing}")
    return rows, problems


def report(rows):
    for stratum in ("longo", "curto", None):
        part = [r for r in rows if stratum is None or r["stratum"] == stratum]
        name = stratum or "todos"
        bad = [r for r in part if any((r["details"].get(k) or 0) > 0 for k in ITEM_ERRORS)]
        # so o que muda o preco publicado: vu, qtd, item faltando ou inventado (vt fica de fora)
        price = [r for r in part if (r["details"].get("faltando") or 0) + (r["details"].get("inventados") or 0) > 0
                 or any((e.get("campo") or "").lower() in ("vu", "qtd", "item") for e in r["details"]["itens"])]
        in_pdf = sum(r["details"].get("itens_no_pdf") or 0 for r in part)
        lost = sum(r["details"].get("faltando") or 0 for r in part)
        print(f"{name}: {len(part)} documentos; com erro de item (GABARITO: faltando+inventados+valor+qtd) {len(bad)}"
              f" ({100 * len(bad) / max(1, len(part)):.1f}%); so vu/qtd/item {len(price)}; itens no PDF {in_pdf}, faltando {lost}"
              f" ({100 * lost / max(1, in_pdf):.1f}%)")
        print("   com erro:", ", ".join(r["row_id"] for r in bad))
    print("tipo_real:", dict(Counter((r["details"].get("tipo_real") or "").lower() for r in rows)))
    print("fornecedor:", dict(Counter((r["details"].get("fornecedor") or "").lower() for r in rows)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    rows, problems = build()
    for problem in problems:
        print("AVISO:", problem)
    report(rows)
    if args.dry_run:
        print("dry-run: nada gravado")
        return
    factory = build_session_factory(build_engine(settings))
    with factory() as session:
        upsert(session, AuditVerdict, rows)
        session.commit()
    print(f"gravadas {len(rows)} linhas em audit_verdicts (audit A2)")


if __name__ == "__main__":
    main()
