"""Fase 3: simula o efeito do escopo ANTES de regravar o banco. So leitura.

    uv run python avulsos/fase3/simula.py

Refaz em memoria a previsao (categoria, interesse, escopo) dos itens que hoje tem preco
valido de interesse e responde:

  1. gabarito humano de 300 descricoes: o acerto de categoria muda?
  2. precos-alvo: quantos continuam no caminho e quantos param, por natureza;
  3. linhas publicadas (`export_rows`) e linhas da auditoria B: quantas sairiam, e quantas
     das certas no essencial (regra de parada: ate 1%);
  4. arquivos: quantos documentos ja lidos sao de compras que deixam de ter preco no
     caminho (o PDF que nao seria mais baixado nem lido).

Resultado tambem em data/export/fase3/simulacao.json.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories, scope_classifier
from pncp_collector.config import settings
from pncp_collector.item_classifier import ItemClassifier, decide_prediction, load_validation
from pncp_collector.item_rules import OUTROS, normalize_descricao
from pncp_collector.publish import load_targets
from pncp_collector.publish_rules import in_scope, scope_gate, target_category, target_rules
from pncp_collector.stages.base import default_repository_factory

OUT = Path("data/export/fase3/simulacao.json")
ESSENTIAL = ("escopo", "casamento", "preco")


def main() -> None:
    factory = default_repository_factory(settings)
    classifier = ItemClassifier(settings)
    model, _ = classifier.load()
    classes = list(model.named_steps["clf"].classes_)
    outros_idx = classes.index(OUTROS)
    rules = categories.scope()
    scope_model = scope_classifier.load(Path(settings.models_dir))
    loaded = categories.load()
    result: dict = {"prediction_id": classifier.prediction_id()}

    with factory() as repo:
        session = repo.session
        active = repo.active_categories()
        limiar = repo.interest_threshold(settings.item_interest_threshold)

        # 1. gabarito humano
        validation = load_validation(Path(settings.item_validation_csv))
        objetos = repo.objeto_by_descricao(list(validation))
        X = [(d, objetos.get(d, "")) for d in validation]
        proba = model.predict_proba(X)
        raw = [classes[int(p.argmax())] for p in proba]
        new = [decide_prediction(d, p, classes, outros_idx, o)[0] for (d, o), p in zip(X, proba)]
        truth = list(validation.values())
        result["gabarito_humano"] = {
            "n": len(truth),
            "acerto_so_modelo": round(sum(a == b for a, b in zip(raw, truth)) / len(truth), 4),
            "acerto_com_regras": round(sum(a == b for a, b in zip(new, truth)) / len(truth), 4),
            "mudaram": [(d[:80], t, a, b) for d, t, a, b in zip(validation, truth, raw, new) if a != b],
        }
        print("gabarito humano:", {k: v for k, v in result["gabarito_humano"].items() if k != "mudaram"})
        for row in result["gabarito_humano"]["mudaram"]:
            print("   mudou:", row)

        # 2. precos-alvo de hoje e os campos dos itens deles
        targets = load_targets(repo, loaded, active, limiar)
        print(f"precos-alvo hoje: {len(targets)}")
        item_keys = sorted({(p.compra_key, p.numero_item) for p in targets})
        compras = sorted({k for k, _ in item_keys})
        wanted = set(item_keys)
        fields: dict[tuple[str, int], tuple] = {}
        for start in range(0, len(compras), 2000):
            for row in repo.items_for_prediction(compras[start : start + 2000]):
                if (row[0], row[1]) in wanted:
                    fields[(row[0], row[1])] = row
        keys = list(fields)
        pairs = [(normalize_descricao(fields[k][2]), fields[k][3]) for k in keys]
        predicted: dict[tuple[str, int], tuple] = {}
        for start in range(0, len(keys), 20000):
            chunk = keys[start : start + 20000]
            proba = model.predict_proba(pairs[start : start + 20000])
            decided = [decide_prediction(pairs[start + n][0], p, classes, outros_idx, fields[k][3]) for n, (k, p) in enumerate(zip(chunk, proba))]
            scopes = scope_classifier.scopes_for(
                [(d[0], fields[k][2], fields[k][3], fields[k][4], fields[k][5], fields[k][6]) for k, d in zip(chunk, decided)], rules, scope_model
            )
            for k, d, s in zip(chunk, decided, scopes):
                predicted[k] = (*d, *s)

        trules = target_rules(loaded, active)
        fate: dict[tuple[str, int, int], str] = {}
        by_fate: Counter = Counter()
        by_source: Counter = Counter()
        gone: Counter = Counter()
        for price in targets:
            category, _conf, interest, scope, source = predicted[(price.compra_key, price.numero_item)]
            target = target_category(category, price.descricao, trules) if interest >= limiar else None
            if target is None:
                outcome = "deixa_de_ser_alvo"
                gone[(price.category, " ".join((price.descricao or "").lower().split())[:90])] += 1
            else:
                simulated = replace(price, category=target, scope=scope, scope_source=source)
                gate = scope_gate(simulated, rules)
                outcome = "segue" if gate is None else gate[1]
                if gate is not None:
                    by_source[(price.category, source.split(":")[0] if gate[0] == "classificar" else "piso_homologado")] += 1
            fate[price.key] = outcome
            by_fate[(price.category, outcome)] += 1
        result["precos_alvo"] = {f"{c}|{o}": n for (c, o), n in sorted(by_fate.items())}
        result["parados_por"] = {f"{c}|{s}": n for (c, s), n in sorted(by_source.items())}
        for (category, outcome), n in sorted(by_fate.items()):
            print(f"   {category:16} {outcome:28} {n}")
        print("   parados por:", dict(by_source))
        result["deixam_de_ser_alvo"] = [(c, d, n) for (c, d), n in gone.most_common(400)]
        for category in ("arma_nao_letal", "viatura"):
            print(f"   deixam de ser alvo em {category} (as 45 descricoes mais comuns):")
            for (c, d), n in [item for item in gone.most_common() if item[0][0] == category][:45]:
                print(f"      x{n} {d}")

        # 3. linhas publicadas e auditoria B
        published = {(r[0], r[1], r[2]): r[3] for r in session.execute(text("select compra_key, numero_item, sequencial_resultado, category from export_rows"))}
        leaving = Counter(fate.get(k, "nao_e_mais_alvo") for k in published)
        result["export_rows"] = {"total": len(published), "destino": dict(leaving)}
        print("linhas publicadas:", len(published), dict(leaving))
        verdicts = list(
            session.execute(
                text("select compra_key, numero_item, sequencial_resultado, weight, escopo, casamento, preco, obs from audit_verdicts where audit = 'B'")
            )
        )
        right = [v for v in verdicts if all((v[4 + n] or "").strip().lower() == "ok" for n in range(3))]
        right_published = [v for v in right if (v[0], v[1], v[2]) in published]
        dropped_right = [v for v in right_published if fate.get((v[0], v[1], v[2])) != "segue"]
        wrong_scope = [v for v in verdicts if (v[4] or "").strip().lower() != "ok" and (v[0], v[1], v[2]) in published]
        wrong_scope_dropped = [v for v in wrong_scope if fate.get((v[0], v[1], v[2])) != "segue"]
        result["auditoria_b"] = {
            "linhas": len(verdicts),
            "certas_no_essencial": len(right),
            "certas_publicadas_hoje": len(right_published),
            "certas_que_sairiam": len(dropped_right),
            "certas_que_sairiam_pct": round(100 * len(dropped_right) / len(right), 2) if right else None,
            "escopo_errado_publicadas": len(wrong_scope),
            "escopo_errado_que_sairiam": len(wrong_scope_dropped),
            "exemplos_certas_que_sairiam": [
                {
                    "chave": f"{v[0]}#{v[1]}#{v[2]}",
                    "destino": fate.get((v[0], v[1], v[2]), "nao_e_mais_alvo"),
                    "descricao": (fields.get((v[0], v[1]), (None, None, ""))[2] or "")[:140],
                    "previsto": predicted.get((v[0], v[1])),
                }
                for v in dropped_right
            ],
        }
        print("auditoria B:", {k: v for k, v in result["auditoria_b"].items() if k != "exemplos_certas_que_sairiam"})
        for example in result["auditoria_b"]["exemplos_certas_que_sairiam"]:
            print("   certa que sairia:", example)

        # 4. documentos ja lidos de compras que deixam de ter preco no caminho
        staying = {k[0] for k, outcome in fate.items() if outcome == "segue"}
        all_compras = {k[0] for k in fate}
        docs = list(
            session.execute(
                text(
                    """
                    select e.documento_tipo, e.documento_id, coalesce(a.compra_key, c.compra_key) as compra_key
                      from file_extractions e
                      left join atas a on e.documento_tipo = 'ata' and a.numero_controle_pncp_ata = e.documento_id
                      left join contratos c on e.documento_tipo = 'contrato' and c.numero_controle_pncp = e.documento_id
                    """
                )
            )
        )
        in_slice = [d for d in docs if d[2] in all_compras]
        avoided = [d for d in in_slice if d[2] not in staying]
        result["arquivos"] = {
            "extraidos_no_banco": len(docs),
            "de_compras_com_preco_alvo": len(in_slice),
            "de_compras_sem_preco_no_caminho": len(avoided),
            "pct": round(100 * len(avoided) / len(in_slice), 1) if in_slice else None,
            "compras_com_preco_alvo": len(all_compras),
            "compras_que_seguem": len(staying),
        }
        print("arquivos:", result["arquivos"])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"gravado em {OUT}")


if __name__ == "__main__":
    main()
