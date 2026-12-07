"""Fase 3: ensaio do treino do modelo de escopo a partir do arquivo de rotulos, sem banco
e sem gravar modelo. Serve para acertar regras e limiares antes do treino de verdade.

    uv run python avulsos/fase3/treina_offline.py [limite de compras derrubadas, ex. 0.015]

Imprime, por categoria: os limiares escolhidos na validacao e as duas medidas no TESTE
(so regras, e regras + modelo). `--erros` lista as compras de verdade derrubadas e as
nao-compras que passaram no teste, em data/export/fase3/erros_teste.txt.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pncp_collector import categories, item_rules, scope_classifier, scope_rules
from pncp_collector.scope_classifier import ScopeRow

ROWS = Path("data/export/fase3/rotulos.jsonl")


def load_rows() -> list[ScopeRow]:
    rows = []
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        rows.append(
            ScopeRow(r["category"], r["label"], r["split"], r["descricao"] or "", r["objeto"] or "", r["unidade"], r["estimado"], r["material_ou_servico"])
        )
    return rows


def show(title: str, report: dict) -> None:
    print(title)
    for category, m in report.items():
        print(
            f"  {category:16} n={m['n']:5} antes={m['before_share']} passam={m['kept']:5} "
            f"compra={m['purchase_share']} derrubadas={m['true_dropped']}/{m['true']} ({m['false_drop']})"
        )
        print(f"     passam: {m['kept_by_label']}")
        print(f"     saem:   {m['dropped_by_label']}")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = float(args[0]) if args else 0.015
    rows = load_rows()
    rules = categories.scope()
    model, stats = scope_classifier.train_scope(rows, rules, item_rules.excluded, max_false_drop=limit)
    print(f"treino {stats.rows_train} de {stats.rows_total}; teste {stats.rows_test}; {stats.seconds}s; regras {rules.signature}")
    print("classes no treino:", stats.labels_train)
    print("validacao:", stats.validation)
    print("limiares:", stats.thresholds, "| nao cobertas:", stats.not_covered)
    show("TESTE, so regras e exclusao:", stats.test_rules_only)
    show("TESTE, regras + modelo:", stats.test)
    if "--erros" in sys.argv:
        loaded = scope_classifier.as_scope_model(model, stats.model_id, stats.thresholds)
        test = [r for r in rows if r.split == "teste"]
        items = [(r.category, r.descricao, r.objeto, r.unidade, r.estimado, r.material_ou_servico) for r in test]
        decided = scope_classifier.scopes_for(items, rules, loaded)
        out = Path("data/export/fase3/erros_teste.txt")
        with out.open("w", encoding="utf-8") as f:
            for r, (scope, source) in zip(test, decided):
                ok = scope_classifier.passes(r, rules, scope, item_rules.excluded)
                wrong = (r.label == "aquisicao" and not ok) or (r.label not in ("aquisicao", "duvidoso") and ok)
                if wrong:
                    kind = "DERRUBADA" if r.label == "aquisicao" else "PASSOU"
                    excl = "excluido " if item_rules.excluded(r.category, r.descricao) else ""
                    f.write(
                        f"{kind}\t{r.category}\t{r.label}\t{excl}{scope}\t{source}\t[{r.unidade}] {r.estimado} {r.material_ou_servico}\t"
                        f"{scope_rules.plain(r.descricao)[:160]}\t||\t{scope_rules.plain(r.objeto)[:120]}\n"
                    )
        print(f"erros em {out}")


if __name__ == "__main__":
    main()
