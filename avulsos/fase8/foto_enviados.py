"""Fase 8, entrega 3: foto dos arquivos com lote enviado desde um horario (chave, lote,
estado, tentativas), para comparar antes e depois da retomada. So leitura.

    uv run python avulsos/fase8/foto_enviados.py "2026-12-08 22:16" data/export/fase8/enviados_antes.json
    uv run python avulsos/fase8/foto_enviados.py "2026-12-08 22:16" data/export/fase8/enviados_depois.json data/export/fase8/enviados_antes.json
"""
import json
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    select documento_tipo, documento_id, sequencial_documento, batch_name, status, attempts
    from file_extractions where batch_name is not null and updated_at >= cast(:since as timestamptz)
    """
)
with build_engine(settings).connect() as conn:
    rows = {f"{r[0]}|{r[1]}|{r[2]}": {"batch": r[3], "status": r[4], "attempts": r[5]} for r in conn.execute(SQL, {"since": sys.argv[1]})}
Path(sys.argv[2]).write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
print(len(rows), "arquivos;", dict(Counter(r["status"] for r in rows.values())), "lotes", len({r["batch"] for r in rows.values()}))
if len(sys.argv) > 3:
    before = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    sent_before = {k: v for k, v in before.items() if v["status"] == "enviado"}
    same = sum(1 for k, v in sent_before.items() if rows.get(k, {}).get("batch") == v["batch"])
    resent = sum(1 for k, v in sent_before.items() if k in rows and rows[k]["batch"] != v["batch"])
    print(f"dos {len(sent_before)} enviados antes da queda: mesmo lote {same}, reenviados em outro lote {resent}")
