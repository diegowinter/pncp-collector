"""Piloto: outro modelo do Gemini contra o gabarito que ja esta em `file_extractions`.

Reenvia, em lote, arquivos ja lidos pelo modelo de producao e compara item a item.
Nao grava nada no banco. Estado e respostas em data/piloto_modelo/<modelo>/.

    uv run python scripts/piloto_comparar_modelo.py validar  --modelo gemini-2.5-flash-lite
    uv run python scripts/piloto_comparar_modelo.py enviar   --modelo gemini-2.5-flash-lite --n 200
    uv run python scripts/piloto_comparar_modelo.py conferir --modelo gemini-2.5-flash-lite

`--resolucao low` manda as paginas com metade dos tokens (280 em vez de 560).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics as st
import unicodedata
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import Settings
from pncp_collector.db import build_engine
from pncp_collector.file_rules import (
    EXTRACTION_PROMPT,
    EXTRACTION_SCHEMA,
    GEMINI_PRICES_USD_PER_MTOK,
    parse_extraction,
)
from pncp_collector.files import local_path
from pncp_collector.gemini import GeminiClient, generate_result

#: modelos que nao aceitam `thinkingLevel` (o pensamento ja vem desligado)
NO_THINKING_LEVEL = ("gemini-2.5",)


RESOLUTION: str | None = None  # --resolucao low|medium|high (None = padrao da API, medium)


def out_dir(model: str) -> Path:
    return Path("data/piloto_modelo") / (f"{model}-{RESOLUTION}" if RESOLUTION else model)


def client(cfg: Settings, model: str) -> GeminiClient:
    level = None if model.startswith(NO_THINKING_LEVEL) else cfg.gemini_thinking_level
    return GeminiClient(
        cfg.gemini_api_key or "",
        model=model,
        thinking_level=level,
        resolution=RESOLUTION,
        max_output_tokens=cfg.gemini_max_output_tokens,
    )


def sample(cfg: Settings, n: int) -> list[dict]:
    """Arquivos do gabarito lidos em lote com o pedido compacto, ordem estavel."""
    sql = text(
        """
        select a.documento_tipo, a.documento_id, a.sequencial_documento, a.tipo_documento_nome,
               a.storage_key, e.items, e.supplier_ni, e.input_tokens, e.output_tokens, e.model
          from arquivos a join file_extractions e
            using (documento_tipo, documento_id, sequencial_documento)
         where e.status = 'ok' and e.batch_name is not null and e.attempts = 1
         order by md5(a.documento_id || '|' || a.sequencial_documento)
         limit :n
        """
    )
    with build_engine(cfg).connect() as conn:
        return [dict(r._mapping) for r in conn.execute(sql, {"n": n})]


def key_of(row: dict) -> str:
    return f"{row['documento_tipo']}|{row['documento_id']}|{row['sequencial_documento']}"


def toks(value: str | None) -> set[str]:
    s = unicodedata.normalize("NFKD", (value or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{2,}", s))


def match_items(ref: list[dict], new: list[dict]) -> list[tuple[dict, dict | None]]:
    """Para cada item do gabarito, o item mais parecido do outro modelo (cada um usado
    uma vez). Parecido = mesma descricao em termos; o preco desempata."""
    free = list(new)
    pairs = []
    for item in ref:
        rt = toks(item["desc"])
        best, score = None, 0.0
        for cand in free:
            ct = toks(cand["desc"])
            s = len(rt & ct) / (len(rt | ct) or 1)
            if item.get("vu") is not None and cand.get("vu") is not None and abs(item["vu"] - cand["vu"]) <= 0.011:
                s += 0.5
            if s > score:
                best, score = cand, s
        if best is not None and score >= 0.5:
            free.remove(best)
        else:
            best = None
        pairs.append((item, best))
    return pairs


def same(a: float | None, b: float | None) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 0.011)


def validar(cfg: Settings, model: str) -> None:
    row = sample(cfg, 1)[0]
    with client(cfg, model) as gem:
        body = gem.batch_request(local_path(cfg, row["storage_key"]).read_bytes(), EXTRACTION_PROMPT, EXTRACTION_SCHEMA)
        response = gem._send("POST", f"/v1beta/models/{model}:generateContent", json=body)
    result = generate_result(response.json(), model)
    print("fim:", result.status, "| tokens:", result.input_tokens, result.output_tokens, result.thought_tokens)
    print("gabarito:", row["input_tokens"], row["output_tokens"], "itens", len(row["items"]))
    print("itens agora:", len(parse_extraction(result.text).itens))


def enviar(cfg: Settings, model: str, n: int) -> None:
    folder = out_dir(model)
    folder.mkdir(parents=True, exist_ok=True)
    rows = sample(cfg, n)
    jsonl = folder / "pedidos.jsonl"
    with client(cfg, model) as gem:
        with jsonl.open("w", encoding="utf-8") as fh:
            for row in rows:
                pdf = local_path(cfg, row["storage_key"]).read_bytes()
                request = gem.batch_request(pdf, EXTRACTION_PROMPT, EXTRACTION_SCHEMA)
                fh.write(json.dumps({"key": key_of(row), "request": request}) + "\n")
        name = gem.create_batch(gem.upload_jsonl(jsonl, f"pncp-piloto-{model}"), f"pncp-piloto-{model}")
    jsonl.unlink()
    (folder / "job.json").write_text(json.dumps({"name": name, "rows": rows}, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "arquivos enviados em", name)


def conferir(cfg: Settings, model: str) -> None:
    folder = out_dir(model)
    state = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    rows = {key_of(r): r for r in state["rows"]}
    saved = folder / "respostas.json"
    if saved.exists():
        answers = json.loads(saved.read_text(encoding="utf-8"))
    else:
        with client(cfg, model) as gem:
            batch = gem.get_batch(state["name"])
            print("estado:", batch.state, "| done:", batch.done)
            if not batch.succeeded:
                print(batch.error or "ainda nao terminou")
                return
            answers = {}
            for key, result, error in gem.batch_results(batch.responses_file):
                answers[key] = (
                    {"error": error}
                    if result is None
                    else {"text": result.text, "status": result.status, "in": result.input_tokens,
                          "out": result.output_tokens, "th": result.thought_tokens}
                )
        saved.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")

    price_new = GEMINI_PRICES_USD_PER_MTOK[model]
    files = errors = same_count = same_supplier = 0
    ref_items = found = extra = vu_ok = qtd_ok = marca_ref = marca_both = 0
    sims, t_in, t_out, r_in, r_out = [], 0, 0, 0, 0
    worst = []
    by_type: dict[str, list[float]] = {}
    for key, row in rows.items():
        answer = answers.get(key) or {"error": "sem resposta"}
        if "error" in answer:
            errors += 1
            print("ERRO", key, answer["error"][:150])
            continue
        t_in += answer["in"]
        t_out += answer["out"] + answer["th"]
        r_in += row["input_tokens"]
        r_out += row["output_tokens"]
        by_type.setdefault(row["tipo_documento_nome"], []).append(
            (answer["in"] * price_new[0] + (answer["out"] + answer["th"]) * price_new[1]) / 2e6
        )
        try:
            new = parse_extraction(answer["text"])
        except ValueError as exc:
            errors += 1
            print("ERRO", key, str(exc)[:100], answer["status"])
            continue
        files += 1
        ref = row["items"]
        same_count += len(ref) == len(new.itens)
        same_supplier += (row["supplier_ni"] or "") == (new.fornecedor or "")
        pairs = match_items(ref, new.itens)
        hit = [(a, b) for a, b in pairs if b is not None]
        ref_items += len(ref)
        found += len(hit)
        extra += len(new.itens) - len(hit)
        for a, b in hit:
            vu_ok += same(a.get("vu"), b.get("vu"))
            qtd_ok += same(a.get("qtd"), b.get("qtd"))
            marca_ref += bool(a.get("marca"))
            marca_both += bool(a.get("marca")) and bool(b.get("marca"))
            ta, tb = toks(a["desc"]), toks(b["desc"])
            sims.append(len(ta & tb) / (len(ta | tb) or 1))
        if len(ref) != len(new.itens):
            worst.append((abs(len(ref) - len(new.itens)), key, len(ref), len(new.itens)))
    print(f"\narquivos comparados: {files} | erros: {errors}")
    print(f"mesma quantidade de itens: {same_count}/{files} ({same_count / files:.0%})")
    print(f"mesmo fornecedor do documento: {same_supplier}/{files} ({same_supplier / files:.0%})")
    print(f"itens do gabarito: {ref_items} | achados: {found} ({found / ref_items:.1%}) | a mais no modelo novo: {extra}")
    print(f"nos achados: valor unitario igual {vu_ok / found:.1%} | quantidade igual {qtd_ok / found:.1%}")
    print(f"descricao: semelhanca mediana {st.median(sims):.2f} | identica (>=0.95) {sum(s >= 0.95 for s in sims) / len(sims):.0%} | bem diferente (<0.7) {sum(s < 0.7 for s in sims) / len(sims):.0%}")
    print(f"marca: gabarito tem em {marca_ref}; o novo tambem em {marca_both} ({marca_both / max(1, marca_ref):.0%})")
    print(f"tokens novo: entrada {t_in:,} saida {t_out:,} | gabarito: entrada {r_in:,} saida {r_out:,}")
    old = GEMINI_PRICES_USD_PER_MTOK[next(iter(rows.values()))["model"]]
    print(f"custo em lote destes arquivos: novo US$ {(t_in * price_new[0] + t_out * price_new[1]) / 2e6:.4f} | gabarito US$ {(r_in * old[0] + r_out * old[1]) / 2e6:.4f}")
    for name, costs in sorted(by_type.items()):
        print(f"  {name}: {len(costs)} arquivos, US$ {st.mean(costs):.5f} por arquivo em lote")
    for diff, key, a, b in sorted(worst, reverse=True)[:8]:
        print(f"  quantidade diferente: {key}  gabarito {a} x novo {b}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("acao", choices=["validar", "enviar", "conferir"])
    parser.add_argument("--modelo", required=True)
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--resolucao", choices=["low", "medium", "high"])
    args = parser.parse_args()
    RESOLUTION = args.resolucao
    settings = Settings()
    if args.acao == "validar":
        validar(settings, args.modelo)
    elif args.acao == "enviar":
        enviar(settings, args.modelo, args.n)
    else:
        conferir(settings, args.modelo)
