import csv
import json
from pathlib import Path

OUT = Path(__file__).parent
manifest = json.loads((OUT / "p3_manifest.json").read_text(encoding="utf-8"))
src = {}
for name in manifest:
    for line in (OUT / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if " | " in line:
            k, t = line.split(" | ", 1)
            src[k] = t
done = {}
for path in OUT.glob("enriquecida_p3_*.csv"):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        done[r["id"]] = (r.get("descricao") or "").strip()
for k in manifest["p3_024"]:
    if k not in done:
        print("FALTA", k, "|", src[k])
print()
for k, v in done.items():
    if not v or "não informad" in v.lower() or "sem descrição" in v.lower() or "sem características" in v.lower():
        print("VAZIA", k, "|", src.get(k), "| atual:", v)
