"""Fase 5: refaz as regras do casamento em TODAS as compras do recorte (sem custo). Para
quando uma regra muda e a etapa `casar` nao tem como saber que precisa rever a compra.

    uv run python avulsos/fase5/refaz_regras.py
"""
from rich.console import Console

from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.base import StageResult
from pncp_collector.stages.casar import CasarStage

context = StageContext(console=Console(quiet=True))
scope = build_scope(context)
stage = CasarStage(context)
result = StageResult()
stage.rules(scope, stage.compra_keys(scope), result)
print(result.details)
