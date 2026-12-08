"""Fase 3: reconstroi a chave e os lotes de uma amostra a partir dos registros dos
subagentes. So le o banco; regrava `chave.jsonl` e `lote_NN.jsonl` da pasta.

    uv run python avulsos/fase3/recupera_amostra.py <pasta dos registros> [pasta da amostra]

Existe porque, em 2026-12-07, uma segunda chamada de `amostra_classes.py --regras`
regravou por cima a amostra `conferencia_classes2/` ja conferida (as respostas ficaram).
Os registros dos subagentes (`agent-*.jsonl` do workflow) guardam cada linha de lote que
eles leram; o item volta a ser achado no banco por descricao, objeto, unidade e preco.
O estrato e refeito com as regras do disco (`sai_novo` ou `passa`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector import categories, item_rules, scope_rules
from pncp_collector.config import settings
from pncp_collector.stages.base import default_repository_factory


def lines_read(folder: Path) -> dict[str, dict]:
    items: dict[str, dict] = {}

    def walk(value) -> None:
        if isinstance(value, str):
            for part in value.split("\n"):
                part = part.split("\t", 1)[-1].strip()
                if part.startswith('{"id": "p'):
                    try:
                        row = json.loads(part)
                    except ValueError:
                        continue
                    items[row["id"]] = row
        elif isinstance(value, dict):
            for inner in value.values():
                walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    for path in folder.glob("agent-*.jsonl"):
        for line in path.open(encoding="utf-8"):
            try:
                walk(json.loads(line))
            except ValueError:
                continue
    return items


def squeeze(value: str | None) -> str:
    return " ".join((value or "").split())


def main() -> None:
    items = lines_read(Path(sys.argv[1]))
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "data/export/fase3/conferencia_classes2")
    print("itens recuperados dos registros:", len(items))
    wanted = sorted({row["categoria"] for row in items.values()} | {"outros"})
    with default_repository_factory(settings)() as repo:
        rows = repo.session.execute(
            text(
                """
                select i.compra_key, i.numero_item, i.descricao, c.objeto, i.unidade_medida, i.valor_unitario_estimado
                  from itens i join compras c on c.compra_key = i.compra_key
                 where i.predicted_category = any(:wanted) and i.descricao is not null
                   and i.predicted_interest >= 0.2
                """
            ),
            {"wanted": wanted},
        ).all()
    index: dict[tuple, tuple] = {}
    for row in rows:
        key = (squeeze(row[2])[:500], squeeze(row[3])[:350], (row[4] or "").strip(), float(row[5]) if row[5] is not None else None)
        index.setdefault(key, row)
    rules = categories.scope()
    found = 0
    for old in out.glob("lote_*.jsonl"):
        old.unlink()
    with (out / "chave.jsonl").open("w", encoding="utf-8") as key_file:
        for item_id in sorted(items):
            item = items[item_id]
            row = index.get((item["descricao"], item["objeto_da_compra"], item["unidade"], item["preco_estimado"]))
            if row is None:
                continue
            found += 1
            category = item["categoria"]
            scope, source = rules.decide(category, row[2], row[4], item["preco_estimado"], objeto=row[3] or "")
            leaves = item_rules.excluded(category, row[2]) or not scope_rules.accepts(rules.nature(category), scope)
            batch = (int(item_id[1:]) - 1) // 100 + 1
            key_file.write(
                json.dumps(
                    {
                        "id": item_id,
                        "lote": batch,
                        "compra_key": row[0],
                        "numero_item": row[1],
                        "categoria": category,
                        "estrato": "sai_novo" if leaves else "passa",
                        "escopo": scope,
                        "fonte": source,
                        "recuperado": True,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            with (out / f"lote_{batch:02}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print("casados com o banco:", found, "sem par:", len(items) - found)


if __name__ == "__main__":
    main()
