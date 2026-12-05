import csv, sys, pickle
from collections import Counter
from pathlib import Path
A = Path(sys.argv[1])/"audit"
def rd(p): return list(csv.DictReader(p.open(encoding="utf-8-sig", newline=""), delimiter=";"))
def n(v):
    try: return int(float(v))
    except Exception: return 0
docs = [r for p in sorted(A.glob("out_A?.csv")) for r in rd(p)]
print("A docs:", len(docs))
tot = Counter()
for r in docs:
    for k in ("itens_no_pdf","itens_extraidos","faltando","inventados","erros_valor","erros_qtd","erros_desc","erros_numero"): tot[k] += n(r.get(k))
    tot["docs com algum erro de item"] += any(n(r.get(k)) for k in ("faltando","inventados","erros_valor","erros_qtd","erros_desc","erros_numero"))
print(dict(tot)); print("fornecedor:", Counter(r["fornecedor"] for r in docs)); print("tipo_real:", Counter(r["tipo_real"][:28] for r in docs).most_common(14))
for r in docs:
    if any(n(r.get(k)) for k in ("faltando","inventados","erros_valor","erros_qtd","erros_desc","erros_numero")): print("  ", r["doc"], {k: r[k] for k in ("itens_no_pdf","inventados","erros_valor","erros_qtd","erros_desc","erros_numero")}, r["obs"][:150])
cs = [r for p in sorted(A.glob("out_C?.csv")) for r in rd(p)]
print("\nC:", len(cs), Counter(r["veredito"] for r in cs), "| lista_itens:", Counter(r["lista_itens"] for r in cs), "| extracao:", Counter(r["extracao"] for r in cs))
cm = pickle.load(open(A/"C_keymap.pkl","rb")); rows = pickle.load(open(Path(sys.argv[1])/"rows.pkl","rb"))
print(Counter((rows[cm[r["id"]]]["m"]["method"], r["veredito"]) for r in cs))
for r in cs:
    if r["veredito"] in ("outro_item","objeto_generico","inconclusivo","preco_diferente"): print("  ", r["id"], r["veredito"], "|", r["obs"][:170])
import glob
for p in sorted(A.glob("out_B*.csv")): print(p.name, sum(1 for _ in p.open(encoding="utf-8-sig")))
