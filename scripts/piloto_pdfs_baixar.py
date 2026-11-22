"""Piloto da fase 6: baixa os arquivos alvo de uma amostra de atas e contratos do recorte.

Amostra deterministica (ordem por md5 do id) de documentos `ok`. Grava os arquivos em
data/piloto_pdfs/ e um manifesto data/piloto_pdfs/manifesto.json. Nao chama LLM.

    uv run python scripts/piloto_pdfs_baixar.py --por-tipo 100
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

OUT = Path("data/piloto_pdfs")

SAMPLE = """
select d.id, d.compra
from (
    select {id_col} id, numero_controle_pncp_compra compra
    from {table}
    where detail_status = 'ok'
      and numero_controle_pncp_compra in (
          select r.compra_key from itens_resultados r
          join itens i using (compra_key, numero_item)
          where r.is_valid and i.predicted_interest >= 0.5)
) d
order by md5(d.id)
limit :n
"""

FILES = """
select documento_tipo, documento_id, sequencial_documento, tipo_documento_nome, titulo, url
from arquivos
where documento_tipo = :tipo and documento_id = any(:ids) and is_target_type
order by documento_id, sequencial_documento
"""


def fetch(client: httpx.Client, row: dict) -> dict:
    name = hashlib.md5(f"{row['documento_id']}|{row['sequencial_documento']}".encode()).hexdigest()
    started = time.perf_counter()
    try:
        r = client.get(row["url"], follow_redirects=True)
        r.raise_for_status()
        path = OUT / f"{row['documento_tipo']}_{name}.bin"
        path.write_bytes(r.content)
        row |= {
            "path": str(path),
            "bytes": len(r.content),
            "content_type": r.headers.get("content-type"),
            "disposition": r.headers.get("content-disposition"),
            "magic": r.content[:8].hex(),
        }
    except Exception as exc:  # piloto: so registra
        row |= {"error": f"{type(exc).__name__}: {exc}"[:200]}
    row["seconds"] = round(time.perf_counter() - started, 2)
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--por-tipo", type=int, default=100)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    with build_engine(settings).connect() as conn:
        for tipo, table, id_col in (
            ("ata", "atas", "numero_controle_pncp_ata"),
            ("contrato", "contratos", "numero_controle_pncp"),
        ):
            docs = conn.execute(
                text(SAMPLE.format(table=table, id_col=id_col)), {"n": args.por_tipo}
            ).all()
            compra = {d.id: d.compra for d in docs}
            for f in conn.execute(text(FILES), {"tipo": tipo, "ids": list(compra)}).mappings():
                rows.append(dict(f) | {"compra_key": compra[f["documento_id"]]})

    with httpx.Client(timeout=120) as client, ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda r: fetch(client, r), rows))
    (OUT / "manifesto.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [d for d in done if "error" not in d]
    print(f"arquivos: {len(done)}  baixados: {len(ok)}  erros: {len(done) - len(ok)}")
    print(f"bytes: {sum(d['bytes'] for d in ok):,}")


if __name__ == "__main__":
    main()
