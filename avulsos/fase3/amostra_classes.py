"""Fase 3: amostra dos itens que SEGUEM em frente nas classes fora de viatura. So leitura.

    uv run python avulsos/fase3/amostra_classes.py [quantos_por_classe] [--regras]

Usa a decisao gravada no banco (`predicted_category`, `predicted_scope`): sorteia, por
categoria, itens de interesse cuja natureza a categoria aceita (o estrato "passa" de
`amostra_conferencia.py`). Serve para medir quantos sao a compra do bem da categoria.

`--regras`: piloto de regra nova, antes de reaplicar no banco. Refaz em memoria a decisao
com as regras do disco (exclusao e escopo, sem modelo) e sorteia dois estratos por
categoria: `sai_novo` (passa no banco, sairia com as regras do disco) e `passa` (segue
passando). Pula os itens ja sorteados em conferencia_classes/ e grava em
conferencia_classes2/.

Saida em data/export/fase3/conferencia_classes/, no mesmo formato da outra conferencia:
`lote_NN.jsonl` (sem a decisao do sistema), `chave.jsonl`, `categorias.md`. As instrucoes
do subagente sao as de data/export/fase3/conferencia/instrucoes.md.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories, item_rules, scope_rules
from pncp_collector.config import settings
from pncp_collector.stages.base import default_repository_factory

OUT = Path("data/export/fase3/conferencia_classes")
BATCH = 100
PER_COMPRA = 2
SKIP = {"outros", "viatura"}


def main() -> None:
    numbers = [a for a in sys.argv[1:] if a.isdigit()]
    size = int(numbers[0]) if numbers else 120
    pilot = "--regras" in sys.argv
    out = OUT.with_name(OUT.name + "2") if pilot else OUT
    done = set()
    if pilot and (OUT / "chave.jsonl").exists():
        for line in (OUT / "chave.jsonl").open(encoding="utf-8"):
            r = json.loads(line)
            done.add((r["compra_key"], r["numero_item"]))
    rules = categories.scope()
    loaded = categories.load()
    wanted = sorted(name for name in loaded if name not in SKIP and rules.nature(name) != scope_rules.SERVICO)
    with default_repository_factory(settings)() as repo:
        limiar = repo.interest_threshold(settings.item_interest_threshold)
        rows = repo.session.execute(
            text(
                """
                select i.compra_key, i.numero_item, i.predicted_category, i.descricao, c.objeto,
                       i.unidade_medida, i.valor_unitario_estimado, i.material_ou_servico,
                       i.predicted_scope, i.scope_source
                  from itens i join compras c on c.compra_key = i.compra_key
                 where i.predicted_interest >= :limiar and i.predicted_category = any(:wanted)
                   and i.descricao is not null
                """
            ),
            {"limiar": limiar, "wanted": wanted},
        ).all()
    pools: dict[tuple[str, str], list[int]] = defaultdict(list)
    totals: Counter = Counter()
    for n, row in enumerate(rows):
        category = row[2]
        totals[category] += 1
        if not scope_rules.accepts(rules.nature(category), row[8]) or (row[0], row[1]) in done:
            continue
        stratum = "passa"
        if pilot:
            estimated = float(row[6]) if row[6] is not None else None
            scope, _ = rules.decide(category, row[3], row[5], estimated, objeto=row[4] or "")
            if item_rules.excluded(category, row[3]) or not scope_rules.accepts(rules.nature(category), scope):
                stratum = "sai_novo"
        pools[(category, stratum)].append(n)

    rng = random.Random(20261208)
    picked: list[tuple[int, str]] = []
    for category, stratum in sorted(pools):
        pool = pools[(category, stratum)]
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
            picked.append((n, stratum))
            got += 1
        print(f"  {category:24} {stratum:9} de interesse {totals[category]:7}  no estrato {len(pool):7}  sorteados {got}")

    rng.shuffle(picked)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("lote_*.jsonl"):
        old.unlink()
    with (out / "chave.jsonl").open("w", encoding="utf-8") as key_file:
        for position, (n, stratum) in enumerate(picked):
            row = rows[n]
            item_id = f"{'p' if pilot else 'k'}{position + 1:04}"
            batch = position // BATCH + 1
            key_file.write(
                json.dumps(
                    {
                        "id": item_id,
                        "lote": batch,
                        "compra_key": row[0],
                        "numero_item": row[1],
                        "categoria": row[2],
                        "estrato": stratum,
                        "escopo": row[8] or "indefinido",
                        "fonte": row[9] or "sem_sinal",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            with (out / f"lote_{batch:02}.jsonl").open("a", encoding="utf-8") as f:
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
    with (out / "categorias.md").open("w", encoding="utf-8") as f:
        f.write("# Categorias (o que cada uma inclui e exclui)\n\n")
        for name in wanted:
            f.write(f"## {name}\n\nInclui: {loaded[name].includes}\n\nExclui: {loaded[name].excludes or '-'}\n\n")
    print(f"sorteados {len(picked)} itens em {(len(picked) - 1) // BATCH + 1} lotes; saida em {out}")


if __name__ == "__main__":
    main()
