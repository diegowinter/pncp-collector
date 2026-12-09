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
    # fase 3, no conjunto de teste de `scope_labels` (2026-12-06): dos itens que passam,
    # quantos sao compra do bem da categoria
    "escopo_viatura": 45.1,
    "escopo_arma_nao_letal": 74.9,
    "so_na_exportacao": 4079,
}
GOALS = {
    "sem_apontamento": 85.0,
    "essencial_ok": 97.0,
    "viatura_compra": 85.0,
    "preco_errado": 0.5,
    "codigo_contraditorio": 5.0,
    "sem_motivo": 0,
    "escopo_viatura": 85.0,
    "escopo_arma_nao_letal": 90.0,
    "compras_derrubadas": 2.0,
    "certas_derrubadas": 1.0,
    "pdfs_evitados": 40.0,
    "so_na_exportacao": 0,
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
    #: continuam publicadas com documento ou linha do PDF diferente (ou preco corrigido)
    changed: int = 0
    #: fase 6: continuam com o mesmo documento e a mesma linha, mas com OUTRO codigo. O
    #: veredito de escopo, casamento e preco continua valendo para elas; o de codigo e o
    #: de enriquecida, nao (vao para a conferencia nova)
    code_changed: int = 0
    #: sairam da publicacao tendo algum apontamento / sem nenhum problema no essencial
    removed_with_issue: int = 0
    removed_right: int = 0
    essential_right: int = 0
    #: as mesmas duas contagens com o peso do estrato: a amostra exagera de proposito os
    #: estratos pequenos e piores, entao a conta sem peso descreve a amostra, nao a entrega
    removed_right_weight: float = 0.0
    essential_right_weight: float = 0.0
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


#: aviso da linha cujo preco publicado deixou de ser o do PNCP (fase 5 do plano): o
#: veredito antigo de preco nao vale mais para ela
PRICE_CHANGED = "unitario_corrigido_pelo_pdf"


def _same_line(verdict: Verdict, row: Mapping[str, Any]) -> bool:
    return (
        verdict.documento_id == row.get("documento_id")
        and verdict.extracted_index == row.get("extracted_index")
        and PRICE_CHANGED not in (row.get("warnings") or ())
    )


def _same_code(verdict: Verdict, row: Mapping[str, Any]) -> bool:
    code = row.get("codigo_catalogo")
    return (verdict.codigo or "") == (str(code) if code else "")


#: taxas que dependem do codigo publicado: so valem para a linha que manteve o codigo
CODE_RATES = ("sem_apontamento", "sem_apontamento_bruto", "codigo_contraditorio")


def b_report(verdicts: Sequence[Verdict], published: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> BReport:
    """Separa as linhas de B nos casos da secao 4 do GABARITO e mede as taxas sobre as que
    continuam publicadas e iguais. `published`: chave do preco -> linha de `export_rows`."""
    report = BReport(total=len(verdicts))
    kept: list[Verdict] = []
    same_code: list[Verdict] = []
    for verdict in verdicts:
        right = verdict.ok(ESSENTIAL)
        report.essential_right += right
        report.essential_right_weight += verdict.weight if right else 0.0
        row = published.get(verdict.key)
        if row is None:
            if right:
                report.removed_right += 1
                report.removed_right_weight += verdict.weight
            else:
                report.removed_with_issue += 1
        elif _same_line(verdict, row):
            kept.append(verdict)
            if _same_code(verdict, row):
                same_code.append(verdict)
            else:
                report.code_changed += 1
        else:
            report.changed += 1
    report.kept = len(kept)
    report.rates = b_rates(kept)
    with_code = b_rates(same_code)
    for name in CODE_RATES:
        report.rates[name] = with_code[name]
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


def scope_outcomes(rows: Sequence[Sequence[Any]], rules: Any, target_rules: Sequence[Any], min_interest: float) -> list[tuple[str, str, bool]]:
    """(categoria, rotulo, passou) de cada item do TESTE de `scope_labels`, pelo que esta
    gravado em `itens` agora. `rows`: (categoria do rotulo, rotulo, categoria prevista,
    interesse, escopo, descricao). "Passou" = o item continua alvo da categoria do rotulo
    (`publish_rules.target_category`, com interesse acima do limiar) e a natureza gravada
    e a que a categoria quer. Item sem escopo gravado passa: e o ponto de partida."""
    from .publish_rules import target_category
    from .scope_rules import accepts

    outcomes = []
    for category, label, predicted, interest, scope, descricao in rows:
        is_target = interest is not None and float(interest) >= min_interest and target_category(predicted, descricao, target_rules) == category
        outcomes.append((category, label, bool(is_target and accepts(rules.nature(category), scope))))
    return outcomes


def scope_measures(repo: Any, targets: Sequence[Any], categories: Any, active: Sequence[str], min_interest: float) -> dict[str, Any]:
    """As medidas da fase 3 (GABARITO.md, secao 3): escopo no conjunto de teste, PDFs de
    compra que saiu do caminho e precos tirados por regra so na exportacao."""
    from sqlalchemy import text

    from . import categories as category_files
    from .publish_rules import in_scope, target_rules
    from .scope_classifier import scope_report

    session = repo.session
    rules = category_files.scope()
    rows = list(
        session.execute(
            text(
                """
                select l.category, l.label, i.predicted_category, i.predicted_interest, i.predicted_scope, i.descricao
                  from scope_labels l
                  join itens i on i.compra_key = l.compra_key and i.numero_item = l.numero_item
                 where l.split = 'teste'
                """
            )
        )
    )
    report = scope_report(scope_outcomes(rows, rules, target_rules(categories, active), min_interest))
    with_scope = session.execute(
        text(
            "select count(*) from scope_labels l join itens i on i.compra_key = l.compra_key "
            "and i.numero_item = l.numero_item where l.split = 'teste' and i.predicted_scope is not null"
        )
    ).scalar()
    all_compras = {price.compra_key for price in targets}
    staying = {price.compra_key for price in targets if in_scope(price, rules)}
    read = 0
    avoided = 0
    for (compra_key,) in session.execute(
        text(
            """
            select coalesce(a.compra_key, c.compra_key)
              from file_extractions e
              left join atas a on e.documento_tipo = 'ata' and a.numero_controle_pncp_ata = e.documento_id
              left join contratos c on e.documento_tipo = 'contrato' and c.numero_controle_pncp = e.documento_id
            """
        )
    ):
        if compra_key in all_compras:
            read += 1
            avoided += compra_key not in staying
    export_only = session.execute(
        text(
            """
            select count(*) from price_status
             where status = 'retido' and stage in ('codificar', 'publicar') and reason like 'fora_escopo:%'
               and (detail like 'unidade %' or detail like 'preco abaixo de %')
            """
        )
    ).scalar()
    return {
        "report": report,
        "test_rows": len(rows),
        "test_rows_with_scope": with_scope or 0,
        "files_read": read,
        "files_avoided": avoided,
        "files_avoided_percent": 100.0 * avoided / read if read else None,
        "export_only_rules": export_only or 0,
        "targets_in_scope": sum(1 for price in targets if in_scope(price, rules)),
    }


#: pontos de partida da leitura dos PDFs (fase 4 do plano), medidos em 2026-12-05
#: (docs/PONTOS_DE_FALHA_2026-12-05.md, secao 2) e as metas da fase
EXTRACTION_BASELINE = {
    "cut_discarded": 97,
    "atas_without_any_supplier": 250,
    "atas_without_document_supplier_percent": 17.0,
    "not_item_unflagged": 284,
    "sum_mismatch_unflagged": 2457,
    "cost_per_file": 0.0018,
}
EXTRACTION_GOALS = {
    "cut_discarded": 0,
    "atas_without_any_supplier": 50,
    "atas_without_document_supplier_percent": 5.0,
    "not_item_unflagged": 0,
    "sum_mismatch_unflagged": 0,
    "cost_per_file": 0.0018 * 1.2,
}


def extraction_measures(repo: Any, max_attempts: int | None) -> dict[str, Any]:
    """As medidas da fase 4 (leitura dos PDFs), lidas de `file_extractions`.

    "Sem marca" = linha que o conferidor de agora marcaria e que nao esta marcada no
    banco: recalcula as marcas de todo documento lido e compara com `checks.lines`."""
    from sqlalchemy import text

    from .extraction_rules import NOT_ITEM, SUM_MISMATCH, VERSION, flags_by_index
    from .file_rules import next_route

    session = repo.session
    cut = {"waiting": 0, "discarded": 0}
    queue: dict[str, int] = {}
    for ext, size, status, error, checks, attempts in session.execute(
        text(
            """
            select a.file_ext, a.size_bytes, e.status, e.error, e.checks, e.attempts
              from file_extractions e
              join arquivos a using (documento_tipo, documento_id, sequencial_documento)
             where e.status = 'erro'
            """
        )
    ):
        route = next_route(ext, size, status, error, checks, attempts or 0, max_attempts)
        if "MAX_TOKENS" in (error or ""):
            cut["discarded" if route is None else "waiting"] += 1
        name = "sem caminho" if route is None else route.name
        queue[name] = queue.get(name, 0) + 1
    unflagged = {NOT_ITEM: 0, SUM_MISMATCH: 0}
    flagged: dict[str, int] = {}
    documents = unchecked = 0
    for items, checks in session.execute(
        text("select items, checks from file_extractions where status = 'ok' and item_count > 0")
    ):
        documents += 1
        stored = (checks or {}).get("lines") or {}
        unchecked += (checks or {}).get("version") != VERSION
        for flags in stored.values():
            for flag in flags:
                name = flag.split(":")[0]
                flagged[name] = flagged.get(name, 0) + 1
        for index, flags in flags_by_index(items or []).items():
            have = {flag.split(":")[0] for flag in stored.get(index, [])}
            for name in unflagged:
                if any(flag.split(":")[0] == name for flag in flags) and name not in have:
                    unflagged[name] += 1
    atas, without_document, without_any = session.execute(
        text(
            """
            select count(*),
                   count(*) filter (where supplier_ni is null),
                   count(*) filter (where item_count > 0 and checks->>'supplier' = 'ausente')
              from file_extractions where documento_tipo = 'ata' and status = 'ok'
            """
        )
    ).one()
    cost, paid = session.execute(
        text("select avg(cost_usd), count(*) from file_extractions where cost_usd is not null")
    ).one()
    by_state = dict(
        session.execute(
            text(
                """
                select case when status <> 'ok' then status
                            when checks ? 'unreadable' then 'ilegivel'
                            when checks ? 'reread' then 'ok, volta ao Gemini'
                            else 'ok' end, count(*)
                  from file_extractions group by 1
                """
            )
        ).all()
    )
    return {
        "cut": cut,
        "queue": dict(sorted(queue.items())),
        "documents": documents,
        "unchecked": unchecked,
        "flagged": dict(sorted(flagged.items())),
        "unflagged": unflagged,
        "atas": atas or 0,
        "atas_without_document_supplier": without_document or 0,
        "atas_without_any_supplier": without_any or 0,
        "cost_per_file": float(cost) if cost is not None else None,
        "paid_files": paid or 0,
        "by_state": by_state,
    }


#: pontos de partida do casamento e do preco (fase 5 do plano), medidos em 2026-12-05
#: (docs/PONTOS_DE_FALHA_2026-12-05.md, secoes 3 e 5), e as metas da fase
MATCH_BASELINE = {
    "total_uncorrected": 30,
    "rental_published": 32,
    "outside_band_unchecked": 186,
    "not_winner_published": 18,
    "shared_lines": 184,
    "three_signals_unmatched": 136,
}
MATCH_GOALS = {
    "casamento_errado": 0.2,
    "casamento_sem_base": 0.3,
    "total_uncorrected": 0,
    "rental_published": 0,
    "outside_band_unchecked": 0,
    "not_winner_published": 0,
    "shared_lines": 0,
    "unchecked_without_warning": 0,
}


def match_measures(repo: Any, bands: Mapping[str, tuple[float | None, float | None]]) -> dict[str, Any]:
    """As medidas da fase 5 (casamento e preco), lidas de `export_rows` e de
    `item_matches`. As tres taxas da auditoria B (casamento errado, sem base, preco com
    problema) saem de `collect`; aqui estao as contagens por consulta."""
    from sqlalchemy import text

    session = repo.session
    scalar = lambda sql, **params: session.execute(text(sql), params).scalar() or 0  # noqa: E731
    outside = 0
    for category, (low, high) in bands.items():
        outside += scalar(
            """
            select count(*) from export_rows
             where category = :category and coalesce(price_check, '') not in ('igual', 'total_como_unitario')
               and ((cast(:low as numeric) is not null and valor_homologado < :low)
                    or (cast(:high as numeric) is not null and valor_homologado > :high))
            """,
            category=category,
            low=low,
            high=high,
        )
    by = lambda sql: dict(session.execute(text(sql)).all())  # noqa: E731
    return {
        "published": scalar("select count(*) from export_rows"),
        "by_price_check": by("select coalesce(price_check, 'sem conferencia'), count(*) from export_rows group by 1"),
        "by_confidence": by("select coalesce(match_confidence, 'sem conferencia'), count(*) from export_rows group by 1"),
        "by_warning": by(
            "select w, count(*) from export_rows, jsonb_array_elements_text(coalesce(warnings, '[]'::jsonb)) w group by 1"
        ),
        "held": by(
            """
            select reason, count(*) from price_status
             where status = 'retido' and (stage = 'casar' or reason in ('nao_vencedor', 'preco_fora_da_faixa'))
             group by 1
            """
        ),
        "weak_reasons": by(
            "select weak_reason, count(distinct (compra_key, numero_item, sequencial_resultado)) from item_matches "
            "where weak_reason is not null group by 1"
        ),
        "ungraded_links": scalar("select count(*) from item_matches where price_check is null"),
        # total lancado como unitario, publicado com o valor do PNCP
        "total_uncorrected": scalar(
            "select count(*) from export_rows where price_check = 'total_como_unitario' "
            "and not coalesce(warnings, '[]'::jsonb) ? 'unitario_corrigido_pelo_pdf'"
        ),
        # preco publicado que alguma ligacao unica diz ser valor mensal x N
        "rental_published": scalar(
            """
            select count(*) from export_rows x
             where exists (select 1 from item_matches m
                            where m.compra_key = x.compra_key and m.numero_item = x.numero_item
                              and m.sequencial_resultado = x.sequencial_resultado
                              and m.kind = 'unico' and m.price_check = 'mensal_x_n')
               and x.category <> 'camera_corporal'
            """
        ),
        "outside_band_unchecked": outside,
        "not_winner_published": scalar(
            "select count(*) from export_rows x join itens_resultados r using (compra_key, numero_item, sequencial_resultado) "
            "where not r.is_winner"
        ),
        # linha de PDF que e a ligacao unica de dois itens DIFERENTES (outro fornecedor ou
        # outro preco: itens gemeos podem dividir a linha), entre as ligacoes ja conferidas
        "shared_lines": scalar(
            """
            select count(*) from (
                select 1 from item_matches m
                  join itens_resultados r using (compra_key, numero_item, sequencial_resultado)
                 where m.kind = 'unico' and m.extracted_index is not null and m.price_check is not null
                 group by m.documento_tipo, m.documento_id, m.sequencial_documento, m.extracted_index
                having count(distinct left(r.ni_fornecedor, 8)) > 1
                    or max(r.valor_unitario_homologado) > 1.005 * min(r.valor_unitario_homologado)) t
            """
        ),
        # "Pronto quando" da fase: nenhuma linha publicada com preco nao conferido sem aviso
        "unchecked_without_warning": scalar(
            """
            select count(*) from export_rows
             where price_check is distinct from 'igual'
               and not coalesce(warnings, '[]'::jsonb) ?| array['unitario_corrigido_pelo_pdf', 'sem_preco_no_pdf']
            """
        ),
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
        (row[0], row[1], row[2]): {
            "documento_id": row[3],
            "extracted_index": row[4],
            "codigo_catalogo": row[5],
            "warnings": row[6],
        }
        for row in session.execute(
            text(
                "select compra_key, numero_item, sequencial_resultado, documento_id, extracted_index, codigo_catalogo, "
                "warnings from export_rows"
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
        "verdicts": verdicts,
        "published_map": published,
        "b_all": b_rates(verdicts),
        "published": len(published),
        "targets": len(keys),
        "without_status": len(keys - set(status)),
        "held_without_reason": sum(1 for state, reason in status.values() if state == "retido" and not reason),
        "viatura_inside": inside,
        "viatura_decided": decided,
    }


#: erros de item de um documento na auditoria A (GABARITO.md, secao 3)
A_ITEM_ERRORS = ("faltando", "inventados", "erros_valor", "erros_qtd")
#: metas da leitura confirmadas na fase 8 (fase-4-extracao.md, Metas)
A2_GOALS = {"docs_com_erro": 5.0, "faltando_longos": 2.0}


def _count_of(details: Mapping[str, Any], key: str) -> int:
    try:
        return int(float(details.get(key) or 0))
    except (TypeError, ValueError):
        return 0


def still_to_check(verdicts: Sequence[Verdict], published: Mapping[tuple[str, int, int], Mapping[str, Any]], rejudged: set[tuple[str, int, int]]) -> tuple[int, int]:
    """(linhas de B publicadas com outro documento ou linha, quantas delas ainda sem
    veredito novo). Zero na segunda = nenhuma "a conferir" (fase 8)."""
    changed = [v for v in verdicts if v.key in published and not _same_line(v, published[v.key])]
    return len(changed), sum(1 for v in changed if v.key not in rejudged)


def final_check(repo: Any) -> dict[str, Any]:
    """A conferencia final (fase 8): as taxas de B sobre a conferencia nova `B2` (linhas
    novas sorteadas da publicacao de agora, estrato `<categoria>|<metodo>`, com peso) e
    as medidas da leitura sobre `A2`. Sem `B2` ou `A2` no banco, os valores saem None."""
    from sqlalchemy import text

    rows = list(
        repo.session.execute(
            text(
                """
                select compra_key, numero_item, sequencial_resultado, weight, stratum,
                       escopo, casamento, preco, codigo, enriquecida, linha
                  from audit_verdicts where audit = 'B2'
                """
            )
        )
    )
    new = [
        Verdict(key=(r[0], r[1], r[2]), weight=float(r[3] or 0), answers={q: (r[5 + n] or "").strip().lower() for n, q in enumerate(QUESITOS)})
        for r in rows
        if r[4] and "|" in r[4]
    ]
    rejudged = {(r[0], r[1], r[2]) for r in rows}
    docs = [dict(r[1] or {}, stratum=r[0]) for r in repo.session.execute(text("select stratum, details from audit_verdicts where audit = 'A2'"))]
    with_error = [d for d in docs if any(_count_of(d, k) for k in A_ITEM_ERRORS)]
    long_docs = [d for d in docs if d["stratum"] == "longo"]
    in_pdf = sum(_count_of(d, "itens_no_pdf") for d in long_docs)
    missing = sum(_count_of(d, "faltando") for d in long_docs)
    return {
        "b2_rows": len(rows),
        "b2_new": len(new),
        "b2_rates": b_rates(new) if new else {},
        "b2_rejudged": rejudged,
        "a2_docs": len(docs),
        "a2_with_error": len(with_error),
        "a2_error_percent": 100.0 * len(with_error) / len(docs) if docs else None,
        "a2_long_items": in_pdf,
        "a2_long_missing": missing,
        "a2_missing_percent": 100.0 * missing / in_pdf if in_pdf else None,
    }


#: pontos de partida do codigo e da descricao (fase 6 do plano): levantamento de
#: 2026-12-05 (secoes 4, 6 e 7) e, para o conferidor, `export_rows` de 2026-12-08 antes
#: da fase (`data/export/fase6/medir_antes.log`)
CODE_BASELINE = {
    "contradiction_unflagged": 3175,
    "same_text_two_codes": 57,
    "without_type": 9602,
    "generic_percent": 2.9,
}
CODE_GOALS = {
    "codigo_contraditorio": 5.0,
    "contradiction_unflagged": 0,
    "same_text_two_codes": 0,
    "without_type": 0,
}
CODE_WARNINGS = ("codigo_generico", "codigo_nao_conferido")


def code_measures(repo: Any, families: Mapping[str, Any]) -> dict[str, Any]:
    """As medidas da fase 6 (codigo do catalogo e descricao), lidas de `export_rows`.
    `families`: categoria -> `code_rules.Family` (`publish.load_families`). O conferidor
    de atributos roda de novo sobre cada linha publicada: conta a que tem codigo que
    contradiz a descricao especifica e saiu sem aviso."""
    from sqlalchemy import text

    from .item_rules import normalize_descricao

    rows = list(
        repo.session.execute(
            text(
                "select category, codigo_catalogo, descricao_especifica, warnings, tipo_comparacao, confianca_codigo, "
                "descricao_enriquecida, marca from export_rows"
            )
        )
    )
    unflagged = generic = without_type = without_enriched = with_brand = 0
    codes: dict[tuple[str, str], set[Any]] = {}
    by_type: dict[tuple[str, str], int] = {}
    for category, code, specific, warnings, kind, confidence, enriched, brand in rows:
        warnings = warnings or ()
        family = families.get(category)
        if family is not None and code is not None and not any(w in warnings for w in CODE_WARNINGS):
            unflagged += bool(family.check(specific, code))
        generic += "codigo_generico" in warnings
        without_type += not kind
        without_enriched += not enriched
        with_brand += bool(brand)
        by_type[(category, kind or "(sem tipo)")] = by_type.get((category, kind or "(sem tipo)"), 0) + 1
        norm = normalize_descricao(specific or "")
        if norm and code is not None:
            codes.setdefault((category, norm), set()).add(code)
    total = len(rows)
    return {
        "rows": total,
        "contradiction_unflagged": unflagged,
        "same_text_two_codes": sum(1 for found in codes.values() if len(found) > 1),
        "without_type": without_type,
        "generic": generic,
        "generic_percent": 100.0 * generic / total if total else None,
        "without_enriched": without_enriched,
        "with_brand": with_brand,
        "by_type": by_type,
    }

