"""Piloto do modo de lote do Gemini (metade do preco) para a extracao de itens da fase 6.

O lote so existe na API `generateContent` (a `interactions`, usada em gemini.py, nao tem).
Reenvia arquivos JA extraidos na chamada avulsa, para comparar itens e tokens.

    uv run python scripts/piloto_lote_gemini.py validar          # 1 chamada avulsa no formato do lote
    uv run python scripts/piloto_lote_gemini.py enviar --n 60    # monta o JSONL, sobe e cria o lote
    uv run python scripts/piloto_lote_gemini.py conferir         # estado; quando pronto, baixa e compara

Nao grava nada no banco. Estado e resultados em data/piloto_lote/.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

import httpx
from sqlalchemy import text

from pncp_collector.config import Settings
from pncp_collector.db import build_engine
from pncp_collector.file_rules import EXTRACTION_PROMPT, EXTRACTION_SCHEMA, parse_extraction
from pncp_collector.files import local_path

BASE = "https://generativelanguage.googleapis.com"
OUT = Path("data/piloto_lote")
PRICE_IN, PRICE_OUT = 0.30, 2.50  # gemini-3.5-flash-lite, USD por 1M, preco cheio
COMPACT = False  # --compacto: resposta em uma linha, sem campos nulos, teto de saida maior
COMPACT_RULE = (
    "\nFormato: JSON minificado, em uma unica linha, sem espacos nem quebras de linha "
    "entre os elementos. Omita as chaves cujo valor seria null."
)
COMPACT_MAX_OUTPUT = 64000


def request_body(pdf: bytes, settings: Settings) -> dict:
    return {
        "contents": [
            {
                "parts": [
                    {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf).decode()}},
                    {"text": EXTRACTION_PROMPT + (COMPACT_RULE if COMPACT else "")},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": EXTRACTION_SCHEMA,
            "maxOutputTokens": COMPACT_MAX_OUTPUT if COMPACT else settings.gemini_max_output_tokens,
            "thinkingConfig": {"thinkingLevel": settings.gemini_thinking_level},
        },
    }


def sample(settings: Settings, n: int) -> list[dict]:
    """Metade atas, metade contratos, entre os ja extraidos com sucesso; ordem estavel."""
    sql = text(
        """
        select * from (
          select a.documento_tipo, a.documento_id, a.sequencial_documento, a.storage_key,
                 a.size_bytes, e.item_count, e.input_tokens, e.output_tokens,
                 row_number() over (partition by a.documento_tipo
                                    order by md5(a.documento_id || '|' || a.sequencial_documento)) as rn
            from arquivos a join file_extractions e
              using (documento_tipo, documento_id, sequencial_documento)
           where e.status = 'ok' and a.file_ext = 'pdf' and a.size_bytes < 5000000
        ) t where rn <= :half order by documento_tipo, rn
        """
    )
    with build_engine(settings).connect() as conn:
        return [dict(r._mapping) for r in conn.execute(sql, {"half": n // 2})]


def key_of(row: dict) -> str:
    return f"{row['documento_tipo']}|{row['documento_id']}|{row['sequencial_documento']}"


def client(settings: Settings) -> httpx.Client:
    return httpx.Client(timeout=600, headers={"x-goog-api-key": settings.gemini_api_key})


def usage_of(response: dict) -> tuple[int, int, int]:
    u = response.get("usageMetadata") or {}
    return u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0), u.get("thoughtsTokenCount", 0)


def text_of(response: dict) -> str:
    parts = ((response.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def validar(settings: Settings) -> None:
    row = sample(settings, 2)[0]
    body = request_body(local_path(settings, row["storage_key"]).read_bytes(), settings)
    with client(settings) as http:
        r = http.post(f"{BASE}/v1beta/models/{settings.gemini_model}:generateContent", json=body)
    print(r.status_code)
    if r.status_code != 200:
        print(r.text[:1500])
        sys.exit(1)
    data = r.json()
    print("usage:", json.dumps(data.get("usageMetadata"), ensure_ascii=False))
    print("finish:", (data.get("candidates") or [{}])[0].get("finishReason"))
    print("avulsa (interactions):", row["input_tokens"], row["output_tokens"], "itens", row["item_count"])
    print("itens agora:", len(parse_extraction(text_of(data)).itens))


def enviar(settings: Settings, n: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = sample(settings, n)
    path = OUT / "pedidos.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            body = request_body(local_path(settings, row["storage_key"]).read_bytes(), settings)
            fh.write(json.dumps({"key": key_of(row), "request": body}, ensure_ascii=False) + "\n")
    size = path.stat().st_size
    print(f"{len(rows)} pedidos, JSONL de {size / 1e6:.1f} MB")
    with client(settings) as http:
        start = http.post(
            f"{BASE}/upload/v1beta/files",
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": "application/jsonl",
                "Content-Type": "application/json",
            },
            json={"file": {"display_name": "pncp-piloto-lote"}},
        )
        start.raise_for_status()
        up = http.post(
            start.headers["x-goog-upload-url"],
            headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
            content=path.read_bytes(),
        )
        up.raise_for_status()
        file_name = up.json()["file"]["name"]
        print("arquivo:", file_name)
        job = http.post(
            f"{BASE}/v1beta/models/{settings.gemini_model}:batchGenerateContent",
            json={"batch": {"display_name": "pncp-piloto-lote", "input_config": {"file_name": file_name}}},
        )
        print(job.status_code, job.text[:800])
        job.raise_for_status()
    (OUT / "job.json").write_text(
        json.dumps({"job": job.json(), "input_file": file_name, "rows": rows}, ensure_ascii=False, default=str),
        encoding="utf-8",
    )


def conferir(settings: Settings) -> None:
    state = json.loads((OUT / "job.json").read_text(encoding="utf-8"))
    name = state["job"]["name"]
    with client(settings) as http:
        job = http.get(f"{BASE}/v1beta/{name}").json()
        meta = job.get("metadata") or {}
        print("estado:", meta.get("state") or job.get("state"), "| done:", job.get("done"))
        print("criado:", meta.get("createTime"), "| fim:", meta.get("endTime"))
        print("stats:", json.dumps(meta.get("batchStats"), ensure_ascii=False))
        if not job.get("done"):
            return
        (OUT / "job_final.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        if job.get("error"):
            print("erro:", job["error"])
            return
        response = job.get("response") or {}
        out_file = response.get("responsesFile") or (response.get("output") or {}).get("responsesFile")
        if not out_file:
            print("sem arquivo de respostas:", json.dumps(response)[:800])
            return
        raw = http.get(f"{BASE}/download/v1beta/{out_file}:download", params={"alt": "media"})
        raw.raise_for_status()
        (OUT / "respostas.jsonl").write_bytes(raw.content)
    by_key = {key_of(r): r for r in state["rows"]}
    tot = {"in": 0, "out": 0, "sin": 0, "sout": 0, "ok": 0, "err": 0, "same": 0}
    for line in raw.text.splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        row = by_key.get(rec.get("key"), {})
        resp = rec.get("response")
        if not resp:
            tot["err"] += 1
            print("ERRO", rec.get("key"), json.dumps(rec.get("error") or rec, ensure_ascii=False)[:200])
            continue
        tin, tout, tth = usage_of(resp)
        try:
            items = len(parse_extraction(text_of(resp)).itens)
        except ValueError as exc:
            tot["err"] += 1
            print("ERRO", rec.get("key"), exc, (resp.get("candidates") or [{}])[0].get("finishReason"))
            continue
        tot["ok"] += 1
        tot["in"] += tin
        tot["out"] += tout + tth
        tot["sin"] += row.get("input_tokens") or 0
        tot["sout"] += row.get("output_tokens") or 0
        tot["same"] += items == row.get("item_count")
        if items != row.get("item_count"):
            print(f"itens diferentes {rec.get('key')}: lote {items} x avulsa {row.get('item_count')}")
    full = (tot["in"] * PRICE_IN + tot["out"] * PRICE_OUT) / 1e6
    sync = (tot["sin"] * PRICE_IN + tot["sout"] * PRICE_OUT) / 1e6
    print(f"\nok {tot['ok']}  erros {tot['err']}  mesma quantidade de itens {tot['same']}/{tot['ok']}")
    print(f"tokens lote: entrada {tot['in']:,}  saida {tot['out']:,}")
    print(f"tokens avulsa (mesmos arquivos): entrada {tot['sin']:,}  saida {tot['sout']:,}")
    print(f"custo avulsa US$ {sync:.4f} | lote a preco cheio US$ {full:.4f} | lote com 50% US$ {full / 2:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("acao", choices=["validar", "enviar", "conferir"])
    parser.add_argument("--n", type=int, default=60)
    parser.add_argument("--compacto", action="store_true")
    args = parser.parse_args()
    if args.compacto:
        COMPACT = True
        OUT = Path("data/piloto_lote_compacto")
    cfg = Settings()
    {"validar": lambda: validar(cfg), "enviar": lambda: enviar(cfg, args.n), "conferir": lambda: conferir(cfg)}[args.acao]()
