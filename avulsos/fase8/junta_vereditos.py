"""Fase 8: junta os vereditos do subagente (data/export/fase8/conferencia/<nome>_vereditos.csv)
a planilha do piloto (`linhas_conferencia.csv`) e grava
`data/export/categorias/<nome>/linhas_conferencia_ajudante.csv`, pronta para

    uv run pncp-collector categoria <nome> piloto --ler --arquivo <esse arquivo>

A planilha original fica em branco (e a do Diego). So arquivos, sem banco.

    uv run python avulsos/fase8/junta_vereditos.py drone_rpas [outra ...]
"""
import sys
from collections import Counter
from pathlib import Path

from pncp_collector.category_rules import PILOT_COLUMNS, QUESITOS, read_csv, write_csv


def merge(name):
    base = Path(f"data/export/categorias/{name}")
    lines = read_csv((base / "linhas_conferencia.csv").read_text(encoding="utf-8"))
    # leitura propria: o subagente as vezes poe `;` dentro da obs (a obs leva o resto)
    columns = ("id", *QUESITOS, "obs")
    verdicts = {}
    text = Path(f"data/export/fase8/conferencia/{name}_vereditos.csv").read_text(encoding="utf-8").lstrip("﻿")
    for raw in text.splitlines()[1:]:
        parts = raw.split(";", len(columns) - 1)
        if len(parts) >= len(columns) - 1 and parts[0].strip():
            verdicts[parts[0].strip()] = dict(zip(columns, (p.strip() for p in parts)))
    missing = [line["id"] for line in lines if line["id"] not in verdicts]
    extra = sorted(set(verdicts) - {line["id"] for line in lines})
    for line in lines:
        verdict = verdicts.get(line["id"])
        if verdict:
            for column in (*QUESITOS, "obs"):
                line[column] = (verdict.get(column) or "").strip()
    target = base / "linhas_conferencia_ajudante.csv"
    target.write_text("﻿" + write_csv(lines, PILOT_COLUMNS), encoding="utf-8")
    good = sum(1 for line in lines if all((line.get(q) or "").lower() == "ok" for q in ("escopo", "casamento", "preco")))
    print(f"{name}: {len(lines)} linhas, {len(verdicts)} vereditos, faltam {len(missing)} {missing[:5]}, sobram {extra[:5]}")
    print(f"  escopo+casamento+preco ok: {good} de {len(lines)} ({100 * good / max(1, len(lines)):.0f}%)")
    for q in ("escopo", "casamento", "preco", "codigo"):
        print(f"  {q}: {dict(Counter((line.get(q) or '').lower() for line in lines).most_common())}")
    print(f"  -> {target}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        merge(arg)
