"""Fase 8, correcao 1: reprocessa, a partir da resposta guardada (`raw`), as leituras com
valor de expoente lixo (vu ou vt entre 0 e 0,01), agora que `parse_extraction` usa a
mantissa. Sem custo. So troca `items`/`item_count` quando muda algum numero; tira
`checks.version` (o conferidor da etapa pdfs revisa o documento) e poe `extracted_at` =
agora (o casamento revisa a compra).

    uv run python avulsos/fase8/reprocessa_expoente.py --dry-run
    uv run python avulsos/fase8/reprocessa_expoente.py
"""
import argparse
from datetime import datetime, timezone

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.file_rules import merge_extractions, parse_extraction
from pncp_collector.gemini import _output_text, generate_result

SQL = text(
    """
    select e.documento_tipo, e.documento_id, e.sequencial_documento, e.items, e.raw, e.model
    from file_extractions e
    where e.status = 'ok' and exists (
      select 1 from jsonb_array_elements(e.items) i
      where (jsonb_typeof(i->'vu') = 'number' and (i->>'vu')::numeric > 0 and (i->>'vu')::numeric < 0.01)
         or (jsonb_typeof(i->'vt') = 'number' and (i->>'vt')::numeric > 0 and (i->>'vt')::numeric < 0.01))
    """
)


def text_of(part, model):
    if isinstance(part, dict) and "candidates" in part:
        return generate_result(part, model or "").text
    return _output_text(part or {})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    engine = build_engine(settings)
    changed, skipped = [], []
    with engine.connect() as conn:
        rows = conn.execute(SQL).all()
    for tipo, doc, seq, items, raw, model in rows:
        parts = raw.get("parts") if isinstance(raw, dict) and "parts" in raw else [raw]
        try:
            new = merge_extractions([parse_extraction(text_of(p, model)) for p in parts]).itens
        except ValueError as exc:
            skipped.append((doc, str(exc)[:80]))
            continue
        if len(new) != len(items):
            skipped.append((doc, f"itens {len(items)} -> {len(new)}"))
            continue
        diffs = [(i, old.get("vu"), n.get("vu"), old.get("vt"), n.get("vt")) for i, (old, n) in enumerate(zip(items, new))
                 if old.get("vu") != n.get("vu") or old.get("vt") != n.get("vt")]
        if diffs:
            changed.append((tipo, doc, seq, new, diffs))
    print(f"{len(rows)} documentos; mudam {len(changed)}; pulados {len(skipped)} {skipped[:5]}")
    for tipo, doc, seq, new, diffs in changed[:12]:
        print(" ", doc, diffs[:3])
    if args.dry_run:
        print("dry-run: nada gravado")
        return
    import json

    with engine.begin() as conn:
        for tipo, doc, seq, new, _ in changed:
            conn.execute(
                text(
                    "update file_extractions set items = cast(:items as jsonb), item_count = :n, extracted_at = :now,"
                    " checks = coalesce(checks, '{}'::jsonb) - 'version', updated_at = :now"
                    " where documento_tipo = :t and documento_id = :d and sequencial_documento = :s"
                ),
                {"items": json.dumps(new, ensure_ascii=False), "n": len(new), "now": datetime.now(timezone.utc), "t": tipo, "d": doc, "s": seq},
            )
    print(f"gravados {len(changed)} documentos")


if __name__ == "__main__":
    main()
