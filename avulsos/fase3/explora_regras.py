"""Fase 3: mede regras candidatas de escopo no TREINO (o teste nao e lido aqui).

    uv run python avulsos/fase3/explora_regras.py [categoria]

Para cada regra: em quantos itens bate e como se repartem os rotulos. Serve para decidir
o que vira regra (quase nunca pega compra de verdade) e o que fica para o modelo.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROWS = Path("data/export/fase3/rotulos.jsonl")


def plain(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


RULES = {
    # unidade
    "un:locacao": lambda r: re.search(r"\b(mes|meses|mensal|mensalidade|diaria|diarias|dia|dias|hora|horas|h|hr|hs|km|quilometro)\b", r["u"]),
    "un:ano": lambda r: re.search(r"\b(ano|anos|anual|anuidade)\b", r["u"]),
    "un:apolice": lambda r: re.search(r"apolice", r["u"]),
    "un:servico": lambda r: re.search(r"servico|\bsv\b|\bserv\b", r["u"]),
    # texto da descricao
    "d:seguro": lambda r: re.search(r"\bseguros?\b|apolice|sinistro|franquia", r["d"]),
    "d^seguro": lambda r: re.search(r"^\W*(contratacao de |servicos? de )?(seguros?\b|apolice)", r["d"]),
    "d:locacao": lambda r: re.search(r"locac|alugu", r["d"]),
    "d^locacao": lambda r: re.search(r"^\W*(servicos? de |contratacao de (empresa )?(especializada )?(para|em|na|de) )?(locac|alugu)", r["d"]),
    "d:usado": lambda r: re.search(r"leil|inservi|sucata|alienac|\busad[oa]s?\b|\bseminov", r["d"]),
    "d:manutencao": lambda r: re.search(r"manutenc|conserto|\breparo|revisao|lavagem|funilaria|borracharia", r["d"]),
    "d^servico": lambda r: re.search(r"^\W*(prestacao de )?servicos?\b", r["d"]),
    "d:peca": lambda r: re.search(r"\bpecas?\b|\bpneus?\b|\bbateria|acessorios? para", r["d"]),
    "d^peca": lambda r: re.search(r"^\W*(pecas?|pneus?|baterias?|acessorios?|kit|oleo|filtro|capota|carroceria|bau)\b", r["d"]),
    "d:placa": lambda r: re.search(r"\bplaca\W{0,3}[a-z]{3}\W?[0-9][a-z0-9][0-9]{2}\b", r["d"]),
    "d:transporte": lambda r: re.search(r"^\W*(servicos? de )?(transporte|frete|fretamento)", r["d"]),
    # objeto da compra
    "o:seguro": lambda r: re.search(r"\bseguros?\b|seguradora|apolice", r["o"]),
    "o:locacao": lambda r: re.search(r"locac|alugu", r["o"]),
    "o:leilao": lambda r: re.search(r"leil|alienac|inservi", r["o"]),
    "o:manutencao": lambda r: re.search(r"manutenc", r["o"]),
    "o:aquisicao": lambda r: re.search(r"aquisic|compra de", r["o"]),
    # campo e preco
    "campo:S": lambda r: r["material_ou_servico"] == "S",
    "preco<1000": lambda r: r["estimado"] and 0 < r["estimado"] < 1000,
    "preco<5000": lambda r: r["estimado"] and 0 < r["estimado"] < 5000,
    "preco<10000": lambda r: r["estimado"] and 0 < r["estimado"] < 10000,
    "preco<20000": lambda r: r["estimado"] and 0 < r["estimado"] < 20000,
    # maquina e outros bens
    "d^maquina": lambda r: re.search(r"^\W*(trator|retroescavadeira|escavadeira|pa carregadeira|motoniveladora|rolo compactador|empilhadeira|mini ?carregadeira|quadriciclo|triciclo|reboque|semi-?reboque|carretinha|carreta|lancha|embarcac|barco|moto aquatica|jet ?ski|implemento)", r["d"]),
    "d:maquina": lambda r: re.search(r"\b(retroescavadeira|escavadeira|pa carregadeira|motoniveladora|rolo compactador|empilhadeira|quadriciclo|triciclo|semi-?reboque|lancha|embarcac|moto aquatica)", r["d"]),
    "d:trator": lambda r: re.search(r"\btrator", r["d"]),
    "d:reboque": lambda r: re.search(r"\breboque|carretinha", r["d"]),
}


def main() -> None:
    category = sys.argv[1] if len(sys.argv) > 1 else "viatura"
    rows = []
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != "treino" or r["category"] != category:
            continue
        r["d"], r["u"], r["o"] = plain(r["descricao"]), plain(r["unidade"]), plain(r["objeto"])
        rows.append(r)
    total = Counter(r["label"] for r in rows)
    print(f"{category}: {len(rows)} itens de treino; {dict(total)}")
    print(f"{'regra':14} {'bate':>6} {'aquis':>6} {'%aquis':>7}  resto")
    for name, test in RULES.items():
        hit = [r for r in rows if test(r)]
        labels = Counter(r["label"] for r in hit)
        acq = labels.get("aquisicao", 0)
        rest = ", ".join(f"{k} {v}" for k, v in labels.most_common() if k != "aquisicao")
        share = 100 * acq / len(hit) if hit else 0
        print(f"{name:14} {len(hit):6} {acq:6} {share:6.1f}%  {rest}")
    if len(sys.argv) > 2:  # mostra as compras de verdade que a regra pegaria
        test = RULES[sys.argv[2]]
        want = sys.argv[3] if len(sys.argv) > 3 else "aquisicao"
        shown = 0
        for r in rows:
            if test(r) and r["label"] == want and shown < 40:
                shown += 1
                print(f"- [{r['unidade']}] {r['estimado']} {r['material_ou_servico']} | {(r['descricao'] or '')[:110]} || {(r['objeto'] or '')[:90]} || {r['note'] or ''}")


if __name__ == "__main__":
    main()
