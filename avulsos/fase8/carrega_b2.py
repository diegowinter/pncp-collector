"""Fase 8, entrega 4: carrega a conferencia nova `B2` em `audit_verdicts` e imprime as
taxas das metas (GABARITO.md, secao 3), com o peso do estrato.

Le data/export/fase8/b2/out_B2-*.csv e keymap.json (lote_b2.py). Estratos: `B_mudou` e
`B_codigo` (linhas de B rejulgadas, peso de B) e `<categoria>|<metodo>` (novas, peso =
linhas do estrato / amostra). As taxas saem de dois jeitos: so as 300 novas (amostra da
publicacao de agora, fora das linhas de B) e "publicacao de agora" = B que continua
igual (o veredito antigo, `audit = 'B'`) + B2. Idempotente por (audit, row_id).

    uv run python avulsos/fase8/carrega_b2.py --dry-run
    uv run python avulsos/fase8/carrega_b2.py
"""
import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "auditoria"))
from carrega_vereditos import QUESITOS, clean, empty_row, read  # noqa: E402

from pncp_collector.config import settings  # noqa: E402
from pncp_collector.db import build_engine, build_session_factory, upsert  # noqa: E402
from pncp_collector.models import AuditVerdict  # noqa: E402

DIR = Path("data/export/fase8/b2")
ESSENTIAL = ("escopo", "casamento", "preco")


def build():
    keymap = json.loads((DIR / "keymap.json").read_text(encoding="utf-8"))
    rows, problems = [], []
    for path in sorted(DIR.glob("out_B2-*.csv")):
        for r in read(path):
            rid = (r.get("id") or "").strip()
            if rid not in keymap:
                problems.append(f"{path.name}: id {rid!r} fora do keymap")
                continue
            k = keymap[rid]
            row = empty_row("B2", rid, path)
            row.update(
                compra_key=k["key"][0], numero_item=k["key"][1], sequencial_resultado=k["key"][2],
                documento_id=k["documento_id"], extracted_index=k["extracted_index"],
                stratum=k["stratum"], weight=Decimal(str(round(k["weight"], 4))), obs=clean(r.get("obs")),
                details={"categoria": k["category"], "codigo_catalogo": str(k["codigo_catalogo"]) if k["codigo_catalogo"] else None},
            )
            row.update({q: (r.get(q) or "").strip().lower() or None for q in QUESITOS})
            rows.append(row)
    missing = sorted(set(keymap) - {r["row_id"] for r in rows})
    if missing:
        problems.append(f"sem veredito: {len(missing)} ({missing[:5]})")
    return rows, problems


def rates(rows, label):
    total = sum(float(r["weight"]) for r in rows)
    if not total:
        print(label, "sem linhas")
        return

    def share(test):
        return 100 * sum(float(r["weight"]) for r in rows if test(r)) / total

    raw = 100 * sum(1 for r in rows if all(r[q] == "ok" for q in ESSENTIAL)) / len(rows)
    print(
        f"{label}: {len(rows)} linhas; sem apontamento {share(lambda r: all(r[q] == 'ok' for q in QUESITOS)):.1f}%;"
        f" essencial ok {share(lambda r: all(r[q] == 'ok' for q in ESSENTIAL)):.1f}% (sem peso {raw:.1f}%);"
        f" preco errado {share(lambda r: r['preco'] != 'ok'):.1f}%; codigo contraditorio {share(lambda r: r['codigo'] == 'atributo_contraditorio'):.1f}%;"
        f" casamento errado {share(lambda r: r['casamento'] == 'errado'):.1f}%, sem base {share(lambda r: r['casamento'] == 'sem_base'):.1f}%"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    rows, problems = build()
    for p in problems:
        print("AVISO:", p)
    print("por estrato:", dict(Counter(r["stratum"].split("|")[0] if "|" in r["stratum"] else r["stratum"] for r in rows)))
    new = [r for r in rows if "|" in r["stratum"]]
    rates(new, "novas (publicacao de agora fora de B, com peso)")
    for category in sorted({r["details"]["categoria"] for r in new}):
        rates([r for r in new if r["details"]["categoria"] == category], f"  {category}")
    rates([r for r in rows if r["stratum"] == "B_mudou"], "B que mudou (rejulgada)")
    rates([r for r in rows if r["stratum"] == "B_codigo"], "B que so mudou de codigo (rejulgada)")
    if args.dry_run:
        print("dry-run: nada gravado")
        return
    factory = build_session_factory(build_engine(settings))
    with factory() as session:
        upsert(session, AuditVerdict, rows)
        session.commit()
    print(f"gravadas {len(rows)} linhas em audit_verdicts (audit B2)")


if __name__ == "__main__":
    main()
