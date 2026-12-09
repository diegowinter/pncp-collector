"""Fase 8, entrega 3: as ultimas rodadas de `collection_runs` de uma etapa, para conferir a
interrupcao ao vivo. So leitura.

    uv run python avulsos/fase8/rodadas.py capas 5
"""
import sys

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    select id, started_at, finished_at, stats
    from collection_runs where dataset = :dataset order by id desc limit :n
    """
)

name, count = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 5
with build_engine(settings).connect() as conn:
    for row in conn.execute(SQL, {"dataset": f"etapa:{name}", "n": count}):
        stats = row.stats or {}
        short = {k: stats.get(k) for k in ("processed", "waiting", "failed", "cost_usd", "stopped", "pending_before") if k in stats}
        details = stats.get("details") or {}
        print(row.id, row.started_at, row.finished_at, short, {k: details[k] for k in list(details)[:6]})
