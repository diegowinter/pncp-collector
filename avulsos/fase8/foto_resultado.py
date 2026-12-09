"""Fase 8, entrega 2: foto das tabelas de resultado (contagem, maior updated_at, md5 do
conteudo sem as colunas de controle), para a rodada repetida. So leitura.

    uv run python avulsos/fase8/foto_resultado.py data/export/fase8/foto_antes.json
    uv run python avulsos/fase8/foto_resultado.py data/export/fase8/foto_depois.json data/export/fase8/foto_antes.json
"""
import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

TABLES = ("export_rows", "price_status", "item_matches", "item_match_status", "description_decisions")
CONTROL = {"updated_at", "collected_at", "run_id", "id"}


def snapshot():
    out = {}
    with build_engine(settings).connect() as conn:
        for table in TABLES:
            cols = [r[0] for r in conn.execute(text(
                "select column_name from information_schema.columns where table_name = :t order by ordinal_position"), {"t": table})]
            if not cols:
                continue
            data = [c for c in cols if c not in CONTROL]
            row_expr = "row(" + ", ".join(f'"{c}"' for c in data) + ")::text"
            md5 = conn.execute(text(f"select md5(string_agg(md5({row_expr}), '' order by md5({row_expr}))) from {table}")).scalar()
            count = conn.execute(text(f"select count(*) from {table}")).scalar()
            last = conn.execute(text(f"select max(updated_at)::text from {table}")).scalar() if "updated_at" in cols else None
            out[table] = {"rows": count, "max_updated_at": last, "md5": md5}
        out["gasto_etapas_hoje"] = float(conn.execute(text(
            "select coalesce(sum((stats->>'cost_usd')::numeric), 0) from collection_runs "
            "where dataset like 'etapa:%' and started_at >= current_date")).scalar())
    return out


def main():
    now = snapshot()
    Path(sys.argv[1]).write_text(json.dumps(now, indent=1), encoding="utf-8")
    for table, value in now.items():
        print(table, value)
    if len(sys.argv) > 2:
        before = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        for table in TABLES:
            if table in now and table in before:
                same = now[table] == before[table]
                print(f"{table}: {'igual' if same else 'MUDOU'} {before[table]['rows']} -> {now[table]['rows']}")
        print(f"gasto do dia: {before['gasto_etapas_hoje']:.4f} -> {now['gasto_etapas_hoje']:.4f}")


if __name__ == "__main__":
    main()
