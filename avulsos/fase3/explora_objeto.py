"""Fase 3: mede regras candidatas sobre o OBJETO DA COMPRA, no TREINO (o teste nao e lido).

    uv run python avulsos/fase3/explora_objeto.py [categoria] [regra para listar] [rotulo]

So conta os itens em que nenhuma regra em vigor bateu (o ganho a mais de cada candidata).
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from pncp_collector import categories, item_rules
from pncp_collector.scope_rules import plain

ROWS = Path("data/export/fase3/rotulos.jsonl")

LEAD = (
    r"^\W*(?:o objeto (?:da|do|desta|deste) (?:presente )?\w+ (?:e|consiste n?a) (?:a )?|constitui objeto \w+ \w+ (?:a )?|"
    r"registro de precos? (?:para|visando|objetivando)? ?(?:a |o )?(?:futura[s]?|eventua(?:l|is)|e|ou|possivel|\(s\)|/)*\s*|"
    r"pregao \w+ (?:para )?|adesao a ata de registro de precos? \S+ (?:para )?|"
    r"contratac(?:ao|oes) (?:emergencial )?(?:de |da )?(?:empresas?|pessoa juridica|juridica|servicos?)?(?: especializadas?)?(?: (?:para|em|na|no|de|do|visando)(?: a| o)?)? ?|"
    r"prestac(?:ao|oes) (?:de |dos? )?servicos? (?:continuos? |continuados? |comuns? )?(?:de |para )?|"
    r"servicos? (?:continuos? |continuados? |comuns? )?(?:de |para )?|fornecimento de |execucao d[eo]s? |eventual |futura |a )*"
)
BUY = r"aquisic|\bcompra\b|\bcompras\b|\badquir"

RULES = {
    "o^locacao": lambda o: re.search(LEAD + r"(?:locac|alugu)", o),
    "o^locacao-sem-compra": lambda o: re.search(LEAD + r"(?:locac|alugu)", o) and not re.search(BUY, o),
    "o:locacao": lambda o: re.search(r"locac|alugu", o),
    "o:locacao-sem-compra": lambda o: re.search(r"locac|alugu", o) and not re.search(BUY, o),
    "o^seguro": lambda o: re.search(LEAD + r"(?:seguros?\b|apolice|cobertura securit)", o),
    "o^seguro-sem-compra": lambda o: re.search(LEAD + r"(?:seguros?\b|apolice|cobertura securit)", o) and not re.search(BUY, o),
    "o:seguro-sem-compra": lambda o: re.search(r"\bseguros?\b|seguradora|apolice", o) and not re.search(BUY, o),
    "o^manutencao": lambda o: re.search(LEAD + r"(?:manutenc|conserto|reparo)", o),
    "o^manut-sem-compra": lambda o: re.search(LEAD + r"(?:manutenc|conserto|reparo)", o) and not re.search(BUY, o),
    "o^transporte": lambda o: re.search(LEAD + r"(?:transporte|frete|fretamento)", o) and not re.search(BUY, o),
    "o^leilao": lambda o: re.search(LEAD + r"(?:leilao|alienac)", o),
    "o:leilao": lambda o: re.search(r"leilao|alienac|inserviv", o) and not re.search(BUY, o),
    "o^pecas": lambda o: re.search(LEAD + r"(?:pecas?\b|pneus?\b)", o) and not re.search(r"veiculos? (novo|zero|0)", o),
}


def main() -> None:
    category = sys.argv[1] if len(sys.argv) > 1 else "viatura"
    rules = categories.scope()
    rows = []
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != "treino" or r["category"] != category:
            continue
        if item_rules.excluded(r["category"], r["descricao"] or ""):
            continue
        if rules.rule(r["category"], r["descricao"], r["unidade"], r["estimado"]) is not None:
            continue
        r["o"] = plain(r["objeto"])
        rows.append(r)
    print(f"{category}: {len(rows)} itens de treino sem regra; {dict(Counter(r['label'] for r in rows))}")
    print(f"{'regra':22} {'bate':>6} {'aquis':>6} {'%aquis':>7}  resto")
    for name, test in RULES.items():
        hit = [r for r in rows if test(r["o"])]
        labels = Counter(r["label"] for r in hit)
        acq = labels.get("aquisicao", 0)
        rest = ", ".join(f"{k} {v}" for k, v in labels.most_common() if k != "aquisicao")
        print(f"{name:22} {len(hit):6} {acq:6} {100 * acq / len(hit) if hit else 0:6.1f}%  {rest}")
    if len(sys.argv) > 2:
        test, want = RULES[sys.argv[2]], (sys.argv[3] if len(sys.argv) > 3 else "aquisicao")
        shown = 0
        for r in rows:
            if test(r["o"]) and r["label"] == want and shown < 40:
                shown += 1
                print(f"- [{r['unidade']}] {r['estimado']} {r['material_ou_servico']} | {(r['descricao'] or '')[:100]} || {(r['objeto'] or '')[:140]} || {r['note'] or ''}")


if __name__ == "__main__":
    main()
