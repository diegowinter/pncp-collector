"""`medir`: as metas do plano (docs/plano_pipeline/README.md) contra a lista de
conferencia (docs/plano_pipeline/GABARITO.md). Regras puras aqui; o banco entra por
`collect`.

Como ler o valor "agora" das medidas que vem da auditoria B (GABARITO.md, secao 4): cada
linha de B tem um veredito sobre o que foi entregue em 2026-11-29. A linha que continua
publicada com o mesmo documento, a mesma linha do PDF e o mesmo codigo mantem o veredito e
entra na conta. A que continua publicada com algo mudado nao da para afirmar pelo veredito
antigo: fica "a conferir" e sai da conta. A que deixou de ser publicada tambem sai, e e
contada a parte: com problema apontado (resolvido) ou sem problema (linha certa derrubada).

Todas as taxas de B sao PONDERADAS pelo estrato da amostra (peso = populacao / amostra),
como as do levantamento de 2026-12-05. As duas primeiras medidas tinham sido divulgadas
pela conta bruta na amostra (58% e 81%); a ponderada, que e a que vale daqui em diante, da
67,1% e 94,1%. A bruta continua impressa ao lado, para comparar com o numero antigo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

QUESITOS = ("escopo", "casamento", "preco", "codigo", "enriquecida", "linha")
ESSENTIAL = ("escopo", "casamento", "preco")
OK = "ok"

#: pontos de partida medidos em 2026-12-05 (docs/PONTOS_DE_FALHA_2026-12-05.md e GABARITO.md)
BASELINE = {
    "sem_apontamento": 67.1,
    "sem_apontamento_bruto": 57.8,
    "essencial_ok": 94.1,
    "essencial_ok_bruto": 80.8,
    "viatura_compra": 44.0,
    "preco_errado": 3.4,
    "codigo_contraditorio": 19.0,
    "casamento_errado": 0.6,
    "casamento_sem_base": 1.4,
    "sem_motivo": 5267,
    "entregues": 9091,
}
GOALS = {
    "sem_apontamento": 85.0,
    "essencial_ok": 97.0,
    "viatura_compra": 85.0,
    "preco_errado": 0.5,
    "codigo_contraditorio": 5.0,
    "sem_motivo": 0,
}


@dataclass(frozen=True)
class Verdict:
    """Uma linha da auditoria B (`audit_verdicts`)."""

    key: tuple[str, int, int]
    weight: float
    answers: Mapping[str, str]
    documento_id: str | None = None
    extracted_index: int | None = None
    codigo: str | None = None

    def ok(self, quesitos: Sequence[str]) -> bool:
        return all(self.answers.get(q) == OK for q in quesitos)


@dataclass
class BReport:
    total: int = 0
    #: continuam publicadas e iguais: e sobre elas que as taxas de "agora" sao contadas
    kept: int = 0
    #: continuam publicadas com documento, linha do PDF ou codigo diferente
    changed: int = 0
    #: sairam da publicacao tendo algum apontamento / sem nenhum problema no essencial
    removed_with_issue: int = 0
    removed_right: int = 0
    essential_right: int = 0
    rates: dict[str, float | None] = field(default_factory=dict)


def _share(verdicts: Sequence[Verdict], test: Any, weighted: bool = True) -> float | None:
    total = sum(v.weight if weighted else 1.0 for v in verdicts)
    if not total:
        return None
    return 100.0 * sum((v.weight if weighted else 1.0) for v in verdicts if test(v)) / total


def b_rates(verdicts: Sequence[Verdict]) -> dict[str, float | None]:
    """As taxas das metas sobre um conjunto de linhas de B."""
    return {
        "sem_apontamento": _share(verdicts, lambda v: v.ok(QUESITOS)),
        "sem_apontamento_bruto": _share(verdicts, lambda v: v.ok(QUESITOS), weighted=False),
        "essencial_ok": _share(verdicts, lambda v: v.ok(ESSENTIAL)),
        "essencial_ok_bruto": _share(verdicts, lambda v: v.ok(ESSENTIAL), weighted=False),
        "preco_errado": _share(verdicts, lambda v: v.answers.get("preco") != OK),
        "codigo_contraditorio": _share(verdicts, lambda v: v.answers.get("codigo") == "atributo_contraditorio"),
        "casamento_errado": _share(verdicts, lambda v: v.answers.get("casamento") == "errado"),
        "casamento_sem_base": _share(verdicts, lambda v: v.answers.get("casamento") == "sem_base"),
    }


def _same_line(verdict: Verdict, row: Mapping[str, Any]) -> bool:
    code = row.get("codigo_catalogo")
    return (
        verdict.documento_id == row.get("documento_id")
        and verdict.extracted_index == row.get("extracted_index")
        and (verdict.codigo or "") == (str(code) if code else "")
    )


def b_report(verdicts: Sequence[Verdict], published: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> BReport:
    """Separa as linhas de B nos casos da secao 4 do GABARITO e mede as taxas sobre as que
    continuam publicadas e iguais. `published`: chave do preco -> linha de `export_rows`."""
    report = BReport(total=len(verdicts))
    kept: list[Verdict] = []
    for verdict in verdicts:
        right = verdict.ok(ESSENTIAL)
        report.essential_right += right
        row = published.get(verdict.key)
        if row is None:
            if right:
                report.removed_right += 1
            else:
                report.removed_with_issue += 1
        elif _same_line(verdict, row):
            kept.append(verdict)
        else:
            report.changed += 1
    report.kept = len(kept)
    report.rates = b_rates(kept)
    return report


#: Chamadas de listagem de uma varredura completa, com 500 registros por pagina (medido em
#: 2026-12-05): 455 dias de atas por vigencia a 486 mil registros cada (973 chamadas por
#: dia) mais 401 dias de contratos por publicacao (1,93 milhao de registros, 4,3 mil
#: chamadas). E o denominador da meta "menos de 5%" da fase 2.
FULL_SCAN_CALLS = 455 * 973 + 4_300
GOAL_CALLS_PERCENT = 5.0


def collection_report(repo: Any) -> dict[str, Any]:
    """As medidas da coleta incremental (plano, fase 2), lidas do banco."""
    from sqlalchemy import text

    session = repo.session
    contratos_until, atas_until = session.execute(
        text(
            "select (select max(data_publicacao_pncp) from contratos), "
            "(select max(data_atualizacao_global) from atas)"
        )
    ).one()
    compras_without_items = session.execute(
        text("select count(*) from compras where items_status in ('pendente', 'erro')")
    ).scalar()
    items_without_prediction = session.execute(
        text("select count(*) from itens where descricao is not null and predicted_model is null")
    ).scalar()
    run = session.execute(
        text(
            """
            select started_at, stats from collection_runs
             where dataset = 'etapa:capas' and finished_at is not null and coalesce(stats->>'stopped', '') = ''
             order by id desc limit 1
            """
        )
    ).first()
    details = ((run[1] or {}).get("details") or {}) if run else {}
    calls = details.get("calls")
    return {
        "contratos_until": contratos_until,
        "atas_until": atas_until,
        "compras_without_items": compras_without_items or 0,
        "items_without_prediction": items_without_prediction or 0,
        "last_run_at": run[0] if run else None,
        "last_run_days": sum((details.get("days_before") or {}).values()) if run else None,
        "last_run_calls": calls,
        "last_run_calls_percent": 100.0 * calls / FULL_SCAN_CALLS if calls is not None else None,
    }


def collect(repo: Any, targets: Sequence[Any]) -> dict[str, Any]:
    """Le do banco o que o `medir` imprime. `targets`: os precos-alvo de agora."""
    session = repo.session
    from sqlalchemy import text

    verdicts = [
        Verdict(
            key=(row[0], row[1], row[2]),
            weight=float(row[3] or 0),
            answers={q: (row[4 + n] or "").strip().lower() for n, q in enumerate(QUESITOS)},
            documento_id=row[10],
            extracted_index=row[11],
            codigo=row[12],
        )
        for row in session.execute(
            text(
                """
                select compra_key, numero_item, sequencial_resultado, weight,
                       escopo, casamento, preco, codigo, enriquecida, linha,
                       documento_id, extracted_index, details->>'codigo_catalogo'
                  from audit_verdicts where audit = 'B'
                """
            )
        )
    ]
    published = {
        (row[0], row[1], row[2]): {"documento_id": row[3], "extracted_index": row[4], "codigo_catalogo": row[5]}
        for row in session.execute(
            text(
                "select compra_key, numero_item, sequencial_resultado, documento_id, extracted_index, codigo_catalogo "
                "from export_rows"
            )
        )
    }
    status = {
        (row[0], row[1], row[2]): (row[3], row[4])
        for row in session.execute(
            text("select compra_key, numero_item, sequencial_resultado, status, reason from price_status")
        )
    }
    inside, decided = session.execute(
        text(
            """
            select count(*) filter (where d.scope_final = 'dentro' and coalesce(p.reason, '') not like 'fora_escopo:%'),
                   count(*)
              from price_status p join description_decisions d using (description_key)
             where p.category = 'viatura'
            """
        )
    ).one()
    keys = {price.key for price in targets}
    return {
        "b": b_report(verdicts, published),
        "b_all": b_rates(verdicts),
        "published": len(published),
        "targets": len(keys),
        "without_status": len(keys - set(status)),
        "held_without_reason": sum(1 for state, reason in status.values() if state == "retido" and not reason),
        "viatura_inside": inside,
        "viatura_decided": decided,
    }
