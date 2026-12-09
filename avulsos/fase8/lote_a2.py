"""Fase 8, entrega 5: lotes da auditoria A2 (PDF x extracao), para subagente.

- 40 PDFs longos da lista sorteada na fase 4 (data/export/fase4/a2_lista.csv), estrato
  `longo`. Para nao ler mil paginas, o `pdftotext` marca as paginas com cara de tabela de
  preco (dois ou mais valores em reais) e o lote manda ler essas, com uma de margem; PDF
  sem texto (escaneado) fica com "ate 60 paginas".
- Os 48 PDFs curtos da auditoria A de 05/12 (A_keymap.pkl), estrato `curto`, com a
  extracao de agora.

Grava data/export/fase8/a2/A2-<n>.txt e keymap.json. So leitura no banco.

    uv run python avulsos/fase8/lote_a2.py
"""
import csv
import json
import pickle
import re
import subprocess
from pathlib import Path

from rich.console import Console

from pncp_collector.models import Arquivo, FileExtraction
from pncp_collector.stages import StageContext

ROOT = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\arquivos")
OUT = Path("data/export/fase8/a2")
MONEY = re.compile(r"(R\$\s*\d)|(\b\d{1,3}(?:\.\d{3})*,\d{2}\b)")
PAGES_PER_LOT = 90


def flat(value, size):
    return " ".join(str(value or "").split())[:size]


def price_pages(path):
    """(paginas do PDF, faixas a ler) pelo texto; None nas faixas = PDF sem texto."""
    try:
        text = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "ignore")
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    if sum(len(p.strip()) for p in pages) < 200:
        return len(pages), None
    hits = [i + 1 for i, page in enumerate(pages) if len(MONEY.findall(page)) >= 2]
    wanted = sorted({n for hit in hits for n in (hit - 1, hit, hit + 1) if 1 <= n <= len(pages)} | {1})
    ranges, start, last = [], None, None
    for n in wanted:
        if start is None:
            start = last = n
        elif n == last + 1:
            last = n
        else:
            ranges.append((start, last))
            start = last = n
    if start is not None:
        ranges.append((start, last))
    return len(pages), ranges


def block(doc_id, path, kind, extraction, pages, ranges, stratum):
    items = [{k: (flat(v, 400) if k == "desc" else v) for k, v in it.items() if v not in (None, "")} for it in (extraction.items or [])]
    if stratum == "curto":
        how = "PDF curto: leia inteiro (Read sem `pages` ou com pages=1-10)."
    elif ranges is None:
        how = f"PDF sem texto (escaneado), {pages} paginas: leia ate 60 paginas, de 20 em 20."
    else:
        listed = ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in ranges)
        how = f"{pages} paginas. Leia estas (tem valores em reais): {listed}. Se a tabela de itens continuar fora delas, leia as vizinhas."
    head = (
        f"### {doc_id}\nARQUIVO: {path}\nTIPO NO PNCP: {kind}\nCOMO LER: {how}\n"
        f"EXTRACAO: fornecedor={extraction.supplier_ni} | valor_global={extraction.global_value} | motivo_vazio={extraction.empty_reason} | {extraction.item_count} itens\n"
    )
    return head + "\n".join(f"  [{n}] " + json.dumps(it, ensure_ascii=False) for n, it in enumerate(items)) + "\n"


def to_read(stratum, pages, ranges):
    if stratum == "curto":
        return min(pages or 3, 10)
    if ranges is None:
        return min(pages or 60, 60)
    return sum(b - a + 1 for a, b in ranges)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    docs = []
    with open("data/export/fase4/a2_lista.csv", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            docs.append(("longo", row["row_id"], (row["documento_tipo"], row["documento_id"], int(row["sequencial_documento"]))))
    short = pickle.load(open("data/export/auditoria_2026-12-05/A_keymap.pkl", "rb"))
    for did, key in sorted(short.items()):
        docs.append(("curto", f"A2C-{did}", (key[0], key[1], int(key[2]))))
    context = StageContext(console=Console(quiet=True))
    built = []
    with context.repository_factory() as repo:
        for stratum, doc_id, key in docs:
            extraction = repo.session.get(FileExtraction, key)
            arquivo = repo.session.get(Arquivo, key)
            if extraction is None or arquivo is None or not arquivo.storage_key:
                print("sem extracao ou arquivo:", doc_id, key)
                continue
            path = ROOT / arquivo.storage_key
            pages, ranges = price_pages(path)
            if stratum == "curto":
                ranges = None
            kind = getattr(arquivo, "tipo_documento_nome", None) or ""
            built.append((stratum, doc_id, key, to_read(stratum, pages, ranges), block(doc_id, path, kind, extraction, pages, ranges, stratum)))
    lots, current, size = [], [], 0
    for item in built:
        if current and (size + item[3] > PAGES_PER_LOT or item[0] != current[-1][0]):
            lots.append(current)
            current, size = [], 0
        current.append(item)
        size += item[3]
    if current:
        lots.append(current)
    keymap = {}
    for number, lot in enumerate(lots, start=1):
        name = f"A2-{number:02d}"
        (OUT / f"{name}.txt").write_text("\n".join(item[4] for item in lot), encoding="utf-8")
        for stratum, doc_id, key, _, _ in lot:
            keymap[doc_id] = {"lote": name, "stratum": stratum, "key": list(key)}
        print(name, len(lot), "docs,", sum(item[3] for item in lot), "paginas a ler,", lot[0][0])
    (OUT / "keymap.json").write_text(json.dumps(keymap, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
