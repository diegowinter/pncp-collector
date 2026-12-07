"""Fase 3: amostra para a conferencia em lote do escopo por subagentes. So leitura.

    uv run python avulsos/fase3/amostra_conferencia.py

Sorteia itens de interesse de TODAS as categorias (menos as que sao servico por
natureza), refaz em memoria o escopo com as regras do disco e um modelo treinado na hora
(nada e gravado no banco nem em models/), e separa por estrato:

    excluido     a exclusao por texto da categoria tira o item (vai para `outros`)
    regra_item   texto, unidade ou piso de preco do proprio item marcou a natureza
    regra_objeto o objeto da compra marcou a natureza
    modelo_sai   o modelo de escopo marcou (so categoria coberta)
    passa        aquisicao ou indefinido: segue para as etapas seguintes

Saida em data/export/fase3/conferencia/: `lote_NN.jsonl` (o que o subagente le: SEM a
decisao do sistema), `chave.jsonl` (a decisao e o estrato de cada id) e `categorias.md`.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories, item_rules, scope_classifier, scope_rules
from pncp_collector.config import settings
from pncp_collector.scope_classifier import ScopeRow
from pncp_collector.stages.base import default_repository_factory

ROWS = Path("data/export/fase3/rotulos.jsonl")
OUT = Path("data/export/fase3/conferencia")
BATCH = 100
#: (categoria ou "*") -> estrato -> quantos
SIZES = {
    "viatura": {"excluido": 100, "regra_item": 100, "regra_objeto": 100, "modelo_sai": 100, "passa": 100},
    "arma_nao_letal": {"excluido": 40, "regra_item": 60, "regra_objeto": 20, "passa": 100},
    "*": {"excluido": 0, "regra_item": 30, "regra_objeto": 30, "passa": 20},
}
PER_COMPRA = 2


def train_model(rules):
    rows = []
    for line in ROWS.open(encoding="utf-8"):
        r = json.loads(line)
        rows.append(ScopeRow(r["category"], r["label"], r["split"], r["descricao"] or "", r["objeto"] or "", r["unidade"], r["estimado"], r["material_ou_servico"]))
    model, stats = scope_classifier.train_scope(rows, rules, item_rules.excluded, max_false_drop=settings.scope_max_false_drop)
    return scope_classifier.as_scope_model(model, stats.model_id, stats.thresholds)


def stratum(excluded: bool, scope: str, source: str, nature: str) -> str:
    if excluded:
        return "excluido"
    if scope_rules.accepts(nature, scope):
        return "passa"
    if source == scope_rules.BY_OBJECT:
        return "regra_objeto"
    if source.startswith(scope_rules.MODEL_PREFIX):
        return "modelo_sai"
    return "regra_item"


def main() -> None:
    rules = categories.scope()
    loaded = categories.load()
    model = train_model(rules)
    wanted = sorted(name for name in loaded if name != "outros" and rules.nature(name) != scope_rules.SERVICO)
    factory = default_repository_factory(settings)
    with factory() as repo:
        limiar = repo.interest_threshold(settings.item_interest_threshold)
        rows = repo.session.execute(
            text(
                """
                select i.compra_key, i.numero_item, i.predicted_category, i.descricao, c.objeto,
                       i.unidade_medida, i.valor_unitario_estimado, i.material_ou_servico
                  from itens i join compras c on c.compra_key = i.compra_key
                 where i.predicted_interest >= :limiar and i.predicted_category = any(:wanted)
                   and i.descricao is not null
                """
            ),
            {"limiar": limiar, "wanted": wanted},
        ).all()
    print(f"itens de interesse lidos: {len(rows)} em {len(wanted)} categorias")
    items = [(r[2], r[3], r[4] or "", r[5], float(r[6]) if r[6] is not None else None, r[7]) for r in rows]
    decided = scope_classifier.scopes_for(items, rules, model)

    pools: dict[tuple[str, str], list[int]] = defaultdict(list)
    totals: Counter = Counter()
    for n, (row, (scope, source)) in enumerate(zip(rows, decided)):
        category = row[2]
        s = stratum(item_rules.excluded(category, row[3]), scope, source, rules.nature(category))
        pools[(category, s)].append(n)
        totals[(category, s)] += 1

    rng = random.Random(20261207)
    picked: list[tuple[int, str]] = []
    for (category, s), pool in sorted(pools.items()):
        size = SIZES.get(category, SIZES["*"]).get(s, 0)
        rng.shuffle(pool)
        per_compra: Counter = Counter()
        seen: set[str] = set()
        got = 0
        for n in pool:
            if got >= size:
                break
            key = scope_rules.plain(rows[n][3])[:80]
            if per_compra[rows[n][0]] >= PER_COMPRA or key in seen:
                continue
            per_compra[rows[n][0]] += 1
            seen.add(key)
            picked.append((n, s))
            got += 1
        print(f"  {category:28} {s:13} no banco {totals[(category, s)]:6}  sorteados {got}")

    rng.shuffle(picked)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("lote_*.jsonl"):
        old.unlink()
    with (OUT / "chave.jsonl").open("w", encoding="utf-8") as key_file:
        for position, (n, s) in enumerate(picked):
            row, (scope, source) = rows[n], decided[n]
            item_id = f"c{position + 1:04}"
            batch = position // BATCH + 1
            key_file.write(
                json.dumps(
                    {"id": item_id, "lote": batch, "compra_key": row[0], "numero_item": row[1], "categoria": row[2], "estrato": s, "escopo": scope, "fonte": source},
                    ensure_ascii=False,
                )
                + "\n"
            )
            with (OUT / f"lote_{batch:02}.jsonl").open("a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {
                            "id": item_id,
                            "categoria": row[2],
                            "descricao": " ".join((row[3] or "").split())[:500],
                            "unidade": (row[5] or "").strip(),
                            "preco_estimado": float(row[6]) if row[6] is not None else None,
                            "material_ou_servico": row[7],
                            "objeto_da_compra": " ".join((row[4] or "").split())[:350],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    with (OUT / "categorias.md").open("w", encoding="utf-8") as f:
        f.write("# Categorias (o que cada uma inclui e exclui)\n\n")
        for name in wanted:
            f.write(f"## {name}\n\nInclui: {loaded[name].includes}\n\nExclui: {loaded[name].excludes or '-'}\n\n")
    print(f"sorteados {len(picked)} itens em {(len(picked) - 1) // BATCH + 1} lotes; saida em {OUT}")


if __name__ == "__main__":
    main()
