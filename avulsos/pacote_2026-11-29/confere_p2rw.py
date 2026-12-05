import csv
import json
from pathlib import Path

OUT = Path(__file__).parent
manifest = json.loads((OUT / "p2rw_manifest.json").read_text(encoding="utf-8"))
for name, ids in sorted(manifest.items()):
    rows = list(csv.DictReader((OUT / f"enriquecida_{name}.csv").open(encoding="utf-8-sig", newline=""), delimiter=";"))
    got = [r.get("id") for r in rows]
    empty = sum(1 for r in rows if not (r.get("descricao") or "").strip())
    longest = max(len(r.get("descricao") or "") for r in rows)
    print(name, "ok" if got == ids and not empty else f"PROBLEMA {len(set(ids) - set(got))} faltando {len(set(got) - set(ids))} estranhos {empty} vazias", "| maior", longest)
