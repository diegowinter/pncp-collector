"""Piloto da fase 6: mede os arquivos baixados (tipo, paginas, texto por pagina).

    uv run --with pypdf python -I scripts/piloto_pdfs_medir.py
"""

from __future__ import annotations

import json
import statistics as st
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

OUT = Path("data/piloto_pdfs")


def kind(magic: str) -> str:
    raw = bytes.fromhex(magic)
    if raw.startswith(b"%PDF"):
        return "pdf"
    if raw.startswith(b"PK"):
        return "zip/docx"
    if raw.startswith(b"\xd0\xcf\x11\xe0"):
        return "doc antigo"
    if raw.startswith(b"Rar!"):
        return "rar"
    return "outro"


def main() -> None:
    rows = json.loads((OUT / "manifesto.json").read_text(encoding="utf-8"))
    for r in rows:
        r["kind"] = kind(r["magic"])
        if r["kind"] != "pdf":
            continue
        try:
            reader = PdfReader(r["path"])
            chars = [len((p.extract_text() or "").strip()) for p in reader.pages]
            r["pages"] = len(chars)
            r["chars"] = sum(chars)
            r["scanned_pages"] = sum(1 for c in chars if c < 100)
        except Exception as exc:
            r["pdf_error"] = f"{type(exc).__name__}: {exc}"[:120]
    (OUT / "manifesto.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    for tipo in ("ata", "contrato"):
        sub = [r for r in rows if r["documento_tipo"] == tipo]
        pdfs = [r for r in sub if "pages" in r]
        docs = Counter(r["documento_id"] for r in sub)
        pages = [r["pages"] for r in pdfs]
        per_doc: Counter = Counter()
        for r in pdfs:
            per_doc[r["documento_id"]] += r["pages"]
        print(f"\n== {tipo}: {len(docs)} documentos, {len(sub)} arquivos")
        print("  tipos:", dict(Counter(r["kind"] for r in sub)), "| pdf com erro:", sum("pdf_error" in r for r in sub))
        print("  por tipo_documento:", dict(Counter(r["tipo_documento_nome"] for r in sub)))
        print(f"  MB: total {sum(r['bytes'] for r in sub)/1e6:.1f}  media/arquivo {st.mean(r['bytes'] for r in sub)/1e6:.2f}")
        q = st.quantiles(pages, n=20)
        print(f"  paginas/arquivo: media {st.mean(pages):.1f} mediana {st.median(pages)} p90 {q[17]:.0f} p95 {q[18]:.0f} max {max(pages)}")
        print(f"  paginas/documento: media {st.mean(per_doc.values()):.1f} mediana {st.median(per_doc.values())} max {max(per_doc.values())}")
        total = sum(pages)
        scanned = sum(r["scanned_pages"] for r in pdfs)
        print(f"  paginas: {total}  sem texto (imagem): {scanned} ({scanned/total:.0%})")
        print(f"  arquivos 100% imagem: {sum(1 for r in pdfs if r['scanned_pages']==r['pages'])}  100% texto: {sum(1 for r in pdfs if r['scanned_pages']==0)}")
        print(f"  caracteres de texto por pagina com texto: {sum(r['chars'] for r in pdfs)/max(1,total-scanned):.0f}")


if __name__ == "__main__":
    main()
