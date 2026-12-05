"""Confere os lotes do passo 3 contra o manifesto e mede palavras novas em relacao ao texto."""
import csv
import json
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path

random.seed(6)
OUT = Path(__file__).parent
manifest = json.loads((OUT / "p3_manifest.json").read_text(encoding="utf-8"))
source = {}
for name in manifest:
    for line in (OUT / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if " | " in line:
            k, t = line.split(" | ", 1)
            source[k] = t
FORM = set("""com sem para pelo pela tipo cada minimo minima maximo maxima ate mais menos novo nova zero conforme sendo
incluindo entre contendo equipado equipada cor unidade mesmo superior inferior igual demais todos sobre partir""".split())


def words(text):
    plain = unicodedata.normalize("NFKD", (text or "").lower()).encode("ascii", "ignore").decode()
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", plain)}


ok, missing, broken, new = [], [], [], {}
for name, ids in sorted(manifest.items()):
    path = OUT / f"enriquecida_{name}.csv"
    if not path.exists():
        missing.append(name)
        continue
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    got = [r.get("id") for r in rows]
    empty = sum(1 for r in rows if not (r.get("descricao") or "").strip())
    if got != ids or empty:
        broken.append((name, f"{len(set(ids) - set(got))} faltando, {len(set(got) - set(ids))} estranhos, {empty} vazias"))
        continue
    ok.append(name)
    for r in rows:
        extra = words(r["descricao"]) - words(source[r["id"]]) - {w.rstrip("s") for w in FORM}
        if extra:
            new[r["id"]] = (extra, r["descricao"])
print(f"prontos {len(ok)} | faltam {len(missing)} | com problema {len(broken)}")
print("faltam:", " ".join(missing))
for b in broken:
    print("PROBLEMA", b)
total = sum(len(manifest[n]) for n in ok)
if total:
    print(f"com palavra nova: {len(new)} de {total} ({len(new) / total:.0%})")
    print(Counter(w for e, _ in new.values() for w in e).most_common(30))
    for k in random.sample(list(new), min(8, len(new))):
        print(f"\n  TEXTO: {source[k][:170]!r}\n  ENR:   {new[k][1][:170]!r}\n  novas: {sorted(new[k][0])[:8]}")
