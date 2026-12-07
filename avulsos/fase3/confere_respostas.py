"""Fase 3: compara as respostas dos subagentes com a decisao do sistema. So le arquivos.

    uv run python avulsos/fase3/confere_respostas.py [--lista]

Le data/export/fase3/conferencia/chave.jsonl, lote_NN.jsonl e resposta_NN.csv.
Por categoria e estrato:

    saiu (regra_item, regra_objeto, modelo_sai): quantos o subagente diz que sao COMPRA
        (candidatos a compra deixada para tras) e em quantos a natureza bate;
    excluido: quantos o subagente diz que SAO da categoria e compra;
    passa: quantos o subagente diz que nao sao compra.

`--banco` troca a decisao guardada na chave (a da hora do sorteio) pela que esta gravada
no banco hoje: serve para conferir de novo depois de mudar regra e reaplicar.
`--lista` grava os casos de discordancia em discordancias.txt, para leitura.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path("data/export/fase3/conferencia")
OUT_STRATA = ("regra_item", "regra_objeto", "modelo_sai")
NATURES = {"aquisicao", "locacao", "servico", "seguro", "peca", "usado", "nao_sei"}


def from_database(key: dict) -> None:
    """Poe em cada linha da chave o escopo, a fonte e o estrato gravados no banco."""
    from sqlalchemy import text

    from pncp_collector import categories, scope_rules
    from pncp_collector.config import settings
    from pncp_collector.stages.base import default_repository_factory

    rules = categories.scope()
    with default_repository_factory(settings)() as repo:
        rows = repo.session.execute(
            text("select compra_key, numero_item, predicted_category, predicted_scope, scope_source from itens where compra_key = any(:keys)"),
            {"keys": sorted({k["compra_key"] for k in key.values()})},
        ).all()
    found = {(r[0], r[1]): r for r in rows}
    for k in key.values():
        _, _, category, scope, source = found[(k["compra_key"], k["numero_item"])]
        source = source or ""
        if category != k["categoria"]:
            stratum = "excluido"
        elif scope_rules.accepts(rules.nature(category), scope):
            stratum = "passa"
        elif source == scope_rules.BY_OBJECT:
            stratum = "regra_objeto"
        elif source.startswith(scope_rules.MODEL_PREFIX):
            stratum = "modelo_sai"
        else:
            stratum = "regra_item"
        k.update(estrato=stratum, escopo=scope or "indefinido", fonte=source or "sem_sinal")


def main() -> None:
    key = {}
    for line in (DIR / "chave.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        key[r["id"]] = r
    if "--banco" in sys.argv:
        from_database(key)
    items = {}
    for path in sorted(DIR.glob("lote_*.jsonl")):
        for line in path.open(encoding="utf-8"):
            r = json.loads(line)
            items[r["id"]] = r
    answers = {}
    bad = 0
    for path in sorted(DIR.glob("resposta_*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f, delimiter=";"):
                if not row or row[0].strip() == "id":
                    continue
                item_id, nature, of_category = row[0].strip(), row[1].strip().lower(), row[2].strip().lower()
                if item_id not in key or nature not in NATURES:
                    bad += 1
                    continue
                answers[item_id] = (nature, of_category, ";".join(row[3:]).strip())
    print(f"respostas: {len(answers)} de {len(key)} itens; linhas invalidas: {bad}")

    table: dict[tuple[str, str], Counter] = defaultdict(Counter)
    disagreements = []
    for item_id, (nature, of_category, why) in answers.items():
        k = key[item_id]
        group = (k["categoria"] if k["categoria"] in ("viatura", "arma_nao_letal") else "outras", k["estrato"])
        c = table[group]
        c["n"] += 1
        c[f"resp_{nature}"] += 1
        wrong = None
        if k["estrato"] in OUT_STRATA:
            if nature == "aquisicao":
                # peca/outro pelo piso: o bem da categoria nao esta sendo comprado; se o
                # subagente diz "compra" de outro bem (da_categoria = nao), nao e perda
                if of_category == "nao":
                    c["compra_de_outro_bem"] += 1
                else:
                    c["compra_que_saiu"] += 1
                    wrong = "compra_que_saiu"
            elif nature == "nao_sei":
                c["nao_sei"] += 1
            else:
                c["confirmado_fora"] += 1
                c["natureza_igual"] += nature == k["escopo"]
        elif k["estrato"] == "excluido":
            if of_category == "sim" and nature == "aquisicao":
                c["excluido_errado"] += 1
                wrong = "excluido_errado"
            else:
                c["confirmado_fora"] += 1
        else:  # passa
            if nature == "aquisicao" or nature == k["escopo"]:  # natureza que a categoria aceita
                c["compra"] += 1
                c["compra_da_categoria"] += of_category == "sim"
            elif nature == "nao_sei":
                c["nao_sei"] += 1
            else:
                c["passou_sem_ser_compra"] += 1
                wrong = "passou_sem_ser_compra"
        if wrong:
            disagreements.append((wrong, item_id, k, nature, of_category, why))

    for (category, stratum), c in sorted(table.items()):
        n = c["n"]
        if stratum in OUT_STRATA:
            print(
                f"{category:15} {stratum:13} n={n:4}  confirmado fora {c['confirmado_fora']:4} (natureza igual {c['natureza_igual']:4})  "
                f"nao sei {c['nao_sei']:3}  compra de outro bem {c['compra_de_outro_bem']:3}  COMPRA QUE SAIU {c['compra_que_saiu']:3} ({100 * c['compra_que_saiu'] / n:.1f}%)"
            )
        elif stratum == "excluido":
            print(f"{category:15} {stratum:13} n={n:4}  confirmado fora {c['confirmado_fora']:4}  EXCLUIDO ERRADO {c['excluido_errado']:3} ({100 * c['excluido_errado'] / n:.1f}%)")
        else:
            print(
                f"{category:15} {stratum:13} n={n:4}  compra {c['compra']:4} (da categoria {c['compra_da_categoria']:4})  nao sei {c['nao_sei']:3}  "
                f"PASSOU SEM SER COMPRA {c['passou_sem_ser_compra']:3} ({100 * c['passou_sem_ser_compra'] / n:.1f}%)"
            )
    if "--lista" in sys.argv:
        out = DIR / "discordancias.txt"
        with out.open("w", encoding="utf-8") as f:
            for wrong, item_id, k, nature, of_category, why in sorted(disagreements, key=lambda d: (d[0], d[2]["categoria"], d[2]["estrato"])):
                item = items[item_id]
                f.write(
                    f"{wrong}\t{item_id}\t{k['categoria']}\t{k['estrato']}\tsistema={k['escopo']} ({k['fonte'].split(':')[0]}:{k['fonte'].split(':')[-1][:14]})\t"
                    f"subagente={nature}/{of_category}: {why}\n"
                    f"    [{item['unidade']}] {item['preco_estimado']} {item['material_ou_servico']} | {item['descricao'][:230]}\n"
                    f"    objeto: {item['objeto_da_compra'][:230]}\n"
                )
        print(f"{len(disagreements)} discordancias em {out}")


if __name__ == "__main__":
    main()
