"""Carrega os vereditos da auditoria de 2026-12-05 na tabela `audit_verdicts` (fase 0 do plano).

Le os CSV que os subagentes gravaram (`out_B*.csv`, `out_A*.csv`, `out_A*_itens.csv`,
`out_C*.csv`), religa cada linha ao preco e ao documento pelos `*_keymap.pkl` e pelo
`scripts/rows.pkl`, e grava. Os arquivos estao em `data/` (fora do git): so existem no PC
onde a auditoria rodou. Depois desta carga a fonte e o banco.

Idempotente: grava pela chave (audit, row_id); rodar de novo so regrava as mesmas linhas.

    uv run python avulsos/auditoria/carrega_vereditos.py --dry-run
    uv run python avulsos/auditoria/carrega_vereditos.py

Estrato e peso de B: a mesma funcao `strat` de `tallyB.py`; peso = populacao do estrato
nas linhas entregues / amostra do estrato, para a conta ponderada sair de uma consulta.
"""

from __future__ import annotations

import argparse
import csv
import pickle
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from pncp_collector.config import settings
from pncp_collector.db import build_engine, build_session_factory, upsert
from pncp_collector.models import AuditVerdict

ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = ROOT / "data" / "export" / "auditoria_2026-12-05"
JUDGE = "claude-sonnet-subagente"
QUESITOS = ("escopo", "casamento", "preco", "codigo", "enriquecida", "linha")
A_COUNTS = (
    "paginas", "itens_no_pdf", "itens_extraidos", "faltando", "inventados",
    "erros_valor", "erros_qtd", "erros_desc", "erros_numero",
)


def strat(x: dict) -> str:
    """Estrato da amostra B (copia de tallyB.py)."""
    m = x["m"]["method"]
    if not x["it"]:
        return "capa"
    if m.startswith("modelo:"):
        return "modelo"
    if m == "fornecedor+numero":
        return "forn+numero"
    if m in ("preco+numero", "preco+descricao", "lote", "fornecedor+lote"):
        return "sem_fornecedor/lote"
    if "item_unico" in m or "quantidade" in m:
        return "unico/quantidade"
    if m == "fornecedor+preco+descricao":
        return "forn+preco+descricao"
    return "forn+preco+numero"


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        rows = list(reader)
    last = reader.fieldnames[-1]
    for row in rows:
        # `;` dentro da ultima coluna (obs) vira campo a mais: volta para a obs
        extra = row.pop(None, None)
        if extra:
            row[last] = ";".join([row.get(last) or "", *extra])
    return rows


def judged_at(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def number(value: str | None) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def empty_row(audit: str, row_id: str, path: Path) -> dict:
    row = {c.name: None for c in AuditVerdict.__table__.columns if c.name not in ("collected_at", "updated_at")}
    row.update(audit=audit, row_id=row_id, judged_by=JUDGE, judged_at=judged_at(path))
    return row


def price_and_document(x: dict) -> dict:
    o, m = x["o"], x["m"]
    return {
        "compra_key": o["compra_key"],
        "numero_item": o["numero_item"],
        "sequencial_resultado": o["seq"],
        "documento_tipo": m["documento_tipo"],
        "documento_id": m["documento_id"],
        "sequencial_documento": m["sd"],
        "extracted_index": m["idx"],
    }


def build_rows(audit_dir: Path) -> tuple[list[dict], list[str]]:
    delivered = pickle.load((audit_dir / "scripts" / "rows.pkl").open("rb"))
    keymap = {n: pickle.load((audit_dir / f"{n}_keymap.pkl").open("rb")) for n in "ABC"}
    rows: list[dict] = []
    problems: list[str] = []

    # B: linhas entregues, seis quesitos, estrato e peso
    population = Counter(strat(x) for x in delivered)
    judged = []
    for path in sorted(audit_dir.glob("out_B*.csv")):
        for r in read(path):
            if r.get("id") in keymap["B"]:
                judged.append((r, delivered[keymap["B"][r["id"]]], path))
            else:
                problems.append(f"{path.name}: id {r.get('id')!r} fora do keymap")
    sample = Counter(strat(x) for _, x, _ in judged)
    for r, x, path in judged:
        stratum = strat(x)
        row = empty_row("B", r["id"], path)
        row.update(price_and_document(x))
        row.update({q: (r.get(q) or "").strip().lower() or None for q in QUESITOS})
        row.update(
            stratum=stratum,
            weight=Decimal(population[stratum]) / Decimal(sample[stratum]),
            obs=clean(r.get("obs")),
            details={"grupo_plaseg": x["r"]["Grupo PLASEG"], "codigo_catalogo": x["r"]["Codigo CATMAT/CATSER"]},
        )
        rows.append(row)

    # A: um veredito por PDF; os erros por item vao em details.itens
    item_errors: dict[str, list[dict]] = {}
    for path in sorted(audit_dir.glob("out_A?_itens.csv")):
        for r in read(path):
            item_errors.setdefault(r["doc"], []).append({k: clean(v) for k, v in r.items() if k != "doc"})
    for path in sorted(audit_dir.glob("out_A?.csv")):
        for r in read(path):
            if r.get("doc") not in keymap["A"]:
                problems.append(f"{path.name}: doc {r.get('doc')!r} fora do keymap")
                continue
            tipo, documento_id, sequencial = keymap["A"][r["doc"]]
            details = {k: clean(v) for k, v in r.items() if k not in ("doc", "obs")}
            details.update({k: number(r.get(k)) for k in A_COUNTS})
            details["itens"] = item_errors.get(r["doc"], [])
            row = empty_row("A", r["doc"], path)
            row.update(
                documento_tipo=tipo,
                documento_id=documento_id,
                sequencial_documento=sequencial,
                obs=clean(r.get("obs")),
                details=details,
            )
            rows.append(row)

    # C: contratos casados so pela capa; o veredito vai em details.veredito
    for path in sorted(audit_dir.glob("out_C?.csv")):
        for r in read(path):
            if r.get("id") not in keymap["C"]:
                problems.append(f"{path.name}: id {r.get('id')!r} fora do keymap")
                continue
            x = delivered[keymap["C"][r["id"]]]
            row = empty_row("C", r["id"], path)
            row.update(price_and_document(x))
            row.update(
                stratum=x["m"]["method"],
                obs=clean(r.get("obs")),
                details={k: clean(v) for k, v in r.items() if k not in ("id", "obs")},
            )
            rows.append(row)
    return rows, problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="so conta; nao grava")
    parser.add_argument("--dir", type=Path, default=AUDIT_DIR)
    args = parser.parse_args()

    rows, problems = build_rows(args.dir)
    print("linhas por auditoria:", dict(sorted(Counter(r["audit"] for r in rows).items())))
    b = [r for r in rows if r["audit"] == "B"]
    strata = Counter(r["stratum"] for r in b)
    print("B por estrato (amostra, peso):", {s: (n, round(float(next(r["weight"] for r in b if r["stratum"] == s)), 2)) for s, n in strata.items()})
    print("B, soma dos pesos (linhas entregues com linha de PDF):", round(float(sum(r["weight"] for r in b))))
    for problem in problems:
        print("AVISO:", problem)
    if args.dry_run:
        print("dry-run: nada gravado")
        return
    factory = build_session_factory(build_engine(settings))
    with factory() as session:
        upsert(session, AuditVerdict, rows)
        session.commit()
    print(f"gravadas {len(rows)} linhas em audit_verdicts")


if __name__ == "__main__":
    main()
