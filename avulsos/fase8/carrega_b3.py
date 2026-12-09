"""Fase 8, entrega 11: carrega a conferencia `B3` (linhas que as correcoes mudaram,
`lote_b3.py`) em `audit_verdicts` e imprime as taxas (mesma conta de `carrega_b2.py`,
peso 1). Idempotente por (audit, row_id).

    uv run python avulsos/fase8/carrega_b3.py --dry-run
    uv run python avulsos/fase8/carrega_b3.py
"""
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "auditoria"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from carrega_b2 import rates  # noqa: E402
from carrega_vereditos import QUESITOS, clean, empty_row, read  # noqa: E402

from pncp_collector.config import settings  # noqa: E402
from pncp_collector.db import build_engine, build_session_factory, upsert  # noqa: E402
from pncp_collector.models import AuditVerdict  # noqa: E402

DIR = Path("data/export/fase8/b3")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    keymap = json.loads((DIR / "keymap.json").read_text(encoding="utf-8"))
    rows = []
    for path in sorted(DIR.glob("out_B3-*.csv")):
        for r in read(path):
            rid = (r.get("id") or "").strip()
            k = keymap[rid]
            row = empty_row("B3", rid, path)
            row.update(
                compra_key=k["key"][0], numero_item=k["key"][1], sequencial_resultado=k["key"][2],
                documento_id=k["documento_id"], extracted_index=k["extracted_index"],
                stratum=k["stratum"], weight=Decimal("1"), obs=clean(r.get("obs")),
                details={"categoria": k["category"], "codigo_catalogo": str(k["codigo_catalogo"]) if k["codigo_catalogo"] else None},
            )
            row.update({q: (r.get(q) or "").strip().lower() or None for q in QUESITOS})
            rows.append(row)
    missing = sorted(set(keymap) - {r["row_id"] for r in rows})
    if missing:
        print("AVISO: sem veredito", missing)
    rates(rows, "B3 (linhas que as correcoes mudaram)")
    for part in ("virgula_deslocada", "total_como_unitario", "fornecedor+lote"):
        rates([r for r in rows if part in r["stratum"]], f"  {part}")
    if args.dry_run:
        print("dry-run: nada gravado")
        return
    with build_session_factory(build_engine(settings))() as session:
        upsert(session, AuditVerdict, rows)
        session.commit()
    print(f"gravadas {len(rows)} linhas em audit_verdicts (audit B3)")


if __name__ == "__main__":
    main()
