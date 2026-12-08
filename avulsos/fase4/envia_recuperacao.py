"""Fase 4: envia ao Gemini, em lote, so o que JA esta baixado e tem caminho de leitura
(recuperacao e releitura), dentro do teto de gasto. PAGO. E a metade "enviar" da etapa
`pdfs`, sem o download: os PDFs novos, ainda nao baixados, ficam para o `atualizar` da
fase final (decisao do Diego de 2026-12-06).

    uv run python avulsos/fase4/envia_recuperacao.py            # mostra o que faria
    uv run python avulsos/fase4/envia_recuperacao.py --enviar

O gasto e registrado como rodada `etapa:pdfs` em `collection_runs`, para contar no teto.
A resposta volta em ate 24 h: `avulsos/fase4/recolhe.py` ou o proximo `atualizar` a recolhe.
"""

import sys

from pncp_collector.cli import _stage_context
from pncp_collector.stages import build_budget, build_scope
from pncp_collector.stages.base import StageResult
from pncp_collector.stages.pdfs import PdfsStage

context = _stage_context()
scope = build_scope(context)
budget = build_budget(context)
stage = PdfsStage(context)
with context.repository_factory() as repo:
    wanted, skipped = stage._work(repo, scope)
    plan = stage._to_extract(repo, wanted)
print(f"teto: sobra US$ {budget.remaining:.2f} (dia {budget.spent_day:.2f} de {budget.day_limit:g}; mes {budget.spent_month:.2f} de {budget.month_limit:g})")
print(f"arquivos baixados com caminho de leitura: {len(plan)}; contratos pulados: {skipped}")
if "--enviar" not in sys.argv:
    print("Nada foi enviado. Para enviar: --enviar")
    sys.exit(0)

result = StageResult()
result.details["skipped_contracts"] = skipped
result.details["only_recovery"] = True
# gasto ja feito fora da etapa (o teste pequeno, em chamada avulsa): entra na conta do teto
extra = next((float(arg.split("=")[1]) for arg in sys.argv if arg.startswith("--gasto-avulso=")), 0.0)
if extra:
    budget.spend(extra)
    result.cost_usd += extra
    result.details["standalone_test_usd"] = extra
with context.repository_factory() as repo:
    run_id = repo.start_run("etapa:pdfs")
    repo.commit()
try:
    stage.send(result, wanted, budget)
finally:
    with context.repository_factory() as repo:
        result.waiting = sum(len(files) for files in repo.pending_batches().values())
        repo.finish_run(run_id, result.as_dict() | {"pending_before": len(plan)})
        repo.commit()
print(result.as_dict())
