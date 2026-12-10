"""Fase 8: a parte SEM custo da etapa `casar` com modelo (`CasarStage._model`, `send=False`):
o preco que nenhum documento pode confirmar ganha o registro de pulado e sai de
"andando". Refazer so as regras (`refaz_*.py`) deixa esses precos como "aguarda o
casamento com modelo" ate a proxima `casar`; isto os devolve sem chamar o modelo.
Depois, `atualizar --so publicar`.

    uv run python avulsos/fase8/marca_pulados_casar.py
"""
from rich.console import Console

from pncp_collector.matching import ModelMatcher, ModelMatchStats
from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.casar import CasarStage

context = StageContext(console=Console())
scope = build_scope(context)
stage = CasarStage(context)
keys = stage.compra_keys(scope)
matcher = ModelMatcher(context.config, context.console, repository_factory=context.repository_factory)
with context.repository_factory() as repo:
    before = len(repo.open_match_offers(keys, context.config.extraction_max_attempts))
    plan = ModelMatchStats(model=context.config.gemini_model)
    matcher._submit(None, repo, scope.min_interest, keys, None, plan, send=False)
    after = len(repo.open_match_offers(keys, context.config.extraction_max_attempts))
print(f"compras em aberto para o modelo: {before} -> {after}; pulados: {plan.skipped_offers}; pedidos que iriam: {plan.planned}")
