"""Pipeline end-to-end com API e banco falsos (sem rede, sem Postgres)."""

from datetime import date, timedelta

import pytest

from pncp_collector.config import Settings
from pncp_collector.filters import ATA_FIELDS, CONTRATO_FIELDS, DiscardReason
from pncp_collector.models import Ata, Contrato
from pncp_collector.pipeline import Collector

TODAY = date(2026, 9, 8)


class FakeSession:
    """Sessao minima: guarda os upserts em memoria."""

    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def add(self, obj):
        obj.id = 1

    def commit(self):
        pass

    def flush(self):
        pass

    def get(self, model, ident):
        return None


@pytest.fixture
def collector(monkeypatch):
    store: dict[str, list[dict]] = {"atas": [], "contratos": []}

    config = Settings(database_url="postgresql+psycopg://x/y", request_delay=0.0)
    instance = Collector.__new__(Collector)
    instance.config = config
    from rich.console import Console

    instance.console = Console(quiet=True)
    instance.session_factory = lambda: FakeSession(store)
    instance.store = store

    def fake_upsert(session, model, rows):
        key = "atas" if model is Ata else "contratos"
        session.store[key].extend(rows)
        return len(rows)

    store["done"] = set()
    store["pages"] = {}  # (dataset, reference, day) -> pagina gravada

    def fake_load_done_days(session, dataset, reference):
        return {day for (ds, ref, day) in session.store["done"] if (ds, ref) == (dataset, reference)}

    def fake_mark_day_done(session, dataset, reference, day, records):
        session.store["done"].add((dataset, reference, day))
        session.store["pages"].pop((dataset, reference, day), None)

    def fake_load_partial_days(session, dataset, reference):
        return {
            day: page
            for (ds, ref, day), page in session.store["pages"].items()
            if (ds, ref) == (dataset, reference)
        }

    def fake_save_day_progress(session, dataset, reference, day, pages_done, total_pages):
        session.store["pages"][(dataset, reference, day)] = pages_done

    monkeypatch.setattr("pncp_collector.pipeline.upsert", fake_upsert)
    monkeypatch.setattr("pncp_collector.pipeline.load_done_days", fake_load_done_days)
    monkeypatch.setattr("pncp_collector.pipeline.mark_day_done", fake_mark_day_done)
    monkeypatch.setattr("pncp_collector.pipeline.load_partial_days", fake_load_partial_days)
    monkeypatch.setattr("pncp_collector.pipeline.save_day_progress", fake_save_day_progress)
    return instance


def paged(fetch):
    """Adapta um fetch(client, dia) -> registros para o formato por pagina (1 pagina)."""

    def fetch_pages(client, day, start_page):
        records = list(fetch(client, day))
        if records:
            yield 1, 1, records

    return fetch_pages


def run_dataset(collector, monkeypatch, dataset, pages, ata_keys=None):
    from pncp_collector import pipeline

    class FakeClient:
        def __init__(self, config, on_page=None):
            self.on_page = on_page

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stop(self):
            pass

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)

    def fetch(client, day):
        return iter(pages.get(day, []))

    normalize = (
        pipeline.normalize_ata if dataset == "atas" else pipeline.normalize_contrato
    )
    model = Ata if dataset == "atas" else Contrato
    fields = ATA_FIELDS if dataset == "atas" else CONTRATO_FIELDS
    days = sorted(pages)
    return collector._run(
        dataset=dataset,
        days=days,
        today=TODAY,
        fetch=paged(fetch),
        normalize=normalize,
        model=model,
        fields=fields,
        seen=set(),
        ata_keys=ata_keys,
    )


def ata_payload(pncp_id, signed="2026-06-01", compra="C-1"):
    return {
        "numeroControlePNCPAta": pncp_id,
        "numeroControlePNCPCompra": compra,
        "dataAssinatura": signed,
        "vigenciaInicio": signed,
        "vigenciaFim": "2027-01-01",
        "cancelado": False,
    }


def test_dedup_de_atas_entre_dias(collector, monkeypatch):
    pages = {
        date(2026, 9, 1): [ata_payload("A-1"), ata_payload("A-2")],
        date(2026, 9, 2): [ata_payload("A-1"), ata_payload("A-3")],
    }
    stats = run_dataset(collector, monkeypatch, "atas", pages)

    assert stats.fetched == 4
    assert stats.duplicates == 1
    assert stats.kept == 3
    stored = {row["numero_controle_pncp_ata"] for row in collector.store["atas"]}
    assert stored == {"A-1", "A-2", "A-3"}


def test_atas_antigas_sao_descartadas(collector, monkeypatch):
    pages = {
        date(2026, 9, 1): [
            ata_payload("A-1"),
            ata_payload("A-velha", signed="2023-06-16"),
        ]
    }
    stats = run_dataset(collector, monkeypatch, "atas", pages)

    assert stats.kept == 1
    assert stats.discarded[DiscardReason.OLD_SIGNATURE] == 1


DERIVADOS = {
    date(2026, 9, 1): [
        {
            "numeroControlePNCP": "K-1",
            "numeroControlePncpAta": "A-1",
            "dataAssinatura": "2026-08-01",
        },
        {
            "numeroControlePNCP": "K-2",
            "numeroControlePncpCompra": "C-9",
            "dataAssinatura": "2026-08-01",
        },
        {
            "numeroControlePNCP": "K-3",
            "numeroControlePncpCompra": "C-outra",
            "dataAssinatura": "2026-08-01",
        },
    ]
}


def test_derivado_de_ata_por_padrao_e_mantido_e_marcado(collector, monkeypatch):
    stats = run_dataset(
        collector, monkeypatch, "contratos", DERIVADOS, ata_keys=({"A-1"}, {"C-9"})
    )

    assert stats.derived_from_ata == 2
    assert stats.kept == 3
    assert stats.discarded[DiscardReason.DERIVED_FROM_ATA] == 0

    rows = {row["numero_controle_pncp"]: row for row in collector.store["contratos"]}
    assert rows["K-1"]["derived_from_ata"] and rows["K-1"]["derivation_match"] == "ata"
    assert rows["K-2"]["derived_from_ata"] and rows["K-2"]["derivation_match"] == "compra"
    assert rows["K-3"]["derived_from_ata"] is False
    assert rows["K-3"]["derivation_match"] is None


def test_derivado_de_ata_e_descartado_quando_configurado(collector, monkeypatch):
    collector.config = collector.config.model_copy(
        update={"discard_derived_contracts": True}
    )
    stats = run_dataset(
        collector, monkeypatch, "contratos", DERIVADOS, ata_keys=({"A-1"}, {"C-9"})
    )

    assert stats.derived_from_ata == 2
    assert stats.discarded[DiscardReason.DERIVED_FROM_ATA] == 2
    kept = [row["numero_controle_pncp"] for row in collector.store["contratos"]]
    assert kept == ["K-3"]


def test_marca_suspeitos_sem_descartar(collector, monkeypatch):
    pages = {
        date(2026, 9, 1): [
            {
                "numeroControlePNCPAta": "A-9",
                "dataAssinatura": "2026-05-01",
                "vigenciaInicio": "2026-04-01",
                "vigenciaFim": "2054-10-23",
            }
        ]
    }
    stats = run_dataset(collector, monkeypatch, "atas", pages)

    assert stats.kept == 1
    assert stats.suspicious == 1
    assert len(collector.store["atas"][0]["suspicious_reasons"]) == 2


def test_dia_com_falha_nao_derruba_a_varredura(collector, monkeypatch):
    from pncp_collector.client import DayFetchError
    from pncp_collector import pipeline

    class FakeClient:
        def __init__(self, config, on_page=None):
            self.on_page = on_page

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stop(self):
            pass

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)

    def fetch(client, day):
        if day == date(2026, 9, 1):
            raise DayFetchError("429 sem fim")
        return iter([ata_payload("A-1")])

    stats = collector._run(
        dataset="atas",
        days=[date(2026, 9, 1), date(2026, 9, 2)],
        today=TODAY,
        fetch=paged(fetch),
        normalize=pipeline.normalize_ata,
        model=Ata,
        fields=ATA_FIELDS,
        seen=set(),
    )

    assert stats.failed_days == ["2026-09-01"]
    assert stats.kept == 1


# --- fase 1 em paralelo ------------------------------------------------------


def run_days(collector, monkeypatch, days, fetch, concurrency):
    from pncp_collector import pipeline

    class FakeClient:
        def __init__(self, config, on_page=None):
            self.on_page = on_page

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stop(self):
            pass

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)
    collector.config = collector.config.model_copy(
        update={"list_concurrency": concurrency}
    )
    return collector._run(
        dataset="atas",
        days=days,
        today=TODAY,
        fetch=paged(fetch),
        normalize=pipeline.normalize_ata,
        model=Ata,
        fields=ATA_FIELDS,
        seen=set(),
    )


def test_concorrencia_grava_na_ordem_de_chegada_sem_perder_dia(collector, monkeypatch):
    """Cada pagina e gravada quando chega: dia lento nao segura os outros."""
    import time

    days = [date(2026, 9, d) for d in range(1, 6)]

    def fetch(client, day):
        time.sleep((6 - day.day) * 0.01)  # os primeiros dias sao os mais lentos
        return iter([ata_payload(f"A-{day.day}")])

    stats = run_days(collector, monkeypatch, days, fetch, concurrency=5)

    assert stats.kept == 5
    gravados = [row["numero_controle_pncp_ata"] for row in collector.store["atas"]]
    assert sorted(gravados) == ["A-1", "A-2", "A-3", "A-4", "A-5"]
    assert gravados[0] == "A-5"
    assert collector.store["done"] == {("atas", TODAY, d) for d in days}


def test_concorrencia_mantem_o_dedup_entre_dias(collector, monkeypatch):
    days = [date(2026, 9, d) for d in range(1, 5)]
    pages = {
        days[0]: [ata_payload("A-1"), ata_payload("A-2")],
        days[1]: [ata_payload("A-1"), ata_payload("A-3")],
        days[2]: [ata_payload("A-2"), ata_payload("A-3")],
        days[3]: [ata_payload("A-4")],
    }

    def fetch(client, day):
        return iter(pages[day])

    stats = run_days(collector, monkeypatch, days, fetch, concurrency=4)

    assert stats.kept == 4
    assert stats.duplicates == 3
    gravados = [row["numero_controle_pncp_ata"] for row in collector.store["atas"]]
    assert sorted(gravados) == ["A-1", "A-2", "A-3", "A-4"]


def test_concorrencia_busca_dias_em_paralelo(collector, monkeypatch):
    """Sanidade do ganho: 6 dias de 0,1 s com 6 workers nao levam 0,6 s."""
    import time

    days = [date(2026, 9, d) for d in range(1, 7)]

    def fetch(client, day):
        time.sleep(0.1)
        return iter([ata_payload(f"A-{day.day}")])

    started = time.monotonic()
    stats = run_days(collector, monkeypatch, days, fetch, concurrency=6)
    elapsed = time.monotonic() - started

    assert stats.kept == 6
    assert elapsed < 0.4, elapsed


def test_dia_com_falha_em_paralelo_nao_derruba_os_outros(collector, monkeypatch):
    from pncp_collector.client import DayFetchError

    days = [date(2026, 9, d) for d in range(1, 5)]

    def fetch(client, day):
        if day.day in (2, 3):
            raise DayFetchError("429 sem fim")
        return iter([ata_payload(f"A-{day.day}")])

    stats = run_days(collector, monkeypatch, days, fetch, concurrency=4)

    assert sorted(stats.failed_days) == ["2026-09-02", "2026-09-03"]
    assert stats.kept == 2


# --- barra auxiliar de paginas ----------------------------------------------


def test_page_tracker_soma_paginas_e_total_parcial():
    """O total cresce conforme os dias comecam: so a primeira pagina de cada
    dia revela quantas ele tem."""
    from pncp_collector.pipeline import _PageTracker

    updates = []

    class FakeProgress:
        def update(self, task_id, **kwargs):
            updates.append(kwargs)

    tracker = _PageTracker(FakeProgress(), task_id=0)
    d1, d2 = date(2026, 9, 1), date(2026, 9, 2)

    tracker(d1, 1, 3)  # dia 1 tem 3 paginas
    assert updates[-1]["completed"] == 1 and updates[-1]["total"] == 3

    tracker(d1, 2, 3)  # nao soma de novo o total do mesmo dia
    assert updates[-1]["completed"] == 2 and updates[-1]["total"] == 3

    tracker(d2, 1, 2)  # dia 2 revela mais 2 paginas
    assert updates[-1]["completed"] == 3 and updates[-1]["total"] == 5
    assert "2 dias conhecidos" in updates[-1]["detail"]


def test_page_tracker_e_thread_safe():
    import threading

    from pncp_collector.pipeline import _PageTracker

    class FakeProgress:
        def update(self, task_id, **kwargs):
            pass

    tracker = _PageTracker(FakeProgress(), task_id=0)
    days = [date(2026, 9, 1) + timedelta(days=i) for i in range(8)]

    def worker(day):
        for page in range(1, 26):
            tracker(day, page, 25)

    threads = [threading.Thread(target=worker, args=(d,)) for d in days]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert tracker._fetched == 8 * 25
    assert tracker._known == 8 * 25


def test_cliente_avisa_cada_pagina_com_o_total_do_dia():
    """O contrato entre cliente e barra: (dia, pagina, totalPaginas)."""
    import httpx

    from pncp_collector.client import PNCPClient
    from pncp_collector.config import Settings

    vistos = []
    config = Settings(
        database_url="postgresql+psycopg://x/y", request_delay=0.0, page_size=10
    )
    c = PNCPClient(config, on_page=lambda d, p, t: vistos.append((d, p, t)))
    c._client = httpx.Client(
        base_url=config.base_url,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"data": [{"a": 1}], "totalPaginas": 3})
        ),
    )

    day = date(2026, 9, 1)
    assert len(list(c.iter_atas(day))) == 3
    assert vistos == [(day, 1, 3), (day, 2, 3), (day, 3, 3)]


def test_dias_concluidos_sao_marcados_e_pulados_na_retomada(collector, monkeypatch):
    pages = {
        date(2026, 9, 1): [ata_payload("A-1")],
        date(2026, 9, 2): [ata_payload("A-2")],
        date(2026, 9, 3): [ata_payload("A-3")],
    }
    collector.store["done"].add(("atas", TODAY, date(2026, 9, 1)))

    stats = run_dataset(collector, monkeypatch, "atas", pages)

    assert stats.fetched == 2  # o dia 1 ja estava feito
    assert {r["numero_controle_pncp_ata"] for r in collector.store["atas"]} == {"A-2", "A-3"}
    assert collector.store["done"] == {("atas", TODAY, d) for d in pages}


def test_dia_com_falha_nao_e_marcado_como_concluido(collector, monkeypatch):
    from pncp_collector import pipeline
    from pncp_collector.client import DayFetchError

    class FakeClient:
        def __init__(self, config, on_page=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)

    def fetch(client, day):
        if day == date(2026, 9, 1):
            raise DayFetchError("429 sem fim")
        return iter([ata_payload("A-1")])

    collector._run(
        dataset="atas",
        days=[date(2026, 9, 1), date(2026, 9, 2)],
        today=TODAY,
        fetch=paged(fetch),
        normalize=pipeline.normalize_ata,
        model=Ata,
        fields=ATA_FIELDS,
        seen=set(),
    )
    assert collector.store["done"] == {("atas", TODAY, date(2026, 9, 2))}


def test_pending_reference_acha_varredura_incompleta(collector):
    from pncp_collector import pipeline

    ref = date(2026, 9, 1)
    days = collector.ata_days(ref)
    collector.store["done"] |= {("atas", ref, d) for d in days[:10]}

    def fake_latest(session, datasets):
        refs = [r for (ds, r, _) in session.store["done"] if ds in datasets]
        return max(refs) if refs else None

    pipeline_latest = pipeline.latest_reference
    pipeline.latest_reference = fake_latest
    try:
        assert collector.pending_reference(["atas"]) == ref
        assert collector.pending_reference(["contratos"]) is None
        collector.store["done"] |= {("atas", ref, d) for d in days}
        assert collector.pending_reference(["atas"]) is None
        # `all`: atas completas mas contratos nem comecaram -> ainda pendente
        assert collector.pending_reference(["atas", "contratos"]) == ref
    finally:
        pipeline.latest_reference = pipeline_latest


# --- gravacao e retomada por pagina ------------------------------------------


def run_pages(collector, monkeypatch, days, fetch_pages, concurrency=2):
    from pncp_collector import pipeline

    class FakeClient:
        def __init__(self, config, on_page=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stop(self):
            pass

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)
    collector.config = collector.config.model_copy(update={"list_concurrency": concurrency})
    return collector._run(
        dataset="atas",
        days=days,
        today=TODAY,
        fetch=fetch_pages,
        normalize=pipeline.normalize_ata,
        model=Ata,
        fields=ATA_FIELDS,
        seen=set(),
    )


def test_cada_pagina_e_gravada_e_registrada(collector, monkeypatch):
    day = date(2026, 9, 1)

    def fetch_pages(client, d, start_page):
        for page in range(start_page, 4):
            yield page, 3, [ata_payload(f"A-{page}")]

    stats = run_pages(collector, monkeypatch, [day], fetch_pages, concurrency=1)

    assert stats.kept == 3
    assert ("atas", TODAY, day) in collector.store["done"]
    assert collector.store["pages"] == {}  # dia concluido nao deixa progresso parcial


def test_retomada_continua_da_pagina_seguinte(collector, monkeypatch):
    day = date(2026, 9, 1)
    collector.store["pages"][("atas", TODAY, day)] = 2
    starts = []

    def fetch_pages(client, d, start_page):
        starts.append(start_page)
        for page in range(start_page, 5):
            yield page, 4, [ata_payload(f"A-{page}")]

    stats = run_pages(collector, monkeypatch, [day], fetch_pages)

    assert starts == [3]
    assert stats.fetched == 2  # paginas 3 e 4
    assert ("atas", TODAY, day) in collector.store["done"]


def test_falha_no_meio_do_dia_guarda_as_paginas_ja_gravadas(collector, monkeypatch):
    from pncp_collector.client import DayFetchError

    day = date(2026, 9, 1)

    def fetch_pages(client, d, start_page):
        yield 1, 5, [ata_payload("A-1")]
        yield 2, 5, [ata_payload("A-2")]
        raise DayFetchError("429 sem fim")

    stats = run_pages(collector, monkeypatch, [day], fetch_pages)

    assert stats.failed_days == ["2026-09-01"]
    assert collector.store["pages"] == {("atas", TODAY, day): 2}
    assert collector.store["done"] == set()
    assert {r["numero_controle_pncp_ata"] for r in collector.store["atas"]} == {"A-1", "A-2"}


def test_erro_inesperado_no_worker_sobe_em_vez_de_travar(collector, monkeypatch):
    def fetch_pages(client, d, start_page):
        raise ValueError("bug")
        yield  # pragma: no cover

    with pytest.raises(ValueError, match="bug"):
        run_pages(collector, monkeypatch, [date(2026, 9, 1), date(2026, 9, 2)], fetch_pages)


def test_fila_limitada_segura_quem_baixa(collector, monkeypatch):
    """Memoria: com a gravacao lenta, os workers esperam em vez de acumular o dia."""
    import time

    from pncp_collector import pipeline

    produced = []

    def fetch_pages(client, d, start_page):
        for page in range(1, 51):
            produced.append(page)
            yield page, 50, [ata_payload(f"A-{d.day}-{page}")]

    in_flight = []
    original = pipeline.upsert

    def slow_upsert(session, model, rows):
        in_flight.append(len(produced) - len(in_flight) - 1)
        time.sleep(0.002)
        return original(session, model, rows)

    monkeypatch.setattr(pipeline, "upsert", slow_upsert)
    stats = run_pages(collector, monkeypatch, [date(2026, 9, 1)], fetch_pages, concurrency=1)

    assert stats.kept == 50
    # fila de 2 + a pagina em maos do worker: nunca muito a frente da gravacao
    assert max(in_flight) <= 4


# --- conexao com o banco caindo no meio ----------------------------------------


def _dropped_connection():
    from sqlalchemy.exc import OperationalError

    return OperationalError(
        "INSERT ...", {}, Exception("could not receive data from server: Connection timed out")
    )


def test_transacao_e_repetida_quando_a_conexao_cai(collector, monkeypatch):
    from pncp_collector import pipeline

    waits = []
    monkeypatch.setattr(pipeline.time, "sleep", waits.append)
    store = collector.store
    calls = {"n": 0}

    class FlakySession(FakeSession):
        def commit(self):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise _dropped_connection()

    collector.session_factory = lambda: FlakySession(store)

    result = collector._transaction("teste", lambda s: "ok")

    assert result == "ok"
    assert calls["n"] == 3
    assert waits == [2.0, 3.0]  # backoff exponencial entre as tentativas


def test_transacao_desiste_depois_do_limite(collector, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from pncp_collector import pipeline

    monkeypatch.setattr(pipeline.time, "sleep", lambda _: None)

    class DeadSession(FakeSession):
        def commit(self):
            raise _dropped_connection()

    collector.session_factory = lambda: DeadSession(collector.store)

    with pytest.raises(OperationalError):
        collector._transaction("teste", lambda s: None)


def test_pagina_sobrevive_a_queda_da_conexao(collector, monkeypatch):
    """A pagina e gravada mesmo que o primeiro commit falhe: upsert e idempotente."""
    from pncp_collector import pipeline

    monkeypatch.setattr(pipeline.time, "sleep", lambda _: None)
    store = collector.store
    failed = {"once": False}

    class FlakySession(FakeSession):
        def commit(self):
            if not failed["once"]:
                failed["once"] = True
                raise _dropped_connection()

    collector.session_factory = lambda: FlakySession(store)
    day = date(2026, 9, 1)

    def fetch_pages(client, d, start_page):
        yield 1, 1, [ata_payload("A-1")]

    stats = run_pages(collector, monkeypatch, [day], fetch_pages, concurrency=1)

    assert stats.kept == 1
    assert failed["once"]
    assert ("atas", TODAY, day) in store["done"]


# --- coleta incremental (plano, fase 2) ----------------------------------------


@pytest.fixture
def delta(collector, monkeypatch):
    """Banco de mentira da coleta incremental: capas gravadas (id -> raw), atas da base
    e o que cada pagina mandou reabrir."""
    from pncp_collector import pipeline

    state = {"stored": {}, "atas": (set(), set()), "changed": [], "reopen_asked": [], "seeded": [], "scanned": {}}
    collector.state = state
    monkeypatch.setattr(pipeline, "stored_capas", lambda s, model, ids: {i: state["stored"][i] for i in ids if i in state["stored"]})
    monkeypatch.setattr(pipeline, "derivation_keys", lambda s, atas, compras: state["atas"])
    monkeypatch.setattr(pipeline, "mark_capas_changed", lambda s, model, new, changed: state["changed"].append((list(new), list(changed))))

    def fake_reopen(session, keys, min_interest):
        state["reopen_asked"].append(sorted(set(keys)))
        return len(set(keys))

    monkeypatch.setattr(pipeline, "reopen_compras", fake_reopen)
    monkeypatch.setattr(pipeline, "seed_compras", lambda s, rows: state["seeded"].extend(rows))
    monkeypatch.setattr(pipeline, "load_delta_days", lambda s, dataset: dict(state["scanned"]))
    monkeypatch.setattr(pipeline, "latest_reference", lambda s, datasets: date(2026, 9, 5))
    return collector


COMPRA = "00394452000103-1-000019/2026"


def write_delta(collector, dataset, raws):
    from pncp_collector import pipeline

    return collector._write_delta_page(collector.session_factory(), pipeline.DELTAS[dataset], raws, TODAY, 0.5)


def test_pagina_incremental_grava_a_nova_e_a_alterada_e_pula_a_igual(delta):
    same = ata_payload("A-igual", compra=COMPRA)
    old = ata_payload("A-mudou", compra=COMPRA)
    delta.state["stored"] = {"A-igual": same, "A-mudou": old}
    changed = dict(old, vigenciaFim="2028-01-01")

    counts = write_delta(delta, "atas_alteradas", [dict(same), changed, ata_payload("A-nova", compra=COMPRA)])

    assert (counts.fetched, counts.kept, counts.new, counts.changed, counts.unchanged) == (3, 2, 1, 1, 1)
    assert {r["numero_controle_pncp_ata"] for r in delta.store["atas"]} == {"A-mudou", "A-nova"}
    assert delta.state["changed"] == [(["A-nova"], ["A-mudou"])]


def test_pagina_incremental_cria_a_compra_e_pede_os_itens_de_novo(delta):
    counts = write_delta(delta, "atas_alteradas", [ata_payload("A-1", compra=COMPRA), ata_payload("A-2", compra=COMPRA)])

    assert delta.state["reopen_asked"] == [[COMPRA]]
    assert counts.compras_reopened == 1
    seeded = delta.state["seeded"]
    assert {row["compra_key"] for row in seeded} == {COMPRA}
    assert seeded[0]["cnpj"] == "00394452000103" and seeded[0]["objeto_source"] == "ata"


def test_ata_cancelada_ja_gravada_e_regravada_como_cancelada(delta):
    old = ata_payload("A-1", compra=COMPRA)
    delta.state["stored"] = {"A-1": old}
    cancelled = dict(old, cancelado=True, dataCancelamento="2026-09-01")

    counts = write_delta(delta, "atas_alteradas", [cancelled, dict(ata_payload("A-2"), cancelado=True)])

    assert counts.changed == 1
    assert counts.discarded[DiscardReason.CANCELLED] == 1  # a cancelada que nunca esteve no banco
    assert [(r["numero_controle_pncp_ata"], r["cancelado"]) for r in delta.store["atas"]] == [("A-1", True)]


def test_capa_antiga_so_e_atualizada_se_ja_estava_no_banco(delta):
    old = ata_payload("A-velha", signed="2023-06-16")
    delta.state["stored"] = {"A-velha": old}

    counts = write_delta(
        delta, "atas_alteradas", [dict(old, vigenciaFim="2029-01-01"), ata_payload("A-outra-velha", signed="2023-06-16")]
    )

    assert counts.changed == 1
    assert counts.discarded[DiscardReason.OLD_SIGNATURE] == 1


def test_repetida_na_mesma_pagina_fica_a_ultima(delta):
    first = ata_payload("A-1")
    counts = write_delta(delta, "atas_alteradas", [first, dict(first, vigenciaFim="2030-01-01")])

    assert (counts.fetched, counts.duplicates, counts.kept) == (2, 1, 1)
    assert str(delta.store["atas"][0]["vigencia_fim"]) == "2030-01-01"


def test_contrato_incremental_marca_derivado_de_ata(delta):
    delta.state["atas"] = ({"A-1"}, {"C-9"})
    counts = write_delta(delta, "contratos_alterados", DERIVADOS[date(2026, 9, 1)])

    assert counts.kept == 3 and counts.derived_from_ata == 2
    rows = {row["numero_controle_pncp"]: row for row in delta.store["contratos"]}
    assert rows["K-1"]["derivation_match"] == "ata"
    assert rows["K-2"]["derivation_match"] == "compra"
    assert rows["K-3"]["derived_from_ata"] is False


def test_plano_incremental_parte_da_ultima_varredura_completa(delta):
    days = delta.delta_plan("atas_alteradas", TODAY, rescan_days=2)
    assert days == [date(2026, 9, 5), date(2026, 9, 6), date(2026, 9, 7)]

    delta.state["scanned"] = {d: TODAY for d in days}
    assert delta.delta_plan("atas_alteradas", TODAY, rescan_days=2) == []


def test_coleta_incremental_busca_so_os_dias_que_faltam(delta, monkeypatch):
    from pncp_collector import pipeline

    asked = []

    class FakeClient:
        list_calls = 7

        def __init__(self, config, on_page=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stop(self):
            pass

        def iter_atas_updated_pages(self, day, start_page):
            asked.append(day)
            yield 1, 1, [ata_payload(f"A-{day.day}", compra=COMPRA)]

    monkeypatch.setattr(pipeline, "PNCPClient", FakeClient)
    delta.state["scanned"] = {date(2026, 9, 5): TODAY, date(2026, 9, 6): TODAY}

    stats = delta.collect_delta("atas_alteradas", TODAY, min_interest=0.5, rescan_days=2)

    assert asked == [date(2026, 9, 7)]
    assert (stats.kept, stats.new, stats.calls) == (1, 1, 7)
    assert ("atas_alteradas", TODAY, date(2026, 9, 7)) in delta.store["done"]


# --- memoria ------------------------------------------------------------------


def test_heap_e_devolvido_a_cada_n_paginas(collector, monkeypatch):
    from pncp_collector import pipeline

    calls = []
    monkeypatch.setattr(pipeline, "release_heap", lambda: calls.append(1))
    day = date(2026, 9, 1)
    total = pipeline.TRIM_EVERY_PAGES * 2 + 5

    def fetch_pages(client, d, start_page):
        for page in range(start_page, total + 1):
            yield page, total, [ata_payload(f"A-{page}")]

    run_pages(collector, monkeypatch, [day], fetch_pages, concurrency=1)

    assert len(calls) == 2


def test_release_heap_nao_quebra_fora_do_linux():
    from pncp_collector.memory import release_heap

    assert release_heap() in (True, False)
