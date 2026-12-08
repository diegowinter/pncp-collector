"""Fase 4: lanca na conta do teto a diferenca entre o custo estimado e o custo real dos
lotes de PDF enviados em 2026-12-05 e recolhidos em 2026-12-07 por `recolhe.py` (fora da
etapa, entao o custo real nao entrou em nenhuma rodada `etapa:*`).

    uv run python avulsos/fase4/lanca_diferenca.py            # mostra a conta
    uv run python avulsos/fase4/lanca_diferenca.py --gravar

Estimado no envio (rodadas `etapa:pdfs` de 05/12): US$ 1,00 + 2,41. O primeiro envio ja
tinha sido recolhido pela etapa. Real do segundo, na coleta (`collection_runs` 322,
`arquivos_extracao`): US$ 5,5161. Diferenca lancada: 5,5161 - 2,41 = US$ 3,11.
"""

import sys

from pncp_collector.cli import _stage_context

ESTIMATED = 2.41
context = _stage_context()
with context.repository_factory() as repo:
    row = repo.session.execute(
        __import__("sqlalchemy").text(
            "select id, (stats->>'cost_usd')::numeric from collection_runs "
            "where dataset = 'arquivos_extracao' and (stats->>'batch')::boolean and (stats->>'selected')::int = 1321 "
            "order by id desc limit 1"
        )
    ).first()
    done = repo.session.execute(
        __import__("sqlalchemy").text("select count(*) from collection_runs where stats->'details'->>'correction_of_run' is not null")
    ).scalar()
    if row is None:
        sys.exit("rodada de coleta nao encontrada")
    difference = round(float(row[1]) - ESTIMATED, 4)
    print(f"coleta {row[0]}: real US$ {float(row[1]):.4f}, estimado US$ {ESTIMATED:.2f}, diferenca US$ {difference:.4f}")
    if done:
        sys.exit("a diferenca ja foi lancada")
    if "--gravar" not in sys.argv:
        sys.exit("Nada gravado. Para gravar: --gravar")
    run_id = repo.start_run("etapa:pdfs")
    repo.finish_run(
        run_id,
        {
            "processed": 0,
            "waiting": 0,
            "failed": 0,
            "cost_usd": difference,
            "stopped": None,
            "details": {
                "correction_of_run": row[0],
                "note": "custo real dos lotes de 2026-12-05 acima do estimado no envio",
                "estimated_usd": ESTIMATED,
                "actual_usd": float(row[1]),
            },
        },
    )
    print("lancado na rodada", run_id)
