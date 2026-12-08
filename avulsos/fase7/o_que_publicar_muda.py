"""Fase 7: o que a `publicar` mudaria agora em `export_rows` e `price_status`, linha a
linha, sem gravar. Serve para ver se o piloto de uma categoria mexeu nas ativas.

    uv run python avulsos/fase7/o_que_publicar_muda.py
"""
from rich.console import Console
from sqlalchemy import select

from pncp_collector.models import ExportRow, PriceStatus
from pncp_collector.stage_db import _content_columns, _same
from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.publicar import PublicarStage

KEY = ("compra_key", "numero_item", "sequencial_resultado")


def diff(repo, model, rows):
    columns = _content_columns(model)
    current = {tuple(r[:3]): dict(zip(columns, r[3:])) for r in repo.session.execute(select(*(getattr(model, k) for k in KEY), *(getattr(model, c) for c in columns)))}
    seen = set()
    for row in rows:
        key = tuple(row[k] for k in KEY)
        seen.add(key)
        old = current.get(key)
        if old is None:
            print(f"  {model.__tablename__} NOVA {key}: {row.get('category')} {row.get('status', '')} {row.get('reason', '')}")
            continue
        changed = [(c, old[c], row.get(c)) for c in columns if not _same(row.get(c), old[c])]
        if changed:
            print(f"  {model.__tablename__} MUDA {key}: " + "; ".join(f"{c}: {a!r} -> {b!r}" for c, a, b in changed)[:600])
    for key in set(current) - seen:
        print(f"  {model.__tablename__} SAI {key}: {current[key].get('category')}")


def main():
    context = StageContext(console=Console(quiet=True))
    scope = build_scope(context)
    stage = PublicarStage(context)
    with context.repository_factory() as repo:
        outcomes = stage.outcomes(repo, scope)
        diff(repo, PriceStatus, [o.status_row() for o in outcomes])
        diff(repo, ExportRow, [o.row for o in outcomes if o.row is not None])


if __name__ == "__main__":
    main()
