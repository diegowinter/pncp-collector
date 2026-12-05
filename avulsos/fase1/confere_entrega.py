"""Fase 1 do plano: compara a tabela `export_rows` (o que o `atualizar` publicou) com a
entrega de 2026-11-29, linha a linha, e diz por que cada diferenca existe.

    uv run python avulsos/fase1/confere_entrega.py [pasta de saida]

So le. A entrega vem de `data/export/auditoria_2026-12-05/scripts/rows.pkl` (as 9.091
linhas religadas ao preco, ao documento e a linha do PDF) e `offers2.pkl` (a categoria que
cada preco tinha em 29/11). Grava `diferencas.csv` na pasta de saida (padrao:
`data/export/fase1/`), uma linha por diferenca. Descartavel: serve a meta "reproduz as
9.091 linhas, com diferenca explicada" e ao diario da fase em ESTADO.md.
"""

from __future__ import annotations

import csv
import pickle
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine, build_session_factory
from pncp_collector.plaseg_export import DELIVERY_COLUMNS, export_file_row
from pncp_collector.stage_db import StageRepository

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "data" / "export" / "auditoria_2026-12-05" / "scripts"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "export" / "fase1"
CONTROL = [("Grupo PLASEG", "grupo_plaseg"), ("Tipo do Item", "tipo_item"), ("Confianca do Codigo", "confianca_codigo")]
COLUMNS = DELIVERY_COLUMNS + CONTROL


def main() -> None:
    delivered = pickle.load((AUDIT / "rows.pkl").open("rb"))
    old_offers = {o["key"]: o for o in pickle.load((AUDIT / "offers2.pkl").open("rb"))}
    by_key: dict[tuple, list[dict]] = {}
    for entry in delivered:
        key = (entry["o"]["compra_key"], entry["o"]["numero_item"], entry["o"]["seq"])
        by_key.setdefault(key, []).append(entry["r"])
    repeated = {key: rows for key, rows in by_key.items() if len(rows) > 1}

    with build_session_factory(build_engine(settings))() as session:
        repo = StageRepository(session)
        now = {(r.compra_key, r.numero_item, r.sequencial_resultado): r for r in repo.export_rows()}
        status = {
            (r[0], r[1], r[2]): r[3:]
            for r in session.execute(
                text("select compra_key, numero_item, sequencial_resultado, category, stage, status, reason, detail from price_status")
            )
        }
        predicted = {
            (r[0], r[1]): (r[2], r[3])
            for r in session.execute(
                text(
                    "select compra_key, numero_item, predicted_category, predicted_interest from itens "
                    "where (compra_key, numero_item) in (select compra_key, numero_item from itens_resultados where is_valid)"
                )
            )
        }

    # A religacao da auditoria (rows.pkl) juntou numa chave so os precos de um mesmo item que
    # sairam com todas as colunas iguais (mesmo fornecedor e valor, outro sequencial de
    # resultado). Sao precos distintos: cada linha a mais e devolvida ao sequencial dela.
    regrouped = 0
    for key, rows in list(repeated.items()):
        siblings = sorted(k for k in now if k[:2] == key[:2] and k not in by_key)
        while len(rows) > 1 and siblings:
            by_key[siblings.pop(0)] = [rows.pop()]
            regrouped += 1
    print(f"entrega: {len(delivered)} linhas ({regrouped} devolvidas ao proprio preco: a religacao da auditoria as tinha juntado)")
    print(f"export_rows: {len(now)} linhas | em comum: {len(set(by_key) & set(now))}")
    differences: list[dict] = []
    summary: Counter = Counter()

    for key, rows in by_key.items():
        if key in now:
            continue
        if key in status:
            category, stage, state, reason, detail = status[key]
            why = f"hoje: {stage} / {state} / {reason or ''} ({detail or ''})"
            kind = f"saiu: {state} em {stage}" + (f" ({reason})" if reason else "")
        else:
            before = (old_offers.get(key) or {}).get("cat")
            after, interest = predicted.get(key[:2], (None, None))
            why = (
                f"o item deixou de ser alvo: categoria {before} em 29/11; no classificador de 05/12, "
                f"categoria {after} e interesse {interest} (limiar 0,5)"
            )
            kind = "saiu: o classificador de 05/12 tirou o item do alvo (categoria ou interesse)"
        summary[kind] += len(rows)
        differences.append({"compra_key": key[0], "numero_item": key[1], "sequencial_resultado": key[2], "tipo": kind, "coluna": "", "entrega": rows[0]["Descricao Especifica"][:200], "agora": "", "explicacao": why})

    for key, row in now.items():
        if key in by_key:
            continue
        old = old_offers.get(key)
        if old is None:
            why = "preco que nao existia no casamento de 29/11"
        elif not old.get("delivered"):
            why = f"em 29/11: casamento {old.get('status')}, decisao {old.get('dec')} ({old.get('dec_motivo') or ''}), grupo {old.get('group')}"
        else:
            why = "?"
        kind = f"entrou: {row.category} por {row.codigo_atribuido_por or 'sem codigo'}"
        summary[kind] += 1
        differences.append({"compra_key": key[0], "numero_item": key[1], "sequencial_resultado": key[2], "tipo": kind, "coluna": "", "entrega": "", "agora": (row.descricao_especifica or "")[:200], "explicacao": why})

    same = changed = 0
    by_column: Counter = Counter()
    for key, rows in by_key.items():
        if key not in now:
            continue
        line = export_file_row(now[key], COLUMNS)
        # preco que a entrega trazia em duas linhas: vale a que bate com a de agora
        best = min(rows, key=lambda r: sum(1 for title, _ in COLUMNS if (r.get(title) or "") != line[title]))
        diffs = [title for title, _ in COLUMNS if (best.get(title) or "") != line[title]]
        if not diffs:
            same += 1
            continue
        changed += 1
        for title in diffs:
            by_column[title] += 1
            differences.append({"compra_key": key[0], "numero_item": key[1], "sequencial_resultado": key[2], "tipo": "coluna diferente", "coluna": title, "entrega": (best.get(title) or "")[:300], "agora": line[title][:300], "explicacao": ""})
    for key, rows in repeated.items():
        if len(rows) > 1:
            summary["entrega trazia o mesmo preco em mais de uma linha (a tabela tem uma por preco)"] += len(rows) - 1

    print(f"precos em comum: {same} com as {len(COLUMNS)} colunas iguais, {changed} com alguma coluna diferente")
    for title, count in by_column.most_common():
        print(f"    {count:>6}  {title}")
    print("diferencas de linha:")
    for kind, count in summary.most_common():
        print(f"    {count:>6}  {kind}")

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "diferencas.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["compra_key", "numero_item", "sequencial_resultado", "tipo", "coluna", "entrega", "agora", "explicacao"], delimiter=";")
        writer.writeheader()
        writer.writerows(differences)
    print(path, len(differences), "linhas")


if __name__ == "__main__":
    main()
