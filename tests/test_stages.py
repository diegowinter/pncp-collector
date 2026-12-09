"""Contrato das etapas e quem as roda (`stages`), com banco de mentira."""

from contextlib import contextmanager
from decimal import Decimal

import pytest

from pncp_collector import stages
from pncp_collector.stage_db import _same
from pncp_collector.stages import (
    STAGE_NAMES,
    STOPPED_BUDGET,
    STOPPED_INTERRUPTED,
    Budget,
    Scope,
    Stage,
    StageContext,
    StageResult,
    run_pipeline,
    select_stages,
)

SCOPE = Scope(categories=("viatura",), min_interest=0.5)


class FakeRepo:
    def __init__(self):
        self.runs = []  # [dataset, stats]

    def start_run(self, dataset):
        self.runs.append([dataset, None])
        return len(self.runs) - 1

    def finish_run(self, run_id, stats):
        self.runs[run_id][1] = stats

    def note_run_cost(self, run_id, cost):
        self.runs[run_id][1] = dict(self.runs[run_id][1] or {}) | {"cost_usd": cost, "partial": True}

    def run_cost(self, run_id):
        return float((self.runs[run_id][1] or {}).get("cost_usd") or 0)


class FakeTargets:
    def __init__(self):
        self.resets = 0

    def reset(self):
        self.resets += 1


def make_context():
    repo = FakeRepo()

    @contextmanager
    def factory():
        yield repo

    return StageContext(repository_factory=factory, targets=FakeTargets()), repo


def fake_stage(name, pending, result=None, paid=False, error=None, log=None):
    class Fake(Stage):
        def pending(self, scope):
            return pending

        def run(self, scope, budget):
            if log is not None:
                log.append((name, self.run_id))
            if error is not None:
                raise error
            if paid and budget.affordable(1.0) <= 0:
                return StageResult(stopped=STOPPED_BUDGET)
            return result or StageResult(processed=pending)

    Fake.name = name
    Fake.paid = paid
    return Fake


def test_as_oito_etapas_na_ordem_do_contrato():
    assert STAGE_NAMES == ("capas", "itens", "classificar", "precos", "pdfs", "casar", "codificar", "publicar")
    assert [s.name for s in stages.STAGES if s.paid] == ["pdfs", "casar", "codificar"]


def test_so_e_ate_escolhem_as_etapas():
    assert [s.name for s in select_stages()] == list(STAGE_NAMES)
    assert [s.name for s in select_stages(only="casar")] == ["casar"]
    assert [s.name for s in select_stages(until="classificar")] == ["capas", "itens", "classificar"]
    with pytest.raises(ValueError, match="etapa desconhecida"):
        select_stages(only="exportar")
    with pytest.raises(ValueError):
        select_stages(only="casar", until="pdfs")


def test_teto_de_gasto_vale_o_menor_entre_dia_e_mes():
    budget = Budget(day_limit=5, month_limit=20, spent_day=1, spent_month=18)
    assert budget.remaining == 2
    assert budget.affordable(0.5) == 4
    budget.spend(1.5)
    assert budget.remaining == pytest.approx(0.5) and budget.affordable(1.0) == 0
    assert Budget().affordable(0.002) == 0  # teto zero: nenhuma chamada paga


def test_roda_em_ordem_registra_cada_etapa_e_pula_a_que_nao_tem_o_que_fazer(monkeypatch):
    log = []
    fakes = (
        fake_stage("capas", 0, log=log),
        fake_stage("itens", 3, log=log),
        fake_stage("pdfs", 7, StageResult(processed=5, waiting=2, cost_usd=0.25), log=log),
    )
    monkeypatch.setattr(stages, "STAGES", fakes)
    monkeypatch.setattr(stages, "STAGE_NAMES", tuple(s.name for s in fakes))
    context, repo = make_context()
    seen = []
    outcomes = run_pipeline(context, scope=SCOPE, budget=Budget(1, 1), on_stage=seen.append)
    assert [(o.name, o.pending, o.result is not None) for o in outcomes] == [("capas", 0, False), ("itens", 3, True), ("pdfs", 7, True)]
    assert seen == outcomes
    assert log == [("itens", 0), ("pdfs", 1)]  # cada etapa recebe a propria rodada
    assert [dataset for dataset, _ in repo.runs] == ["etapa:itens", "etapa:pdfs"]  # capas nao deixou registro
    assert repo.runs[1][1] == {
        "processed": 5, "waiting": 2, "failed": 0, "cost_usd": 0.25, "stopped": None, "details": {}, "pending_before": 7,
    }  # fmt: skip
    assert context.targets.resets == 2  # os precos-alvo sao relidos depois de cada etapa que rodou


def test_etapa_paga_para_no_teto_e_as_seguintes_continuam(monkeypatch):
    fakes = (fake_stage("pdfs", 4, paid=True), fake_stage("publicar", 2))
    monkeypatch.setattr(stages, "STAGES", fakes)
    monkeypatch.setattr(stages, "STAGE_NAMES", ("pdfs", "publicar"))
    context, repo = make_context()
    outcomes = run_pipeline(context, scope=SCOPE, budget=Budget())
    assert outcomes[0].result.stopped == STOPPED_BUDGET and outcomes[0].result.cost_usd == 0
    assert outcomes[1].result.processed == 2
    assert repo.runs[0][1]["stopped"] == STOPPED_BUDGET


def test_interrupcao_fecha_o_registro_e_sobe(monkeypatch):
    fakes = (fake_stage("itens", 9, error=KeyboardInterrupt()), fake_stage("publicar", 2))
    monkeypatch.setattr(stages, "STAGES", fakes)
    monkeypatch.setattr(stages, "STAGE_NAMES", ("itens", "publicar"))
    context, repo = make_context()
    with pytest.raises(KeyboardInterrupt):
        run_pipeline(context, scope=SCOPE, budget=Budget())
    assert repo.runs == [["etapa:itens", StageResult(stopped=STOPPED_INTERRUPTED).as_dict() | {"pending_before": 9}]]


def test_gasto_gravado_lote_a_lote_sobrevive_a_interrupcao(monkeypatch):
    """Fase 8: a rodada derrubada depois de enviar um lote pago nao pode sumir do teto."""

    class Paid(Stage):
        name, paid = "pdfs", True

        def pending(self, scope):
            return 5

        def run(self, scope, budget):
            with self.repo() as repo:
                repo.note_run_cost(self.run_id, 0.83)  # um lote enviado
            raise KeyboardInterrupt()

    monkeypatch.setattr(stages, "STAGES", (Paid,))
    monkeypatch.setattr(stages, "STAGE_NAMES", ("pdfs",))
    context, repo = make_context()
    with pytest.raises(KeyboardInterrupt):
        run_pipeline(context, scope=SCOPE, budget=Budget())
    assert repo.runs[0][1]["cost_usd"] == 0.83 and repo.runs[0][1]["stopped"] == STOPPED_INTERRUPTED


def test_so_roda_a_etapa_pedida(monkeypatch):
    log = []
    fakes = (fake_stage("itens", 1, log=log), fake_stage("publicar", 1, log=log))
    monkeypatch.setattr(stages, "STAGES", fakes)
    monkeypatch.setattr(stages, "STAGE_NAMES", ("itens", "publicar"))
    context, _ = make_context()
    run_pipeline(context, only="publicar", scope=SCOPE, budget=Budget())
    assert [name for name, _ in log] == ["publicar"]


def test_linha_igual_nao_e_regravada():
    assert _same(Decimal("5538.4000"), Decimal("5538.4"))
    assert _same("", None) and _same(None, None) and _same([], [])
    assert _same(3, 3) and _same(["sem_uf"], ["sem_uf"])
    assert not _same(Decimal("1.0000"), Decimal("1.0001"))
    assert not _same(None, 0) and not _same("a", "b") and not _same([], ["sem_uf"])


def test_codificar_reenvia_descricao_presa_na_fila(monkeypatch):
    """Fase 7: a descricao que entrou na fila do catalogo numa rodada que caiu antes do
    envio (chave do Gemini recusada) volta a ser enviada, sem entrar de novo na fila."""
    from contextlib import contextmanager
    from types import SimpleNamespace

    from rich.console import Console

    from pncp_collector.stages.base import Budget, Scope, StageContext
    from pncp_collector.stages.codificar import CodificarStage

    class Repo:
        def count_waiting_catalog(self):
            return 0

        def catalog_unanswered(self, norms):
            return {"camera corporal x"} & set(norms)

        def catalog_unsent(self, norms):
            return {"camera corporal x"} & set(norms)

        def average_cost(self, model, default):
            return 0.001

    @contextmanager
    def factory():
        yield Repo()

    context = StageContext(config=SimpleNamespace(gemini_api_key="k"), console=Console(quiet=True), repository_factory=factory)
    stage = CodificarStage(context)
    calls = []
    monkeypatch.setattr(stage, "_plan", lambda repo, scope: ([], {"camera corporal x": {"descricao_norm": "camera corporal x"}}))
    monkeypatch.setattr(stage, "_save", lambda repo, decisions: 0)
    monkeypatch.setattr(stage, "_catalog", lambda repo, new, budget, unit, result, retry=False: calls.append((new, retry)) or 0)
    stage.run(Scope(("camera_corporal",), 0.5), Budget(8, 20))
    assert calls == [([], True)]
