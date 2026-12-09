"""Fase 8, entrega 6: conta os vereditos dos precos de fora (out_F-*.csv), por motivo do
pipeline (keymap.json). Grava data/export/fase8/fora/vereditos.csv (todos juntos). So
arquivos.

    uv run python avulsos/fase8/conta_fora.py
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path("data/export/fase8/fora")
COLUMNS = ("id", "veredito", "causa", "onde", "valor_pdf", "obs")


def main():
    keymap = json.loads((DIR / "keymap.json").read_text(encoding="utf-8"))
    rows = {}
    for path in sorted(DIR.glob("out_F-*.csv")):
        for raw in path.read_text(encoding="utf-8-sig").splitlines()[1:]:
            parts = [p.strip() for p in raw.split(";", len(COLUMNS) - 1)]
            if parts and parts[0] in keymap:
                rows[parts[0]] = dict(zip(COLUMNS, parts + [""] * (len(COLUMNS) - len(parts))))
    print(f"{len(rows)} vereditos de {len(keymap)}; faltam {sorted(set(keymap) - set(rows))}")
    by_reason = defaultdict(Counter)
    causes = defaultdict(Counter)
    for fid, row in rows.items():
        reason = keymap[fid]["reason"]
        verdict = row["veredito"].lower()
        by_reason[reason][verdict] += 1
        causes[(reason, verdict)][row["causa"].lower()] += 1
    for reason, counts in by_reason.items():
        total = sum(counts.values())
        judged = total - counts["sem_documento"]
        good = counts["preco_bom_fora"]
        print(f"{reason}: {dict(counts)}; preco bom fora {good} de {total} ({100 * good / total:.1f}%),"
              f" {good} de {judged} com documento ({100 * good / max(1, judged):.1f}%)")
        for (r, v), c in causes.items():
            if r == reason:
                print(f"   {v}: {dict(c)}")
    good = [fid for fid, row in rows.items() if row["veredito"].lower() == "preco_bom_fora"]
    print("preco bom fora:", ", ".join(f"{fid}({rows[fid]['causa']})" for fid in good))
    out = DIR / "vereditos.csv"
    lines = [";".join(("id", "motivo", "categoria", "compra_key", "numero_item", "sequencial_resultado", *COLUMNS[1:]))]
    for fid in sorted(rows):
        k = keymap[fid]
        lines.append(";".join([fid, k["reason"], k["category"], *map(str, k["key"]), *(rows[fid][c] for c in COLUMNS[1:])]))
    out.write_text("﻿" + "\n".join(lines) + "\n", encoding="utf-8")
    print("->", out)


if __name__ == "__main__":
    main()
