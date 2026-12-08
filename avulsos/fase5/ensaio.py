"""Fase 5: ensaio das regras novas de casamento e de preco SEM gravar nada.

Roda, dentro de UMA transacao, a parte sem custo da etapa `casar` (regras em todas as
compras pendentes e releitura das respostas do modelo ja guardadas) e a etapa `publicar`;
mede (auditoria B, medidas da fase 5, o que entra e sai da tabela final) e DESFAZ tudo
(rollback). Nenhuma chamada paga, nenhuma rede.

    uv run python -u avulsos/fase5/ensaio.py > data/export/fase5/ensaio.log 2>&1

Com `--base` desliga as regras da fase 5 (nenhuma ligacao e rebaixada, o documento e
escolhido pela ordem antiga, sem faixa de preco, sem locacao pelo PDF, sem corte de nao
vencedor): e o que o casamento e a publicacao dariam HOJE com as regras antigas. Serve
para separar o efeito da fase 5 do efeito de o casamento nao rodar desde a fase 4.

Com `--gravar` faz o mesmo e confirma (commit) no fim: e a aplicacao de verdade, sem a
parte paga. So com o sim do Diego.
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from rich.console import Console
from sqlalchemy import text
from sqlalchemy.orm import Session

from pncp_collector import categories as category_files
from pncp_collector.config import Settings
from pncp_collector.db import build_engine
from pncp_collector.measure import ESSENTIAL, QUESITOS, collect, match_measures
from pncp_collector.publish import load_targets
from pncp_collector.stage_db import StageRepository
from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.base import Budget, StageResult
from pncp_collector.stages.casar import CasarStage
from pncp_collector.stages.publicar import PublicarStage

OUT = Path("data/export/fase5")


def old_rules() -> None:
    """Desliga, so neste processo, o que a fase 5 mudou no destino de um preco."""
    from dataclasses import replace

    from pncp_collector import match_prompt, match_rules, publish_rules
    from pncp_collector.plaseg_export import _best

    real_grade = match_rules.grade

    def grade(match, offer, doc, must_agree=()):
        graded = real_grade(match, offer, doc, ())
        return replace(graded, kind=match.kind, weak_reason=None)

    match_rules.grade = grade
    match_prompt.grade = grade
    match_rules._share_twins = lambda doc, offers, matches: matches
    match_prompt.one_line_one_item = lambda matches, taken, offers: list(matches)
    match_prompt.can_confirm = lambda offer, documents, must_agree=(): True
    publish_rules.best_link = _best
    publish_rules._monthly = lambda price, ctx: False
    publish_rules._outside_band = lambda row, ctx: None
    real_decide = publish_rules.decide
    publish_rules.decide = lambda price, ctx: real_decide(replace(price, is_winner=True), ctx)


def snapshot(session: Session) -> dict:
    rows = session.execute(
        text(
            "select compra_key, numero_item, sequencial_resultado, documento_id, extracted_index, valor_homologado, "
            "match_method, category from export_rows"
        )
    ).all()
    status = session.execute(
        text("select compra_key, numero_item, sequencial_resultado, stage, status, reason from price_status")
    ).all()
    return {
        "rows": {tuple(r[:3]): tuple(r[3:]) for r in rows},
        "status": {tuple(r[:3]): tuple(r[3:]) for r in status},
    }


def main() -> None:
    write = "--gravar" in sys.argv
    base = "--base" in sys.argv
    if base:
        assert not write, "--base e so para medir"
        old_rules()
    config = Settings()
    console = Console(stderr=True, quiet=True)
    engine = build_engine(config)
    connection = engine.connect()
    outer = connection.begin()

    @contextmanager
    def factory():
        # toda sessao usa a MESMA conexao; o commit dela so fecha um savepoint
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield StageRepository(session)

    context = StageContext(config=config, console=console, repository_factory=factory)
    scope = build_scope(context)
    started = time.perf_counter()
    try:
        with factory() as repo:
            before = snapshot(repo.session)
            before_b = collect(repo, load_targets(repo, category_files.load(), scope.categories, scope.min_interest))
        casar = CasarStage(context)
        with factory() as repo:
            state = casar._state(repo, scope)
        print(f"casar: {len(state['rules'])} compras para as regras; {state['open']} com preco em aberto; {state['waiting']} pedidos esperando")
        result = StageResult()
        casar.rules(scope, state["rules"], result)
        print("casar (regras):", json.dumps(result.details, ensure_ascii=False, default=str))
        context.targets.reset()
        from pncp_collector.matching import ModelMatcher, ModelMatchStats

        plan = ModelMatchStats()
        with factory() as repo:
            keys = casar.compra_keys(scope)
            opened = repo.open_match_offers(keys, config.extraction_max_attempts)
            print(f"precos em aberto depois das regras: {sum(len(v) for v in opened.values())} em {len(opened)} compras")
            # a parte sem custo da etapa com modelo: registra o que nenhum documento pode confirmar
            ModelMatcher(config, console, repository_factory=factory)._submit(None, repo, scope.min_interest, keys, None, plan, send=False)
            opened = repo.open_match_offers(keys, config.extraction_max_attempts)
            unit = repo.average_cost(__import__("pncp_collector.models", fromlist=["ItemMatchRequest"]).ItemMatchRequest, 0.01)
        print(
            f"pulados (nenhum documento pode confirmar): {plan.skipped_offers} precos; iriam ao modelo: {plan.planned} pedidos, "
            f"{sum(len(v) for v in opened.values())} precos em {len(opened)} compras, cerca de US$ {plan.planned * unit:.2f}"
        )
        published = PublicarStage(context).run(scope, Budget(0, 0, 0, 0))
        print("publicar:", json.dumps(published.details, ensure_ascii=False, default=str))
        with factory() as repo:
            again = casar._state(repo, scope)
            twice = PublicarStage(context)._sync(repo, PublicarStage(context).outcomes(repo, scope), dry_run=True)
            left = repo.session.execute(
                text("select count(distinct compra_key) from item_matches where price_check is null and compra_key = any(:keys)"),
                {"keys": casar.compra_keys(scope)},
            ).scalar()
        # sem o registro da rodada (o ensaio nao o grava), as compras com leitura de PDF mais
        # nova que a ultima rodada de casamento continuam na lista; o que nao pode sobrar e
        # compra do recorte com ligacao sem conferencia
        print(
            f"segunda rodada: {left} compras do recorte com ligacao sem conferencia; {len(again['rules'])} pela data da "
            f"ultima rodada; {again['open']} em aberto; publicar mudaria {twice}"
        )
        print(f"tempo: {time.perf_counter() - started:.0f}s")

        with factory() as repo:
            session = repo.session
            after = snapshot(session)
            targets = load_targets(repo, category_files.load(), scope.categories, scope.min_interest)
            data = collect(repo, targets)
            measures = match_measures(repo, category_files.price_bands())
            links: dict = {}
            for r in session.execute(
                text(
                    """
                    select m.compra_key, m.numero_item, m.sequencial_resultado, m.stage, m.method, m.kind,
                           m.confidence, m.price_check, m.quantity_check, m.weak_reason, m.documento_id, m.extracted_index
                      from item_matches m join audit_verdicts v using (compra_key, numero_item, sequencial_resultado)
                     where v.audit = 'B'
                    """
                )
            ):
                links.setdefault(tuple(r[:3]), []).append(tuple(r[3:]))
            verdicts = {
                tuple(r[:3]): r
                for r in session.execute(
                    text(
                        "select compra_key, numero_item, sequencial_resultado, row_id, escopo, casamento, preco, codigo, "
                        "enriquecida, linha, obs, stratum, weight from audit_verdicts where audit = 'B'"
                    )
                )
            }
        report(before, after, before_b, data, measures, verdicts, links, "base" if base else "novo")
    finally:
        if write:
            outer.commit()
            print("GRAVADO (commit).")
        else:
            outer.rollback()
            print("nada gravado (rollback).")
        connection.close()


def report(
    before: dict, after: dict, before_b: dict, data: dict, measures: dict, verdicts: dict, links: dict, label: str
) -> None:
    b0, b1 = before_b["b"], data["b"]
    print("\n== Auditoria B: antes -> depois ==")
    print(f"continuam iguais: {b0.kept} -> {b1.kept}; a conferir: {b0.changed} -> {b1.changed}")
    print(f"sairam com apontamento: {b0.removed_with_issue} -> {b1.removed_with_issue}")
    print(f"sairam certas no essencial: {b0.removed_right} -> {b1.removed_right} de {b1.essential_right}")
    for name in ("sem_apontamento", "essencial_ok", "preco_errado", "casamento_errado", "casamento_sem_base", "codigo_contraditorio"):
        fmt = lambda v: "-" if v is None else f"{v:.2f}%"  # noqa: E731
        print(f"  {name:22} {fmt(b0.rates.get(name))} -> {fmt(b1.rates.get(name))}")

    gone = set(before["rows"]) - set(after["rows"])
    new = set(after["rows"]) - set(before["rows"])
    moved = [k for k in set(before["rows"]) & set(after["rows"]) if before["rows"][k][:2] != after["rows"][k][:2]]
    repriced = [k for k in set(before["rows"]) & set(after["rows"]) if before["rows"][k][2] != after["rows"][k][2]]
    print(f"\n== Tabela final: {len(before['rows'])} -> {len(after['rows'])} ==")
    print(f"sairam {len(gone)}, entraram {len(new)}, mudaram de documento ou de linha {len(moved)}, mudaram de preco {len(repriced)}")
    print("por que sairam (etapa, situacao, motivo):")
    for key, count in Counter(after["status"].get(k, ("?", "sem estado", None)) for k in gone).most_common():
        print(f"  {count:6}  {key}")
    print("metodo das que sairam:")
    for key, count in Counter(before["rows"][k][3] for k in gone).most_common():
        print(f"  {count:6}  {key}")
    print("metodo das que entraram:")
    for key, count in Counter(after["rows"][k][3] for k in new).most_common():
        print(f"  {count:6}  {key}")

    print("\n== Linhas de B que sairam ==")
    weighted_right = total_right = 0.0
    out_rows = []
    for key, v in verdicts.items():
        right = all((v[4 + n] or "").strip().lower() == "ok" for n, q in enumerate(QUESITOS) if q in ESSENTIAL)
        total_right += float(v[12]) if right else 0.0
        if key in gone:
            weighted_right += float(v[12]) if right else 0.0
            out_rows.append((right, v, after["status"].get(key)))
    print(f"certas no essencial que sairam, com peso: {weighted_right:.0f} de {total_right:.0f} = {100 * weighted_right / total_right:.2f}%")
    summary = Counter((right, state[2] if state else None, v[11]) for right, v, state in out_rows)
    for (right, reason, stratum), count in sorted(summary.items(), key=lambda kv: (kv[0][0], -kv[1])):
        print(f"  {'CERTA' if right else 'com apontamento':16} {count:4}  {reason}  [{stratum}]")
    with (OUT / f"ensaio_{label}_b_que_sairam.txt").open("w", encoding="utf-8") as fh:
        for right, v, state in sorted(out_rows, key=lambda r: (not r[0], r[1][3])):
            fh.write(f"{v[3]} {'CERTA' if right else 'apontada'} cas={v[5]} preco={v[6]} esc={v[4]} estrato={v[11]} -> {state} | {v[10]}\n")
            was = before["rows"].get(tuple(v[:3]))
            fh.write(f"      antes: doc={was[0]} linha={was[1]} metodo={was[3]}\n")
            for link in links.get(tuple(v[:3]), []):
                fh.write(f"      agora: {link}\n")
    (OUT / f"ensaio_{label}_chaves.json").write_text(
        json.dumps({"saiu": sorted(map(list, gone)), "entrou": sorted(map(list, new))}), encoding="utf-8"
    )

    print("\n== Medidas da fase 5 ==")
    for name, value in measures.items():
        print(f"  {name}: {json.dumps(value, ensure_ascii=False, default=str)}")
    print(f"precos-alvo: {data['targets']}; sem estado: {data['without_status']}; retidos sem motivo: {data['held_without_reason']}")
    print("\n== Estado dos precos: antes -> depois ==")
    c0 = Counter(v for v in before["status"].values())
    c1 = Counter(v for v in after["status"].values())
    for key in sorted(set(c0) | set(c1), key=lambda k: -(c1.get(k, 0) + c0.get(k, 0))):
        if c0.get(key, 0) != c1.get(key, 0):
            print(f"  {c0.get(key, 0):6} -> {c1.get(key, 0):6}  {key}")


if __name__ == "__main__":
    main()
