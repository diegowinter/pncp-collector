"""Contrato de uma etapa do pipeline (docs/plano_pipeline/CONTRATOS.md, secao 1).

Uma etapa e uma classe pequena com `pending` (quanto falta, lido do banco) e `run`
(processa e grava). Nao guarda estado fora do banco: rodar duas vezes seguidas nao muda
nada nem gasta. As classes que fazem o trabalho (`Collector`, `Detailer`,
`FileDownloader`...) ficam por baixo.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from typing import Any

from rich.console import Console

from .. import categories as category_files
from ..config import Settings, settings as default_settings
from ..db import build_engine, build_session_factory, create_schema
from ..publish import load_targets
from ..publish_rules import Price, in_scope
from ..stage_db import StageRepository

STOPPED_BUDGET = "teto"
STOPPED_INTERRUPTED = "interrompido"


@dataclass(frozen=True)
class Scope:
    """O recorte de uma rodada: as categorias ativas (etapas 5 a 8; as etapas 1 a 4 valem
    para tudo) e o limiar de interesse. `compra_keys` so em piloto."""

    categories: tuple[str, ...]
    min_interest: float
    compra_keys: tuple[str, ...] | None = None


@dataclass
class Budget:
    """Teto de gasto das etapas pagas, em dolares: o que resta no dia e no mes."""

    day_limit: float = 0.0
    month_limit: float = 0.0
    spent_day: float = 0.0
    spent_month: float = 0.0

    @property
    def remaining(self) -> float:
        return max(0.0, min(self.day_limit - self.spent_day, self.month_limit - self.spent_month))

    def affordable(self, unit_cost: float) -> int:
        """Quantas unidades de custo `unit_cost` ainda cabem no teto."""
        if unit_cost <= 0:
            return 10**9
        return int(self.remaining / unit_cost + 1e-9)

    def spend(self, amount: float) -> None:
        self.spent_day += amount
        self.spent_month += amount


@dataclass
class StageResult:
    processed: int = 0
    #: enviado em lote, esperando voltar
    waiting: int = 0
    failed: int = 0
    cost_usd: float = 0.0
    #: None, "teto" (parou por falta de teto) ou "interrompido"
    stopped: str | None = None
    #: contagens proprias da etapa, para o registro da rodada
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "processed": self.processed,
            "waiting": self.waiting,
            "failed": self.failed,
            "cost_usd": round(self.cost_usd, 6),
            "stopped": self.stopped,
            "details": self.details,
        }


class Targets:
    """Os precos-alvo da rodada, lidos uma vez e relidos depois de cada etapa que roda."""

    def __init__(self, repository_factory: Callable[[], AbstractContextManager[StageRepository]]) -> None:
        self.repository_factory = repository_factory
        self._cache: tuple[Scope, list[Price]] | None = None

    def prices(self, scope: Scope) -> list[Price]:
        if self._cache is None or self._cache[0] != scope:
            with self.repository_factory() as repo:
                found = load_targets(repo, category_files.load(), scope.categories, scope.min_interest, scope.compra_keys)
            self._cache = (scope, found)
        return self._cache[1]

    def compra_keys(self, scope: Scope) -> list[str]:
        """As compras em que as etapas 5 a 7 trabalham: as que tem preco-alvo DENTRO do
        escopo (fase 3 do plano). Compra so com locacao, seguro ou peca nao baixa PDF."""
        rules = category_files.scope()
        return sorted({price.compra_key for price in self.prices(scope) if in_scope(price, rules)})

    def reset(self) -> None:
        self._cache = None


@dataclass
class StageContext:
    """O que toda etapa recebe: configuracao, console, banco e os precos-alvo."""

    config: Settings = field(default_factory=lambda: default_settings)
    console: Console = field(default_factory=Console)
    repository_factory: Callable[[], AbstractContextManager[StageRepository]] | None = None
    targets: Targets | None = None

    def __post_init__(self) -> None:
        if self.repository_factory is None:
            self.repository_factory = default_repository_factory(self.config)
        if self.targets is None:
            self.targets = Targets(self.repository_factory)


def default_repository_factory(config: Settings) -> Callable[[], AbstractContextManager[StageRepository]]:
    state: dict[str, Any] = {}

    @contextmanager
    def factory() -> Iterator[StageRepository]:
        if "sessions" not in state:
            engine = build_engine(config)
            create_schema(engine)
            state["sessions"] = build_session_factory(engine)
        with state["sessions"]() as session:
            yield StageRepository(session)

    return factory


class Stage:
    """Base das etapas. `name` e um dos oito nomes de CONTRATOS.md; `paid` diz se a etapa
    pode gastar (e entao respeita o `Budget`)."""

    name: str = ""
    paid: bool = False

    def __init__(self, context: StageContext | None = None) -> None:
        self.context = context or StageContext()
        #: rodada em `collection_runs` (quem roda a etapa preenche)
        self.run_id: int | None = None

    @property
    def config(self) -> Settings:
        return self.context.config

    @property
    def console(self) -> Console:
        return self.context.console

    def repo(self) -> AbstractContextManager[StageRepository]:
        return self.context.repository_factory()

    def compra_keys(self, scope: Scope) -> list[str]:
        return self.context.targets.compra_keys(scope)

    def prices(self, scope: Scope) -> Sequence[Price]:
        return self.context.targets.prices(scope)

    def pending(self, scope: Scope) -> int:
        raise NotImplementedError

    def run(self, scope: Scope, budget: Budget) -> StageResult:
        raise NotImplementedError
