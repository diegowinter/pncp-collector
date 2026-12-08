"""Fase 7, entrega 3: quando entra uma categoria, basta prever de novo os itens da
peneira dela e os que ja eram de interesse, em vez do banco inteiro?

Mede com o retreino de verdade de 2026-12-05 (a camera corporal): o modelo de antes
(`models/backup-itens-20261123-135437`) contra o de depois (`models/`), numa amostra do
banco. So leitura; nada e gravado.

    uv run python -u avulsos/fase7/mede_previsao_curta.py [percentual da amostra, padrao 2]

Conjunto curto = item que o modelo de ANTES ja dava como de interesse, ou cuja descricao
bate na peneira da categoria nova. O que muda FORA dele e o que a previsao curta perderia.
"""
import re
import sys
from collections import Counter
from pathlib import Path

import joblib
from sqlalchemy import text

from pncp_collector import categories as category_files
from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.item_classifier import decide_prediction
from pncp_collector.item_rules import OUTROS, normalize_descricao

BEFORE = Path(settings.models_dir) / "backup-itens-20261123-135437" / "item_classifier.joblib"
AFTER = Path(settings.models_dir) / "item_classifier.joblib"
CATEGORY = "camera_corporal"
THRESHOLD = 0.5
CHUNK = 20_000


def decide(model, pairs):
    classes = list(model.named_steps["clf"].classes_)
    outros = classes.index(OUTROS)
    out = []
    for start in range(0, len(pairs), CHUNK):
        chunk = pairs[start : start + CHUNK]
        for (norm, objeto), proba in zip(chunk, model.predict_proba(chunk)):
            category, _, interest = decide_prediction(norm, proba, classes, outros, objeto)
            out.append(category if category != OUTROS and interest >= THRESHOLD else OUTROS)
    return out


def main():
    percent = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    sieve = re.compile("|".join(category_files.load()[CATEGORY].sieve).replace(r"\y", r"\b"), re.IGNORECASE)
    with build_engine(settings).connect() as conn:
        rows = conn.execute(
            text(
                f"""select i.descricao, coalesce(c.objeto, '') from itens i tablesample system ({percent:g}) repeatable (11)
                     join compras c on c.compra_key = i.compra_key where i.descricao is not null"""
            )
        ).all()
        total = conn.execute(text("select count(*) from itens where descricao is not null")).scalar()
    print(f"amostra: {len(rows)} itens de {total} ({100 * len(rows) / total:.2f}%)", flush=True)
    pairs = [(normalize_descricao(d), o) for d, o in rows]
    before = decide(joblib.load(BEFORE), pairs)
    print("modelo de antes: pronto", flush=True)
    after = decide(joblib.load(AFTER), pairs)
    inside = [b != OUTROS or bool(sieve.search(d)) for b, (d, _) in zip(before, rows)]
    changed = [b != a for b, a in zip(before, after)]
    n_in = sum(inside)
    print(f"conjunto curto: {n_in} itens ({100 * n_in / len(rows):.2f}% da amostra)")
    print(f"mudaram de categoria DENTRO do conjunto curto: {sum(1 for i, c in zip(inside, changed) if i and c)}")
    out = [(b, a, d) for i, c, b, a, (d, _) in zip(inside, changed, before, after, rows) if c and not i]
    scale = total / len(rows)
    print(f"mudaram FORA do conjunto curto: {len(out)} (no banco inteiro, cerca de {len(out) * scale:,.0f})")
    for (b, a), n in Counter((b, a) for b, a, _ in out).most_common(12):
        print(f"  {n:5}  {b} -> {a}")
    for b, a, d in out[:25]:
        print(f"    {a}: {' '.join(d.split())[:110]}")


if __name__ == "__main__":
    main()
