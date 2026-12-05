"""Confere os arquivos de decisao do passo 1 contra o manifesto. Lista os lotes prontos,
os que faltam e os que tem problema; resume o conteudo dos prontos."""
import csv
import json
import re
from collections import Counter
from pathlib import Path

OUT = Path(__file__).parent
VALID = {"viatura": {"viatura", "fora"}, "nao_letal": {"arma_nao_letal", "municao_nao_letal", "fora"}}
manifest = json.loads((OUT / "p1_manifest.json").read_text(encoding="utf-8"))
codes = {}
for group in ("viatura", "nao_letal"):
    codes[group] = {line.split("|")[0] for line in (OUT / f"catalogo_{group}.txt").read_text(encoding="utf-8").splitlines() if "|" in line}
texts = {}
for group in ("viatura", "nao_letal"):
    for line in (OUT / f"catalogo_{group}.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:]
        elif "|" in line:
            texts[line.split("|")[0]] = f"{current} {line.split('|', 1)[1]}"

ok, missing, broken = [], [], []
total = Counter()
conf = Counter()
kinds = Counter()
for name, ids in sorted(manifest.items()):
    group = "viatura" if "viatura" in name else "nao_letal"
    path = OUT / f"decisoes_{name}.csv"
    if not path.exists():
        missing.append(name)
        continue
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    problems = []
    got = [r.get("id") for r in rows]
    if got != ids:
        problems.append(f"ids: {len(set(ids) - set(got))} faltando, {len(set(got) - set(ids))} estranhos, {len(got)} linhas")
    bad = [r for r in rows if r.get("decisao") not in VALID[group]]
    if bad:
        problems.append(f"{len(bad)} decisoes invalidas")
    wrong = [r for r in rows if r.get("decisao") != "fora" and r.get("codigo") and r["codigo"] not in codes[group]]
    if wrong:
        problems.append(f"{len(wrong)} codigos fora do catalogo")
    if problems:
        broken.append((name, problems))
        continue
    ok.append(name)
    for r in rows:
        total[(group, r["decisao"])] += 1
        if r["decisao"] != "fora":
            conf[(group, r["confianca"] or "sem")] += 1
            if not r["codigo"]:
                conf[(group, "SEM CODIGO")] += 1
            for kind, must in (("hatch", "HATCH"), ("sedan", "SEDAN|SEDÃ"), ("suv", "SUV|UTILIT.RIO ESPORTIVO"), ("moto", "MOTOCICLETA")):
                if group == "viatura" and r["codigo"] and re.search(kind, r["tipo"], re.I):
                    kinds[(kind, "total")] += 1
                    kinds[(kind, "mesmo tipo")] += bool(re.search(must, texts[r["codigo"]]))
                    kinds[(kind, "item 4x4")] += bool(re.search(r"4 ?X ?4", texts[r["codigo"]]))
print(f"prontos {len(ok)} | faltam {len(missing)} | com problema {len(broken)}")
print("faltam:", " ".join(missing))
for name, problems in broken:
    print("PROBLEMA", name, problems)
print("decisoes:", dict(sorted(total.items())))
print("confianca:", dict(sorted(conf.items())))
print("tipos:", dict(sorted(kinds.items())))
