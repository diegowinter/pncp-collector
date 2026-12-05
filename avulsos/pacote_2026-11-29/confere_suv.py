import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import descriptions, load  # noqa: E402

OUT = Path(__file__).parent
texts, current = {}, ""
for line in (OUT / "catalogo_viatura.txt").read_text(encoding="utf-8").splitlines():
    if line.startswith("## "):
        current = line[3:]
    elif "|" in line:
        texts[line.split("|")[0]] = (current, line.split("|", 1)[1])
dec, desc = load(), descriptions()
flat = lambda s, n: " ".join((s or "").split())[:n]
for kind in ("suv", "hatch", "sedan"):
    sel = [(i, d) for i, d in dec.items() if d["decisao"] == "viatura" and d["codigo"] and re.search(kind, d["tipo"], re.I)]
    four = [(i, d) for i, d in sel if re.search(r"4 ?X ?4", texts[d["codigo"]][1])]
    asked = [(i, d) for i, d in four if re.search(r"4 ?x ?4|integral|awd|4wd", desc[i]["pncp"] + " " + desc[i]["pdf"], re.I)]
    print(f"\n{kind}: {len(sel)} | classes: {Counter(texts[d['codigo']][0] for _, d in sel).most_common(6)}")
    print(f"   item 4x4: {len(four)}, dos quais a descricao pede 4x4/integral: {len(asked)}; confianca dos demais: {Counter(d['confianca'] for x in four if x not in asked for d in [x[1]])}")
    for i, d in [x for x in four if x not in asked][:5]:
        print(f"     [{d['tipo']}|{d['confianca']}] {flat(desc[i]['pdf'] or desc[i]['pncp'], 130)}\n        -> {d['codigo']} [{texts[d['codigo']][0]}] {flat(texts[d['codigo']][1], 140)}")
