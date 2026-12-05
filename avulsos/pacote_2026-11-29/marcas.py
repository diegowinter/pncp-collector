import csv
import re
from collections import Counter
from pathlib import Path

OUT = Path(__file__).parent
BRANDS = re.compile(
    r"\b(fiat|chevrolet|gm|volkswagen|vw|ford|toyota|renault|hyundai|honda|yamaha|jeep|nissan|mitsubishi|peugeot|citro[eë]n|"
    r"mercedes|iveco|volvo|scania|marcopolo|volare|caoa|chery|byd|gwm|kia|hilux|ranger|toro|strada|onix|tracker|"
    r"t-cross|renegade|compass|duster|kwid|argo|cronos|mobi|polo|virtus|corolla|sprinter|ducato|condor|spark|taser|axon|"
    r"saveiro|montana|spin|creta|hb20|kicks|frontier|amarok|triton|l200|sw4|pulse|fastback|nivus|taos|corolla)\b", re.I)
hits = Counter()
examples = {}
total = 0
for path in sorted(OUT.glob("enriquecida_p2_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        total += 1
        for m in BRANDS.findall(r["descricao"]):
            hits[m.lower()] += 1
            examples.setdefault(m.lower(), r["descricao"][:150])
print(total, "descricoes;", sum(hits.values()), "ocorrencias")
for word, n in hits.most_common(30):
    print(f"{n:>4} {word:12} {examples[word]}")
