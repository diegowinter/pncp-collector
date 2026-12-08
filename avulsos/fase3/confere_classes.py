"""Fase 3: tabela por categoria da conferencia das outras classes. So le arquivos.

    uv run python avulsos/fase3/confere_classes.py [pasta]

Le `chave.jsonl`, `lote_NN.jsonl` e `resposta_NN.csv` da pasta (padrao:
data/export/fase3/conferencia_classes). Todos os itens da chave "passam" no sistema.
Por categoria: quantos o subagente diz que sao a compra do bem DA categoria, e o resto
separado por tipo de erro. Grava `erros.txt` (os que nao sao compra do bem da categoria)
e lista os ids sem resposta.

`--banco` usa o que esta gravado no banco hoje (categoria, interesse e escopo).
`--regras` refaz com as regras do disco (exclusao e escopo, sem modelo) e mostra quantos
erros cada categoria deixaria de passar e quantos acertos perderia.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

NATURES = {"aquisicao", "locacao", "servico", "seguro", "peca", "usado", "nao_sei"}


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folder = Path(args[0] if args else "data/export/fase3/conferencia_classes")
    key = {}
    for line in (folder / "chave.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        key[r["id"]] = r
    items = {}
    for path in sorted(folder.glob("lote_*.jsonl")):
        for line in path.open(encoding="utf-8"):
            r = json.loads(line)
            items[r["id"]] = r
    answers = {}
    for path in sorted(folder.glob("resposta_*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f, delimiter=";"):
                if len(row) < 3 or row[0].strip() not in key:
                    continue
                nature = row[1].strip().lower()
                if nature in NATURES:
                    answers[row[0].strip()] = (nature, row[2].strip().lower(), ";".join(row[3:]).strip())
    missing = sorted(set(key) - set(answers))
    print(f"respostas: {len(answers)} de {len(key)}; sem resposta: {len(missing)}")
    if missing:
        by_batch = Counter(key[i]["lote"] for i in missing)
        print("  sem resposta por lote:", dict(sorted(by_batch.items())))

    still = None
    if "--regras" in sys.argv:
        from pncp_collector import categories, item_rules, scope_rules

        rules = categories.scope()

        def still(item: dict) -> bool:
            category = item["categoria"]
            if item_rules.excluded(category, item["descricao"]):
                return False
            scope, _ = rules.decide(category, item["descricao"], item["unidade"], item["preco_estimado"], objeto=item["objeto_da_compra"])
            return scope_rules.accepts(rules.nature(category), scope)

    if "--banco" in sys.argv:
        from sqlalchemy import text

        from pncp_collector import categories, scope_rules
        from pncp_collector.config import settings
        from pncp_collector.stages.base import default_repository_factory

        rules = categories.scope()
        with default_repository_factory(settings)() as repo:
            limiar = repo.interest_threshold(settings.item_interest_threshold)
            rows = repo.session.execute(
                text("select compra_key, numero_item, predicted_category, predicted_scope, predicted_interest from itens where compra_key = any(:keys)"),
                {"keys": sorted({k["compra_key"] for k in key.values()})},
            ).all()
        found = {(r[0], r[1]): r for r in rows}
        by_id = {}
        for item_id, k in key.items():
            _, _, category, scope, interest = found[(k["compra_key"], k["numero_item"])]
            by_id[item_id] = category == k["categoria"] and float(interest or 0) >= limiar and scope_rules.accepts(rules.nature(category), scope)
        ids = {id(item): item_id for item_id, item in items.items()}

        def still(item: dict) -> bool:
            return by_id[ids[id(item)]]

    table: dict[str, Counter] = defaultdict(Counter)
    errors = []
    for item_id, (nature, of_category, why) in answers.items():
        category = key[item_id]["categoria"]
        c = table[category]
        c["n"] += 1
        accepted = nature == "aquisicao" or (category == "camera_corporal" and nature in ("locacao", "servico"))
        if accepted and of_category == "sim":
            kind = "certo"
        elif nature == "nao_sei" or (accepted and of_category == "nao_sei"):
            kind = "nao_sei"
        elif accepted:
            kind = "outra_classe"
        elif of_category == "nao":
            kind = "outra_classe_e_natureza"
        else:
            kind = f"e_{nature}"
        c[kind] += 1
        if still is not None:
            passes = still(items[item_id])
            c[("fica_" if passes else "sai_") + ("certo" if kind == "certo" else "nao_sei" if kind == "nao_sei" else "erro")] += 1
            if passes != (kind == "certo") and kind != "nao_sei":
                item = items[item_id]
                print(f"  {'FICA' if passes else 'PERDE'} {category} {item_id} [{item['unidade']}] {item['descricao'][:150]} || {item['objeto_da_compra'][:90]}")
        if kind != "certo":
            errors.append((category, kind, item_id, nature, of_category, why))

    kinds = ["certo", "nao_sei", "outra_classe", "outra_classe_e_natureza", "e_peca", "e_servico", "e_locacao", "e_seguro", "e_usado"]
    print(f"{'categoria':22} {'n':>4} " + " ".join(f"{k[:12]:>12}" for k in kinds))
    for category, c in sorted(table.items()):
        print(f"{category:22} {c['n']:4} " + " ".join(f"{c[k]:12}" for k in kinds) + f"   certo {100 * c['certo'] / c['n']:.0f}%")
    if still is not None:
        print("\ncom as regras do disco (sem modelo):")
        for category, c in sorted(table.items()):
            stays = c["fica_certo"] + c["fica_erro"] + c["fica_nao_sei"]
            rate = 100 * c["fica_certo"] / stays if stays else 0
            print(
                f"{category:22} seguem {stays:4}: certo {c['fica_certo']:4} erro {c['fica_erro']:4} nao sei {c['fica_nao_sei']:3} ({rate:.0f}% certo)"
                f"   saem: erro {c['sai_erro']:4} nao sei {c['sai_nao_sei']:3} CERTO PERDIDO {c['sai_certo']:3}"
            )
    with (folder / "erros.txt").open("w", encoding="utf-8") as f:
        for category, kind, item_id, nature, of_category, why in sorted(errors):
            item = items[item_id]
            f.write(
                f"{category}\t{kind}\t{item_id}\t{nature}/{of_category}: {why}\n"
                f"    [{item['unidade']}] {item['preco_estimado']} {item['material_ou_servico']} | {item['descricao'][:260]}\n"
                f"    objeto: {item['objeto_da_compra'][:160]}\n"
            )
    print(f"{len(errors)} itens em {folder / 'erros.txt'}")


if __name__ == "__main__":
    main()
