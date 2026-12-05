import csv, pickle, sys, json
from collections import Counter, defaultdict
from pathlib import Path
S = Path(sys.argv[1])
E = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
pac = list(csv.DictReader((E/"pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
ent = list(csv.DictReader((E/"entrega"/"itens_plaseg_viatura_e_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
print(len(pac), len(ent), list(pac[0].keys()))
print(Counter(r["Grupo PLASEG"] for r in pac), Counter(r["Confianca do Codigo"] for r in pac), Counter(r["Origem"] for r in pac))
for r in pac[:2]: print(json.dumps(r, ensure_ascii=False)[:1500])
base = pickle.load(open(S/"base.pkl","rb"))
def fv(v):
    from decimal import Decimal
    whole, cents = f"{Decimal(v):,.2f}".split("."); return f"{whole.replace(',', '.')},{cents}"
off = {(o["compra_key"],o["numero_item"],o["seq"]): o for o in base["offers"]}
bydoc = defaultdict(list)
for m in base["matches"]:
    if m["kind"]=="unico": bydoc[(m["documento_id"], m["numero_item"])].append(m)
res = Counter(); linked=[]
for r in pac:
    cands = bydoc.get((r["Num Controle PNCP"], int(r["Item"])), [])
    c2 = [m for m in cands if fv(off[(m["compra_key"],m["numero_item"],m["seq"])]["vu"])==r["Valor Homologado"] and " ".join((off[(m["compra_key"],m["numero_item"],m["seq"])]["forn_nome"] or "").split())==r["Fornecedor"]]
    offs = {(m["compra_key"],m["numero_item"],m["seq"]) for m in c2}
    res[len(offs)] += 1
    linked.append((r, sorted(offs), c2))
print("offers per row:", res)
pickle.dump(linked, open(S/"linked.pkl","wb"))
