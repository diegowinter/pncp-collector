"""Carrega as decisoes do pacote de 2026-11-29 em `description_decisions` (plano do
pipeline, fase 1): uma linha por `package_reviews.review_key`, com `decided_by =
package_reviews`. Pode rodar de novo: regrava as mesmas linhas.

    uv run python avulsos/pacote_2026-11-29/carrega_decisoes.py [--dry-run]

De onde vem cada coisa:
  - decisao, codigo, confianca, tipo do item, motivo: tabela `package_reviews` (que o
    `monta_pacote.py --banco` gravou);
  - descricao enriquecida: a do passo 3 (`enriquecida_p3_*.csv`, em
    `data/export/pacote_dados/`, fora do git), por texto da descricao especifica. E a que
    foi entregue; a de `package_reviews.enriched_description` e a dos passos 2 e 2rw, que
    o passo 3 substituiu, e nao e usada;
  - classe do codigo: `catalog_items`.

A chave (`description_key`) e a propria `review_key`: `publish_rules.package_keys` a
refaz a partir do preco, do documento casado e do objeto (medido em 2026-12-05: 15.763 de
15.763 precos avaliados em 29/11 caem na mesma chave).
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import select, text

from pncp_collector.config import settings
from pncp_collector.db import build_engine, build_session_factory, create_schema
from pncp_collector.models import PackageReview
from pncp_collector.plaseg_export import clean_text
from pncp_collector.publish_rules import BY_PACKAGE, DENTRO, FORA, PACKAGE_GROUPS, enrichment_key
from pncp_collector.stage_db import StageRepository

DATA = Path(__file__).resolve().parents[2] / "data" / "export" / "pacote_dados"
CATEGORY = {"viatura": "viatura", "nao_letal": "arma_nao_letal"}


def load_enriched() -> dict[str, str]:
    """Chave do passo 3 -> descricao enriquecida (como em `monta_pacote.py`)."""
    out: dict[str, str] = {}
    for path in sorted(DATA.glob("enriquecida_p3_*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                if row.get("id") and (row.get("descricao") or "").strip():
                    out[row["id"].strip()] = clean_text(row["descricao"])
    return out


def main() -> None:
    dry_run = "--dry-run" in sys.argv
    enriched = load_enriched()
    if not enriched:
        raise SystemExit(f"nenhum enriquecida_p3_*.csv em {DATA}: a carga precisa deles")
    engine = build_engine(settings)
    create_schema(engine)
    with build_session_factory(engine)() as session:
        repo = StageRepository(session)
        reviews = list(session.scalars(select(PackageReview)))
        codes = {r.item_code for r in reviews if r.item_code}
        classes = dict(
            session.execute(
                text("select codigo, class_code from catalog_items where tipo = 'material' and codigo = any(:codes)"),
                {"codes": sorted(codes)},
            ).all()
        )
        rows = []
        stats: Counter = Counter()
        for r in reviews:
            inside = r.decision != "fora"
            specific = r.descricao_pdf or r.descricao or ""
            text_enriched = enriched.get(enrichment_key(specific)) if inside else None
            rows.append(
                {
                    "description_key": r.review_key,
                    "category": CATEGORY[r.item_group],
                    "descricao": r.descricao,
                    "descricao_especifica": specific,
                    "source_text": "pdf" if r.descricao_pdf else "pncp",
                    "scope_final": DENTRO if inside else FORA,
                    "note": r.reason,
                    "grupo_plaseg": PACKAGE_GROUPS[r.decision] if inside else None,
                    "catalog_tipo": "material" if r.item_code else None,
                    "item_code": r.item_code,
                    "class_code": classes.get(r.item_code),
                    "code_confidence": r.confidence,
                    "code_source": None,
                    "item_kind": r.item_kind,
                    "enriched_description": text_enriched,
                    "decided_by": BY_PACKAGE,
                }
            )
            stats[f"{r.source}: {r.decision}"] += 1
            stats["com enriquecida do passo 3"] += bool(text_enriched)
            stats["codigo fora do catalogo de material"] += bool(r.item_code) and r.item_code not in classes
        print(f"package_reviews: {len(reviews)} | enriquecidas do passo 3 em arquivo: {len(enriched)}")
        for name, count in sorted(stats.items()):
            print(f"  {count:>6}  {name}")
        if dry_run:
            print("--dry-run: nada gravado")
            return
        repo.upsert_description_decisions(rows)
        session.commit()
        total = session.execute(
            text("select count(*) from description_decisions where decided_by = :by"), {"by": BY_PACKAGE}
        ).scalar()
        print(f"description_decisions com decided_by = {BY_PACKAGE}: {total}")


if __name__ == "__main__":
    main()
