"""Fase 3: o orgao comprador separa o item de seguranca publica do civil? So leitura.

    uv run python avulsos/fase3/mede_orgao.py

Cruza os itens ja conferidos pelos subagentes (conferencia_classes/ e
conferencia_classes2/) com o nome do orgao e da unidade compradora (atas e contratos) e
compara, por categoria, tres jeitos de decidir quem segue:

    hoje      as regras do disco (contexto so no item e no objeto da compra)
    resgate   hoje + o orgao de seguranca SALVA o item que o contexto tiraria
              (o orgao nunca tira ninguem)
    dura      so segue se o orgao e de seguranca (ou o texto traz o contexto)... e
              tira o item de orgao que nao e de seguranca mesmo com contexto no texto

Para cada um: quantos certos seguem, quantos certos saem, quantos erros seguem.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories, item_rules, scope_rules
from pncp_collector.config import settings
from pncp_collector.stages.base import default_repository_factory

FOLDERS = ("data/export/fase3/conferencia_classes", "data/export/fase3/conferencia_classes2")
WATCH = ("bicicleta", "vestuario_operacional", "protecao_balistica", "equip_comunicacao", "arma_nao_letal", "arma_fogo", "municao")
#: orgao ou unidade de seguranca publica, defesa ou sistema penal (texto sem acento)
SECURITY = re.compile(
    r"polici|\bpm[a-z]{0,2}\b|\bpc[a-z]{0,2}\b|brigada militar|guarda (civil|municipal)|\bgcm\b|\bgm\b|seguranca|defesa social|"
    r"bombeiro|\bcbm|defesa civil|transito|\bdetran|militar|penal\b|penitenci|socioeducativ|ordem publica|"
    r"exercito|marinha|aeronautica|comando d[aeo]|batalhao|\bbpm\b|regimento|brigada|\bgrupamento|forca aerea|"
    r"justica e seguranca|\bsesp\b|\bssp\b|\bsejus|\bseap\b|\bsusepe\b|\bdepen\b|rodoviaria federal|\bprf\b|\bdpf\b"
)


def main() -> None:
    key, items, answers = {}, {}, {}
    for folder in map(Path, FOLDERS):
        for line in (folder / "chave.jsonl").open(encoding="utf-8"):
            r = json.loads(line)
            key[r["id"]] = r
        for path in folder.glob("lote_*.jsonl"):
            for line in path.open(encoding="utf-8"):
                r = json.loads(line)
                items[r["id"]] = r
        for path in folder.glob("resposta_*.csv"):
            with path.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.reader(f, delimiter=";"):
                    if len(row) >= 3 and row[0].strip() in key:
                        answers[row[0].strip()] = (row[1].strip().lower(), row[2].strip().lower())
    keys = sorted({k["compra_key"] for k in key.values()})
    with default_repository_factory(settings)() as repo:
        rows = repo.session.execute(
            text(
                """
                select numero_controle_pncp_compra, coalesce(nome_orgao, '') || ' | ' || coalesce(nome_unidade_orgao, '')
                  from atas where numero_controle_pncp_compra = any(:keys)
                union all
                select numero_controle_pncp_compra, coalesce(orgao_entidade_razao_social, '') || ' | ' || coalesce(unidade_orgao_nome_unidade, '')
                  from contratos where numero_controle_pncp_compra = any(:keys)
                """
            ),
            {"keys": keys},
        ).all()
    buyers: dict[str, set[str]] = defaultdict(set)
    for compra_key, name in rows:
        buyers[compra_key].add(scope_rules.plain(name))
    print(f"itens conferidos: {len(answers)}; compras com orgao achado: {sum(1 for k in keys if buyers.get(k))} de {len(keys)}")

    rules = categories.scope()
    table: dict[str, Counter] = defaultdict(Counter)
    examples: dict[tuple[str, str], list[str]] = defaultdict(list)
    for item_id, (nature, of_category) in answers.items():
        k, item = key[item_id], items.get(item_id)
        category = k["categoria"]
        if item is None or category not in WATCH:
            continue
        accepted = nature == "aquisicao"
        kind = "certo" if accepted and of_category == "sim" else "nao_sei" if nature == "nao_sei" or (accepted and of_category == "nao_sei") else "erro"
        names = buyers.get(k["compra_key"], set())
        security = any(SECURITY.search(name) for name in names)
        if item_rules.excluded(category, item["descricao"]):
            continue
        scope, source = rules.decide(category, item["descricao"], item["unidade"], item["preco_estimado"], objeto=item["objeto_da_compra"])
        today = scope_rules.accepts(rules.nature(category), scope)
        by_context = source == scope_rules.BY_CONTEXT
        if not today and not by_context:
            continue  # saiu por peca, servico, locacao: o orgao nao entra nessa conversa
        c = table[category]
        c[f"n_{kind}"] += 1
        c[f"orgao_{kind}"] += security
        c[f"hoje_{kind}"] += today
        rescue = today or (by_context and security)
        c[f"resgate_{kind}"] += rescue
        hard = security
        c[f"dura_{kind}"] += hard
        if kind == "certo" and today and not hard:
            examples[(category, "dura tira certo")].append(f"{item['descricao'][:70]} || {' / '.join(sorted(names))[:90]}")
        if kind == "erro" and rescue and not today:
            examples[(category, "resgate traz erro")].append(f"{item['descricao'][:70]} || {' / '.join(sorted(names))[:90]}")
        if kind == "certo" and rescue and not today:
            examples[(category, "resgate traz certo")].append(f"{item['descricao'][:70]} || {' / '.join(sorted(names))[:90]}")

    for category in WATCH:
        c = table[category]
        if not c["n_certo"] and not c["n_erro"]:
            continue
        print(f"\n{category}: certos {c['n_certo']}, erros {c['n_erro']}, nao sei {c['n_nao_sei']}")
        print(f"  orgao de seguranca: em {c['orgao_certo']} dos certos, {c['orgao_erro']} dos erros, {c['orgao_nao_sei']} dos nao sei")
        for way in ("hoje", "resgate", "dura"):
            keep_ok, keep_bad, keep_unknown = c[f"{way}_certo"], c[f"{way}_erro"], c[f"{way}_nao_sei"]
            total = keep_ok + keep_bad + keep_unknown
            rate = 100 * keep_ok / total if total else 0
            print(f"  {way:8} seguem {total:4}: certos {keep_ok:4} (perde {c['n_certo'] - keep_ok:3}), erros {keep_bad:4}, nao sei {keep_unknown:3}  -> {rate:.0f}% certo")
    print()
    for (category, what), found in sorted(examples.items()):
        print(f"{category} / {what}: {len(found)}")
        for line in found[:8]:
            print("   ", line)


if __name__ == "__main__":
    main()
