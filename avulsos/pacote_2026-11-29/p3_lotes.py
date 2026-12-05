"""Passo 3 (2026-11-29): descricao enriquecida refeita SO a partir da coluna Descricao
Especifica do pacote, sem o tipo deduzido no passo 1 e sem o objeto do documento. Uma
unidade por texto distinto; lotes p3_NNN.txt cortados por tamanho."""
import csv
import hashlib
import json
from pathlib import Path

from pncp_collector.item_rules import normalize_descricao

OUT = Path(__file__).parent
base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
MAX_TEXT = 1000
MAX_LINES = 300
MAX_CHARS = 165000


def key(text: str) -> str:
    return "e" + hashlib.md5(normalize_descricao(text).encode()).hexdigest()[:11]


if __name__ == "__main__":
    rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
    units = {}
    for r in rows:
        text = " ".join(r["Descricao Especifica"].split())
        units.setdefault(key(text), text)
    print("linhas:", len(rows), "| textos distintos:", len(units), "| caracteres:", sum(min(len(t), MAX_TEXT) for t in units.values()))
    items = sorted(units.items())
    manifest, lot, size = {}, [], 0
    for k, t in items + [(None, None)]:
        line = f"{k} | {t[:MAX_TEXT]}" if k else ""
        if k is None or len(lot) >= MAX_LINES or size + len(line) > MAX_CHARS:
            if lot:
                name = f"p3_{len(manifest) + 1:03d}"
                (OUT / f"{name}.txt").write_text("\n".join(lot) + "\n", encoding="utf-8")
                manifest[name] = [l.split(" | ", 1)[0] for l in lot]
            lot, size = [], 0
        if k:
            lot.append(line)
            size += len(line)
    (OUT / "p3_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    print(len(manifest), "lotes:", {n: len(v) for n, v in manifest.items()})
