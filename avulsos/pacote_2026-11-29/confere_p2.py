"""Confere os arquivos do passo 2 contra o manifesto; mostra amostra e procura marcas."""
import csv
import json
import random
import re
import sys
from pathlib import Path

OUT = Path(__file__).parent
BRANDS = re.compile(
    r"\b(fiat|chevrolet|gm|volkswagen|vw|ford|toyota|renault|hyundai|honda|yamaha|jeep|nissan|mitsubishi|peugeot|citro[eë]n|"
    r"mercedes|iveco|volvo|scania|marcopolo|volare|caoa|chery|byd|gwm|kia|hilux|ranger|s10|toro|strada|onix|tracker|"
    r"t-cross|renegade|compass|duster|kwid|argo|cronos|mobi|polo|virtus|corolla|sprinter|master|ducato|condor|spark|taser|axon)\b", re.I)
manifest = json.loads((OUT / "p2_manifest.json").read_text(encoding="utf-8"))
desc = {r["id"]: r for r in json.loads((OUT / "descricoes.json").read_text(encoding="utf-8"))}
ok, missing, broken, branded, lengths, rows_all = [], [], [], 0, [], []
for name, ids in sorted(manifest.items()):
    path = OUT / f"enriquecida_{name}.csv"
    if not path.exists():
        missing.append(name)
        continue
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    got = [r.get("id") for r in rows]
    empty = sum(1 for r in rows if not (r.get("descricao") or "").strip())
    if got != ids or empty:
        broken.append((name, f"{len(set(ids) - set(got))} faltando, {len(set(got) - set(ids))} estranhos, {len(got)} linhas, {empty} vazias"))
        continue
    ok.append(name)
    for r in rows:
        branded += bool(BRANDS.search(r["descricao"]))
        lengths.append(len(r["descricao"]))
        rows_all.append(r)
print(f"prontos {len(ok)} | faltam {len(missing)} | com problema {len(broken)}")
print("faltam:", " ".join(missing))
for item in broken:
    print("PROBLEMA", item)
if rows_all:
    print(f"descricoes: {len(rows_all)}; com marca: {branded}; tamanho medio {sum(lengths) // len(lengths)}, max {max(lengths)}; ate 30 caracteres: {sum(1 for n in lengths if n <= 30)}")
if "--amostra" in sys.argv:
    random.seed(3)
    for r in random.sample(rows_all, 8):
        d = desc[r["id"]]
        print(f"\n  DE:   {' '.join((d['pdf'] or d['pncp']).split())[:230]}\n  PARA: {r['descricao']}")
    print("\n  com marca:")
    for r in [r for r in rows_all if BRANDS.search(r["descricao"])][:6]:
        print("   ", r["descricao"][:160])
