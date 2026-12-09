"""Fase 8, item 3 da lista (pergunta do Diego: "sim" ao teste de ~US$ 0,65): rele com o
pedido novo (PROMPT_VERSION 2) 300 documentos de pedido antigo que estao atras de linha
publicada, e mede quantos precos mudam.

    uv run python avulsos/fase8/releitura_teste.py escolher   # sorteio + foto "antes" (so leitura)
    uv run python avulsos/fase8/releitura_teste.py enviar     # marca reread e envia so esses (pago)
    uv run python avulsos/fase8/releitura_teste.py coletar    # recolhe o lote e passa o conferidor
    # depois: atualizar --so casar, --so codificar, --so publicar
    uv run python avulsos/fase8/releitura_teste.py comparar   # antes x depois

O envio e o recolhimento abrem rodadas `etapa:pdfs` (o gasto entra no teto). Nada alem
dos 300 e enviado: a etapa `pdfs` do `atualizar` nao roda aqui.
"""
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from rich.console import Console
from sqlalchemy import text

from pncp_collector.file_rules import PDF_EXTS, TEXT_EXTS
from pncp_collector.files import ExtractionChecker, ItemExtractor, local_path
from pncp_collector.models import FileExtraction
from pncp_collector.stages import StageContext
from pncp_collector.stages.pdfs import DEFAULT_FILE_COST, route_weight

N = 300
REASON = "teste_fase8"
OUT = Path("data/export/fase8/releitura")
console = Console()
context = StageContext(console=console)
config = context.config


def _json(value):
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def load() -> dict:
    return json.loads((OUT / "antes.json").read_text(encoding="utf-8"))


def keys_of(snapshot: dict) -> list[tuple[str, str, int]]:
    return [tuple(d["key"]) for d in snapshot["docs"]]


ROWS_SQL = """
    select compra_key, numero_item, sequencial_resultado, category, valor_homologado, quantidade,
           price_check, match_method, match_confidence, documento_id, extracted_index,
           valor_unitario_pdf, quantidade_pdf, warnings, codigo_catalogo, fornecedor
      from export_rows where compra_key = any(:c)
"""
STATUS_SQL = "select compra_key, numero_item, sequencial_resultado, status, reason from price_status where compra_key = any(:c)"


def state(conn, compras: list[str]) -> dict:
    rows = {f"{r[0]}|{r[1]}|{r[2]}": dict(r._mapping) for r in conn.execute(text(ROWS_SQL), {"c": compras})}
    status = {f"{r[0]}|{r[1]}|{r[2]}": [r[3], r[4]] for r in conn.execute(text(STATUS_SQL), {"c": compras})}
    return {"rows": rows, "status": status}


def escolher() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with context.repository_factory() as repo:
        conn = repo.session
        candidates = conn.execute(text(
            """
            select distinct e.documento_tipo, e.documento_id, e.sequencial_documento, a.file_ext, a.storage_key,
                   md5(e.documento_id || '|' || e.sequencial_documento) h
              from export_rows r
              join file_extractions e on e.documento_tipo = r.documento_tipo and e.documento_id = r.documento_id
                   and e.sequencial_documento = r.sequencial_documento
              join arquivos a on a.documento_tipo = e.documento_tipo and a.documento_id = e.documento_id
                   and a.sequencial_documento = e.sequencial_documento
             where e.status = 'ok' and coalesce(e.checks->>'prompt', '1') = '1'
               and coalesce(e.empty_reason, '') <> 'ilegivel' and not (e.checks ? 'reread_failed')
               and a.download_status = 'ok'
             order by h
            """)).all()
        print(f"candidatos: {len(candidates)}")
        chosen, missing = [], 0
        for tipo, doc, seq, ext, storage, _ in candidates:
            if (ext or "").lower() not in PDF_EXTS | TEXT_EXTS:
                continue
            if not local_path(config, storage or "").exists():
                missing += 1
                continue
            chosen.append((tipo, doc, seq))
            if len(chosen) >= N:
                break
        print(f"escolhidos {len(chosen)}; sem arquivo local pulados {missing}")
        docs = []
        for tipo, doc, seq in chosen:
            e = conn.get(FileExtraction, (tipo, doc, seq))
            docs.append({"key": [tipo, doc, seq], "items": e.items, "supplier_ni": e.supplier_ni, "checks": e.checks})
        compras = sorted({r[0] for r in conn.execute(text(
            "select distinct compra_key from export_rows where documento_id = any(:d)"), {"d": [d[1] for d in chosen]})})
        snap = {"docs": docs, "compras": compras} | state(conn, compras)
    (OUT / "antes.json").write_text(json.dumps(snap, ensure_ascii=False, default=_json), encoding="utf-8")
    cats = Counter(r["category"] for r in snap["rows"].values() if r["documento_id"] in {d[1] for d in chosen})
    print(f"compras {len(compras)}; linhas publicadas nessas compras {len(snap['rows'])}; ligadas aos escolhidos {dict(cats)}")


def enviar() -> None:
    snap = load()
    keys = keys_of(snap)
    with context.repository_factory() as repo:
        for tipo, doc, seq in keys:
            e = repo.session.get(FileExtraction, (tipo, doc, seq))
            if (e.checks or {}).get("prompt") not in (None, 1, "1") or e.status != "ok":
                continue
            e.checks = dict(e.checks or {}) | {"reread": REASON}
        repo.session.commit()
        rows = repo.select_files_to_extract(max_attempts=config.extraction_max_attempts, only=set(keys))
        unit = repo.average_cost(FileExtraction, DEFAULT_FILE_COST)
        plan = [(row, row.route(config.extraction_max_attempts)) for row in rows]
        estimate = sum(unit * route_weight(route) for _, route in plan)
        print(f"a enviar {len(plan)} arquivos; estimado US$ {estimate:.3f} (unidade {unit:.5f})")
        if estimate > 1.0:
            sys.exit("estimativa acima de US$ 1: parado")
        run_id = repo.start_run("etapa:pdfs")
    prices = {id(row): unit * route_weight(route) for row, route in plan}
    accrued = [0.0]

    def note(batch) -> None:
        accrued[0] += sum(prices.get(id(row), 0.0) for row in batch)
        with context.repository_factory() as repo:
            repo.note_run_cost(run_id, accrued[0])

    sent = ItemExtractor(config, console, repository_factory=context.repository_factory).submit_batches(
        rows=[row for row, _ in plan], on_batch=note)
    with context.repository_factory() as repo:
        repo.finish_run(run_id, {"processed": 0, "waiting": sent.sent, "failed": sent.errors, "cost_usd": round(accrued[0], 6),
                                 "details": {"sent": {"files": sent.sent, "batches": len(sent.batches),
                                                      "estimated_usd": round(accrued[0], 4), "teste": REASON}}})
    print(f"enviados {sent.sent}, erros {sent.errors}, lotes {len(sent.batches)}, US$ {accrued[0]:.3f}")


def coletar() -> None:
    extractor = ItemExtractor(config, console, repository_factory=context.repository_factory)
    with context.repository_factory() as repo:
        waiting = sum(len(files) for files in repo.pending_batches().values())
        print(f"em lote: {waiting}")
        if not waiting:
            return
        run_id = repo.start_run("etapa:pdfs")
    stats = extractor.collect_batches()
    checked = ExtractionChecker(config, console, repository_factory=context.repository_factory).run()
    with context.repository_factory() as repo:
        left = sum(len(files) for files in repo.pending_batches().values())
        repo.finish_run(run_id, {"processed": stats.extracted, "waiting": left, "failed": stats.errors, "cost_usd": 0,
                                 "details": {"collected": {"files": stats.selected, "items": stats.items,
                                                           "actual_cost_usd": round(stats.cost_usd, 4)},
                                             "checked": {"files": checked.checked}}})
    print(f"recolhidos {stats.extracted}, erros {stats.errors}, ainda em lote {left}, custo real US$ {stats.cost_usd:.4f}")


def _num(value):
    return None if value is None else round(float(value), 2)


def comparar() -> None:
    snap = load()
    keys = keys_of(snap)
    docs_before = {tuple(d["key"]): d for d in snap["docs"]}
    with context.repository_factory() as repo:
        conn = repo.session
        after = state(conn, snap["compras"])
        reread = Counter()
        supplier = Counter()
        items_delta = []
        for key in keys:
            e = conn.get(FileExtraction, key)
            checks = e.checks or {}
            if checks.get("reread_failed"):
                reread["falhou"] += 1
            elif str(checks.get("prompt")) == "2":
                reread["relido"] += 1
                before = docs_before[key]
                supplier[(bool(before["supplier_ni"]), bool(e.supplier_ni))] += 1
                items_delta.append((len(before["items"] or []), len(e.items or [])))
            elif checks.get("reread"):
                reread["ainda_marcado"] += 1
            else:
                reread["outro"] += 1
        cost = conn.execute(text(
            "select sum(cost_usd) from file_extractions where documento_id = any(:d) and checks->>'prompt' = '2'"),
            {"d": [k[1] for k in keys]}).scalar()
    print("documentos:", dict(reread), "custo real das leituras US$", cost)
    print("fornecedor do documento (antes tinha, depois tem):", dict(supplier))
    more = sum(1 for a, b in items_delta if b > a)
    less = sum(1 for a, b in items_delta if b < a)
    print(f"itens: mais linhas {more}, menos {less}, igual {len(items_delta) - more - less}; total {sum(a for a, _ in items_delta)} -> {sum(b for _, b in items_delta)}")
    rb, ra = snap["rows"], after["rows"]
    sb, sa = snap["status"], after["status"]
    gone = sorted(set(rb) - set(ra))
    new = sorted(set(ra) - set(rb))
    both = set(rb) & set(ra)
    price = [k for k in both if _num(rb[k]["valor_homologado"]) != _num(ra[k]["valor_homologado"])]
    qty = [k for k in both if _num(rb[k]["quantidade"]) != _num(ra[k]["quantidade"])]
    check = Counter((rb[k]["price_check"], ra[k]["price_check"]) for k in both if rb[k]["price_check"] != ra[k]["price_check"])
    method = Counter((rb[k]["match_method"], ra[k]["match_method"]) for k in both if rb[k]["match_method"] != ra[k]["match_method"])
    code = [k for k in both if rb[k]["codigo_catalogo"] != ra[k]["codigo_catalogo"]]
    print(f"linhas publicadas nas {len(snap['compras'])} compras: {len(rb)} -> {len(ra)}; sairam {len(gone)}, entraram {len(new)}")
    print(f"mesma linha: preco mudou {len(price)}, quantidade mudou {len(qty)}, codigo mudou {len(code)}")
    print("conferencia de preco (antes, depois):", dict(check.most_common(12)))
    print("metodo (antes, depois):", dict(method.most_common(12)))
    print("motivo de quem saiu:", dict(Counter(tuple(sa.get(k) or ["?"]) for k in gone).most_common(10)))
    print("de onde veio quem entrou:", dict(Counter(tuple(sb.get(k) or ["novo"]) for k in new).most_common(10)))
    changes = {"gone": {k: [rb[k], sa.get(k)] for k in gone}, "new": {k: [sb.get(k), ra[k]] for k in new},
               "price": {k: [rb[k], ra[k]] for k in price}, "qty": {k: [rb[k], ra[k]] for k in qty}}
    (OUT / "mudancas.json").write_text(json.dumps(changes, ensure_ascii=False, default=_json, indent=1), encoding="utf-8")
    print("detalhe em", OUT / "mudancas.json")


{"escolher": escolher, "enviar": enviar, "coletar": coletar, "comparar": comparar}[sys.argv[1]]()
