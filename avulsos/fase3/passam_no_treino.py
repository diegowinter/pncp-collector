"""Fase 3: no TREINO, o que passa pelas regras e pela exclusao sem ser compra do bem.

    uv run python avulsos/fase3/passam_no_treino.py <categoria> [rotulo, padrao outro_bem] [regex de teste]

Lista as descricoes (comeco, ja em `plain`) por frequencia: e de onde saem as regras de
exclusao. Com a regex, mostra em quantos itens de treino ela bate, por rotulo (para ver
se pega compra de verdade). O teste nao e lido.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from pncp_collector import categories, item_rules
from pncp_collector.scope_rules import plain, start_of

ROWS = Path("data/export/fase3/rotulos.jsonl")


def main() -> None:
    category = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else "outro_bem"
    probe = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
    rules = categories.scope()
    heads: Counter[str] = Counter()
    hits: Counter[str] = Counter()
    shown = 0
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != "treino" or r["category"] != category:
            continue
        if item_rules.excluded(category, r["descricao"] or ""):
            continue
        if rules.rule(category, r["descricao"], r["unidade"], r["estimado"], r["objeto"]) is not None:
            continue
        text = plain(r["descricao"])
        if probe is not None:
            if probe.search(text):
                hits[r["label"]] += 1
                if r["label"] == "aquisicao" and shown < 25:
                    shown += 1
                    print(f"  compra: {text[:120]} || {r['note'] or ''}")
            continue
        if r["label"] == label:
            heads[start_of(text)[:55]] += 1
    if probe is not None:
        print(dict(hits))
        return
    print(f"{category}, rotulo {label}: {sum(heads.values())} itens de treino que passam")
    for head, n in heads.most_common(90):
        print(f"{n:4} {head}")


if __name__ == "__main__":
    main()
