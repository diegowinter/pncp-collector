"""Fase 4, entrega 7: teste pequeno da leitura, comparado por codigo. PAGO (chamada
avulsa ao Gemini, preco cheio), por isso so roda com `--rodar`; sem ele, imprime o que
faria e a estimativa de custo. Nao grava nada no banco: o resultado vai para
`data/export/fase4/teste_pequeno.json`.

    uv run python avulsos/fase4/teste_pequeno.py            # estimativa
    uv run python avulsos/fase4/teste_pequeno.py --rodar

1. Tres PDFs de mais de 10 paginas, ja lidos inteiros e cuja soma bate com a capa do
   contrato, sao lidos de novo em blocos de 5 paginas. Compara: numero de itens, numeros
   de item, item repetido na quebra de bloco, soma contra a capa.
2. Os documentos da auditoria A com erro de item anotado (`audit_verdicts.details.itens`)
   sao lidos de novo com o pedido ajustado. Para cada erro anotado, o codigo diz se foi
   consertado, se continua, ou se nao da para comparar.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

import psycopg

from pncp_collector import extraction_rules
from pncp_collector.config import settings
from pncp_collector.db import FileRow
from pncp_collector.file_rules import (
    EXTRACTION_PROMPT,
    EXTRACTION_SCHEMA,
    GEMINI_PRICES_USD_PER_MTOK,
    KIND_PDF,
    Route,
    merge_extractions,
    parse_extraction,
)
from pncp_collector.files import ItemExtractor, local_path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "export" / "fase4" / "teste_pequeno.json"
RUN = "--rodar" in sys.argv
ONLY_LONG = "--so-longos" in sys.argv  # repete so a parte 1 (grava em teste_pequeno_longos2.json)
BLOCK = 5
LONG_DOCS = 3

env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
extractor = ItemExtractor(settings)
price_in, price_out = GEMINI_PRICES_USD_PER_MTOK[settings.gemini_model]
spent = {"in": 0, "out": 0}


def plain(text):
    raw = unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode()
    return " ".join(raw.split())


def number(text):
    found = re.fullmatch(r"-?[\d.]+", str(text or "").strip())
    return float(text) if found else None


def near(a, b):
    return a is not None and b is not None and abs(a - b) <= max(0.011, 0.005 * max(abs(a), abs(b)))


def ask(client, pdf, prompt, cap):
    result = client.read_pdf(pdf, prompt, EXTRACTION_SCHEMA, cap)
    spent["in"] += result.input_tokens
    spent["out"] += result.output_tokens + result.thought_tokens
    return result


def file_row(tipo, doc_id, seq, key):
    return FileRow(tipo, doc_id, seq, None, None, "ok", 1, key, "pdf")


# --- 1. documentos longos em blocos ---------------------------------------------------

candidates = con.execute(
    """
    select e.documento_tipo, e.documento_id, e.sequencial_documento, a.storage_key, e.items, e.input_tokens,
           e.output_tokens, c.valor_global
      from file_extractions e
      join arquivos a using (documento_tipo, documento_id, sequencial_documento)
      join contratos c on c.numero_controle_pncp = e.documento_id
     where e.documento_tipo = 'contrato' and e.status = 'ok' and e.item_count between 15 and 120
       and e.checks->>'sum_vs_cover' = 'igual' and e.input_tokens between 7500 and 20000
       and coalesce((e.checks->>'chunks')::int, 1) = 1
     order by md5(e.documento_id) limit 40
    """
).fetchall()
long_docs = []
for tipo, doc_id, seq, key, items, tokens_in, tokens_out, cover in candidates:
    path = local_path(settings, key)
    if not path.exists():
        continue
    try:
        pages = extractor.poppler.pages(path)
    except Exception:  # noqa: BLE001
        continue
    if pages > 10:
        long_docs.append((tipo, doc_id, seq, key, items, pages, tokens_in, tokens_out, float(cover)))
    if len(long_docs) == LONG_DOCS:
        break

# --- 2. documentos da auditoria A com erro de item -------------------------------------

audited = con.execute(
    """
    select v.row_id, v.documento_tipo, v.documento_id, v.sequencial_documento, a.storage_key, v.details->'itens',
           e.items, e.supplier_ni, e.input_tokens, e.output_tokens
      from audit_verdicts v
      join arquivos a using (documento_tipo, documento_id, sequencial_documento)
      join file_extractions e using (documento_tipo, documento_id, sequencial_documento)
     where v.audit = 'A' and jsonb_array_length(coalesce(v.details->'itens', '[]')) > 0
     order by v.row_id
    """
).fetchall()
if ONLY_LONG:
    audited = []
    OUT = OUT.with_name("teste_pequeno_longos2.json")

estimate = 0.0
for *_, pages, tokens_in, tokens_out, _ in long_docs:
    blocks = -(-pages // BLOCK)
    estimate += ((tokens_in + 900 * blocks) * price_in + tokens_out * 1.3 * price_out) / 1e6
for row in audited:
    estimate += ((row[8] or 6000) * 1.15 * price_in + (row[9] or 3000) * 1.3 * price_out) / 1e6
print(f"documentos longos: {len(long_docs)} (paginas: {[d[5] for d in long_docs]})")
print(f"documentos da auditoria A com erro anotado: {len(audited)} ({[r[0] for r in audited]})")
print(f"estimativa: US$ {estimate:.2f} (chamada avulsa, preco cheio)")
if not RUN:
    print("Nada foi enviado. Para rodar: --rodar")
    sys.exit(0)

report = {"model": settings.gemini_model, "long": [], "audit_a": []}
with extractor.client_factory(settings) as client:
    for tipo, doc_id, seq, key, items, pages, _, _, cover in long_docs:
        payloads = extractor._payloads(file_row(tipo, doc_id, seq, key), Route(KIND_PDF, BLOCK))
        parts, cut = [], []
        for payload in payloads:
            result = ask(client, payload.data, payload.prompt, 32000)
            try:
                parts.append(parse_extraction(result.text))
            except ValueError as exc:
                cut.append(f"parte {payload.part}: {exc} [{result.status}]")
                parts.append(parse_extraction('{"itens": []}'))
        merged = merge_extractions(parts)
        checks = extraction_rules.document_checks(tipo, merged.itens, merged.fornecedor, cover_value=cover)
        old_numbers = [plain(i.get("n")).lstrip("0") for i in items]
        new_numbers = [plain(i.get("n")).lstrip("0") for i in merged.itens]
        # item repetido na quebra: o mesmo numero no fim de um bloco e no comeco do seguinte
        at_break = 0
        for left, right in zip(parts, parts[1:]):
            if left.itens and right.itens and plain(left.itens[-1].get("n")) and plain(left.itens[-1].get("n")) == plain(right.itens[0].get("n")):
                at_break += 1
        entry = {
            "documento": f"{tipo}|{doc_id}|{seq}",
            "paginas": pages,
            "blocos": len(payloads),
            "itens_inteiro": len(items),
            "itens_em_blocos": len(merged.itens),
            "numeros_faltando": sorted(set(old_numbers) - set(new_numbers)),
            "numeros_a_mais": sorted(set(new_numbers) - set(old_numbers)),
            "repetidos_na_quebra": at_break,
            "linhas_repetidas": checks["flags"].get("repetida", 0),
            "soma_x_capa": checks["sum_vs_cover"],
            "razao_soma": checks["sum_ratio"],
            "blocos_com_problema": cut,
            "itens_por_bloco": [len(p.itens) for p in parts],
        }
        report["long"].append(entry | {"itens": merged.itens})
        print("LONGO", {k: v for k, v in entry.items()})

    for row_id, tipo, doc_id, seq, key, notes, old_items, old_supplier, *_ in audited:
        pdf = local_path(settings, key).read_bytes()
        result = ask(client, pdf, EXTRACTION_PROMPT, 32000)
        try:
            new = parse_extraction(result.text)
        except ValueError as exc:
            report["audit_a"].append({"row_id": row_id, "erro": f"{exc} [{result.status}]"})
            print("A", row_id, "falhou:", exc)
            continue
        same_size = len(new.itens) == len(old_items)
        outcome = {"consertado": 0, "continua": 0, "mudou": 0, "nao_comparavel": 0}
        detail = []
        for note in notes:
            field, index, right, was = note.get("campo"), str(note.get("indice")), note.get("correto"), note.get("extraido")
            verdict = "nao_comparavel"
            if field == "forn":
                want = re.sub(r"\D", "", str(right or ""))[:14]
                got = new.fornecedor or ""
                verdict = "consertado" if want and got == want else "continua" if not got else "mudou"
            elif field == "item":  # linha inventada: a descricao ainda esta na lista?
                desc = re.search(r"desc=(.*?)(?: qtd=|$)", str(was or ""))
                gone = desc and not any(plain(i.get("desc")) == plain(desc.group(1)) for i in new.itens)
                verdict = "consertado" if gone else "continua"
            elif field in ("vu", "vt", "qtd") and index.isdigit() and same_size:
                got = new.itens[int(index)].get(field)
                want, before = number(right), number(was)
                if want is None:  # "o PDF nao traz total": certo e vir vazio
                    verdict = "consertado" if got is None else "continua" if near(got, before) else "mudou"
                else:
                    verdict = "consertado" if near(got, want) else "continua" if (got is None and before is None) or near(got, before) else "mudou"
            elif field in ("vu", "vt", "qtd") and "-" in index and same_size:  # faixa: "o PDF nao traz total"
                empty = sum(1 for i in new.itens if i.get(field) is None)
                verdict = "consertado" if empty >= 0.9 * len(new.itens) else "continua"
            outcome[verdict] += 1
            detail.append({"campo": field, "indice": index, "correto": right, "antes": was, "resultado": verdict})
        entry = {
            "row_id": row_id,
            "documento": f"{tipo}|{doc_id}|{seq}",
            "itens_antes": len(old_items),
            "itens_agora": len(new.itens),
            "fornecedor_antes": old_supplier,
            "fornecedor_agora": new.fornecedor,
            "tipo_real": new.real_type,
            "erros_anotados": len(notes),
            **outcome,
            "ainda_com_erro": outcome["continua"] > 0,
        }
        report["audit_a"].append(entry | {"anotacoes": detail, "itens": new.itens})
        print("A", entry)

cost = (spent["in"] * price_in + spent["out"] * price_out) / 1e6
report["tokens"] = spent
report["cost_usd"] = round(cost, 4)
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
still = sum(1 for e in report["audit_a"] if e.get("ainda_com_erro"))
print(f"\ndocumentos de A ainda com erro anotado: {still} de {len(report['audit_a'])}")
print(f"custo real: US$ {cost:.4f} ({spent['in']} tokens de entrada, {spent['out']} de saida)")
print("gravado em", OUT)
