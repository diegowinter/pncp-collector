"""As oito etapas do pipeline, na ordem fixa, e quem as roda (`run_pipeline`).

Ordem e nomes em docs/plano_pipeline/CONTRATOS.md, secao 1. Um arquivo por etapa; cada
uma e fina e chama as classes que ja faziam o trabalho. Cada etapa que roda fica
registrada em `collection_runs` com `dataset = "etapa:<nome>"`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from ..stage_db import STAGE_RUN_PREFIX
from .base import (
    STOPPED_BUDGET,
    STOPPED_INTERRUPTED,
    Budget,
    Scope,
    Stage,
    StageContext,
    StageResult,
    Targets,
)
from .capas import CapasStage
from .casar import CasarStage
from .classificar import ClassificarStage
from .codificar import CodificarStage
from .itens import ItensStage
from .pdfs import PdfsStage
from .precos import PrecosStage
from .publicar import PublicarStage

__all__ = [
    "STAGES",
    "STAGE_NAMES",
    "STOPPED_BUDGET",
    "STOPPED_INTERRUPTED",
    "Budget",
    "Scope",
    "Stage",
    "StageContext",
    "StageOutcome",
    "StageResult",
    "Targets",
    "build_budget",
    "build_scope",
    "run_pipeline",
    "select_stages",
]

STAGES: tuple[type[Stage], ...] = (
    CapasStage,
    ItensStage,
    ClassificarStage,
    PrecosStage,
    PdfsStage,
    CasarStage,
    CodificarStage,
    PublicarStage,
)
STAGE_NAMES: tuple[str, ...] = tuple(stage.name for stage in STAGES)


@dataclass
class StageOutcome:
    name: str
    #: quanto faltava antes de rodar
    pending: int
    #: None quando nao havia o que fazer e a etapa nem rodou
    result: StageResult | None = None


def select_stages(only: str | None = None, until: str | None = None) -> list[type[Stage]]:
    """As etapas de uma rodada: todas, so uma (`only`) ou da primeira ate `until`."""
    if only and until:
        raise ValueError("use --so ou --ate, um de cada vez")
    for name in (only, until):
        if name and name not in STAGE_NAMES:
            raise ValueError(f"etapa desconhecida: {name}. Use uma de: {', '.join(STAGE_NAMES)}")
    if only:
        return [stage for stage in STAGES if stage.name == only]
    if until:
        return list(STAGES[: STAGE_NAMES.index(until) + 1])
    return list(STAGES)


def build_scope(context: StageContext) -> Scope:
    """Categorias ativas (tabela `categories`) e o limiar de interesse em vigor."""
    with context.repository_factory() as repo:
        return Scope(
            categories=tuple(repo.active_categories()),
            min_interest=repo.interest_threshold(context.config.item_interest_threshold),
        )


def build_budget(context: StageContext, now: datetime | None = None) -> Budget:
    """Teto de gasto (tabela `settings`) menos o que as etapas ja gastaram no dia e no mes."""
    now = now or datetime.now(timezone.utc).astimezone()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    with context.repository_factory() as repo:
        day_limit, month_limit = repo.budget_limits(context.config.budget_usd_day, context.config.budget_usd_month)
        return Budget(day_limit, month_limit, repo.spent_usd(day), repo.spent_usd(day.replace(day=1)))


def run_pipeline(
    context: StageContext,
    only: str | None = None,
    until: str | None = None,
    scope: Scope | None = None,
    budget: Budget | None = None,
    on_stage: Callable[[StageOutcome], None] | None = None,
) -> list[StageOutcome]:
    """Roda as etapas em ordem. Etapa sem nada pendente nao roda nem deixa registro.
    Interrompida (Ctrl+C), a etapa fecha o registro como `interrompido` e a excecao sobe:
    rodar de novo continua de onde parou, porque o estado esta todo no banco."""
    scope = scope or build_scope(context)
    budget = budget or build_budget(context)
    outcomes: list[StageOutcome] = []
    for stage_class in select_stages(only, until):
        stage = stage_class(context)
        outcome = StageOutcome(stage.name, stage.pending(scope))
        if outcome.pending:
            with context.repository_factory() as repo:
                stage.run_id = repo.start_run(f"{STAGE_RUN_PREFIX}{stage.name}")
            try:
                outcome.result = stage.run(scope, budget)
            except BaseException as exc:
                stopped = STOPPED_INTERRUPTED if isinstance(exc, KeyboardInterrupt) else f"erro: {type(exc).__name__}"
                with context.repository_factory() as repo:
                    # o gasto ja gravado lote a lote (note_run_cost) nao pode sumir no fechamento
                    spent = repo.run_cost(stage.run_id)
                    repo.finish_run(stage.run_id, StageResult(stopped=stopped, cost_usd=spent).as_dict() | {"pending_before": outcome.pending})
                raise
            with context.repository_factory() as repo:
                repo.finish_run(stage.run_id, outcome.result.as_dict() | {"pending_before": outcome.pending})
            context.targets.reset()
        outcomes.append(outcome)
        if on_stage is not None:
            on_stage(outcome)
    return outcomes
