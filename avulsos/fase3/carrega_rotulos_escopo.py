"""Fase 3: carrega `scope_labels` a partir das decisoes ja gravadas (pode rodar de novo).

    uv run python avulsos/fase3/carrega_rotulos_escopo.py            # so conta
    uv run python avulsos/fase3/carrega_rotulos_escopo.py --gravar

Origem: `price_status` ligado a `description_decisions` pela `description_key`, como o
`medir` faz para "viatura que e compra de veiculo". Um rotulo por ITEM (compra + numero):

    aquisicao    decisao `dentro` e o preco nao saiu por `fora_escopo:*`
    seguro, locacao, servico, usado, peca
                 decisao `fora` (ou `dentro` tirada na publicacao) com esse tipo
    outro_bem    compra de um bem que nao e da categoria (maquina, reboque, airsoft...)
    preco_baixo  fora pelo piso de preco; o tipo nao foi identificado
    vago         compra do bem, mas a descricao nao diz qual (sai por falta de codigo)
    duvidoso     decisao `dentro` que o filtro de preco tirou da entrega, ou com a nota
                 "preco atipico": o revisor viu so a descricao; nao treina nem conta

Teste = md5(description_key) terminando em 0, 1 ou 2 (GABARITO.md, secao 3). O item com
precos em decisoes diferentes vai para o teste se alguma delas e de teste; o item com
rotulos que discordam entre os precos fica de fora.

Tem de rodar ANTES da primeira rodada do `publicar` com o escopo ligado: depois dela o
preco fora do escopo para na etapa `classificar` e perde a ligacao com a decisao.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict

from sqlalchemy import insert, text

from pncp_collector.config import settings
from pncp_collector.db import build_engine, build_session_factory
from pncp_collector.models import ScopeLabel

KINDS = {"seguro", "locacao", "servico", "usado", "peca"}

QUERY = """
select p.compra_key, p.numero_item, p.category, d.description_key, d.decided_by,
       d.scope_final, coalesce(p.reason, ''), coalesce(d.item_kind, ''), coalesce(d.note, ''),
       coalesce(p.detail, '')
  from price_status p join description_decisions d using (description_key)
 order by 1, 2, p.sequencial_resultado
"""


def label_of(scope_final: str, reason: str, item_kind: str, note: str, detail: str) -> str:
    if not reason.startswith("fora_escopo:"):
        if scope_final != "dentro":
            return "outro_bem"
        # o revisor disse "dentro" olhando a descricao, mas o preco denuncia outra coisa
        # (locacao mensal, seguro): saiu da entrega pelo filtro de preco. Nao e exemplo
        # confiavel de compra nem de fora.
        if reason == "preco_fora_da_faixa" or "atípico" in note.lower() or "atipico" in note.lower():
            return "duvidoso"
        return "aquisicao"
    kind = reason.split(":", 1)[1]
    if kind in KINDS:
        return kind
    if kind == "maquina":
        return "outro_bem"
    words = f"{item_kind} {note} {detail}".lower()
    if "abaixo de" in words:
        return "preco_baixo"
    if item_kind.strip().lower().startswith("vago"):
        return "vago"
    return "outro_bem"


def main() -> None:
    write = "--gravar" in sys.argv
    engine = build_engine(settings)
    by_item: dict[tuple[str, int], list[tuple]] = defaultdict(list)
    with build_session_factory(engine)() as session:
        for row in session.execute(text(QUERY)):
            by_item[(row[0], row[1])].append(row)
        rows, mixed = [], 0
        for (compra_key, numero_item), prices in by_item.items():
            labels = {label_of(*p[5:10]) for p in prices}
            if len(labels) > 1:
                mixed += 1
                continue
            first = prices[0]
            test = any(_is_test(session, p[3]) for p in prices)
            rows.append(
                {
                    "compra_key": compra_key,
                    "numero_item": numero_item,
                    "category": first[2],
                    "label": labels.pop(),
                    "split": "teste" if test else "treino",
                    "source": first[4],
                    "description_key": first[3],
                    "note": " | ".join(part for part in (first[7], first[8]) if part)[:500] or None,
                }
            )
        counts = Counter((r["category"], r["split"], r["label"]) for r in rows)
        for key in sorted(counts):
            print(*key, counts[key], sep="\t")
        print(f"itens: {len(rows)}; com rotulos que discordam (fora): {mixed}")
        if write:
            session.execute(text("delete from scope_labels where source in ('package_reviews', 'catalogo_automatico')"))
            for start in range(0, len(rows), 5000):  # a tabela nao tem `updated_at`: sem `db.upsert`
                session.execute(insert(ScopeLabel), rows[start : start + 5000])
            session.commit()
            print("gravado em scope_labels")


_MD5: dict[str, bool] = {}


def _is_test(session, key: str) -> bool:
    import hashlib

    if key not in _MD5:
        _MD5[key] = hashlib.md5(key.encode()).hexdigest()[-1] in "012"
    return _MD5[key]


if __name__ == "__main__":
    main()
