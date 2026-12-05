"""Quantas descricoes enriquecidas trazem palavra de conteudo que nao esta na especifica."""
import csv
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from p3_lotes import key  # noqa: E402

random.seed(2)
base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
# palavras de forma que a reescrita pode trazer sem acrescentar caracteristica
FORM = set("""com sem para pelo pela pelos pelas tipo cada minimo minima minimos minimas maximo maxima ate mais menos
novo nova novos novas zero conforme sendo incluindo inclusive entre contendo equipado equipada dotado dotada
cor unidade unidades mesmo mesma superior inferior igual demais todos todas sobre partir""".split())


def words(text):
    plain = unicodedata.normalize("NFKD", (text or "").lower()).encode("ascii", "ignore").decode()
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", plain)}


flag = {}
units = {}
for r in rows:
    k = key(" ".join(r["Descricao Especifica"].split()))
    units[k] = r
    extra = words(r["Descricao Enriquecida"]) - words(r["Descricao Especifica"]) - {w.rstrip("s") for w in FORM}
    if extra:
        flag[k] = extra
print("textos distintos:", len(units), "| com palavra nova na enriquecida:", len(flag), f"({len(flag) / len(units):.0%})")
print("linhas afetadas:", sum(1 for r in rows if key(" ".join(r["Descricao Especifica"].split())) in flag))
print("palavras novas mais comuns:", Counter(w for e in flag.values() for w in e).most_common(40))
for k in random.sample(list(flag), 8):
    r = units[k]
    print(f"\n  ESP: {r['Descricao Especifica'][:160]!r}\n  ENR: {r['Descricao Enriquecida'][:160]!r}\n  novas: {sorted(flag[k])[:10]}")
