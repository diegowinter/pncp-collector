import pickle, sys, json, re
from collections import Counter, defaultdict
from pathlib import Path
from pncp_collector.match_rules import similarity, item_number, close, same_supplier, _unit_price, tokens
S = Path(sys.argv[1])
base = pickle.load(open(S/"base.pkl","rb")); linked = pickle.load(open(S/"linked.pkl","rb"))
off = {(o["compra_key"],o["numero_item"],o["seq"]): o for o in base["offers"]}
flat = lambda s: " ".join((s or "").split())
rows = []
for r, offs, ms in linked:
    o = off[offs[0]]
    # linha usada: a que tem desc == Descricao Especifica; senao a primeira com item
    spec = flat(r["Descricao Especifica"])
    withitem = [m for m in ms if m["item"]]
    used = next((m for m in withitem if flat(m["item"].get("desc")) == spec), None)
    src = "pdf" if used else ("pncp" if flat(o["descricao"]) == spec else "outro")
    m = used or (withitem[0] if withitem else ms[0])
    it = m["item"] or {}
    up = _unit_price(it) if it else None
    vu = float(o["vu"]) if o["vu"] is not None else None
    rows.append(dict(r=r, o=o, m=m, it=it, src=src, n_lines=len(withitem), n_matches=len(ms),
        sim=similarity(it.get("desc"), o["descricao"]) if it else None,
        num_eq=(item_number(it.get("n")) == o["numero_item"]) if it else None,
        price_eq=close(up, vu) if it else None, ratio=(up/vu if up and vu else None),
        qty_eq=(close(float(it["qtd"]), float(o["qtd"])) if it.get("qtd") and o["qtd"] else None)))
pickle.dump(rows, open(S/"rows.pkl","wb"))
print("fonte da Descricao Especifica:", Counter(x["src"] for x in rows))
print("metodo da ligacao usada:", Counter(x["m"]["method"] for x in rows).most_common())
print("com linha:", sum(1 for x in rows if x["it"]), "sem linha (capa):", sum(1 for x in rows if not x["it"]))
L = [x for x in rows if x["it"]]
def bucket(x):
    s = x["sim"]; 
    return "sim0" if s == 0 else "sim<.34" if s < .34 else "sim>=.34"
print("\n-- linhas com item do PDF: sinais --")
c = Counter((bucket(x), "num=" if x["num_eq"] else "num!=", "preco=" if x["price_eq"] else "preco!=") for x in L)
for k, v in sorted(c.items(), key=lambda p: -p[1]): print(v, k)
print("\n-- por metodo x similaridade --")
c = Counter((x["m"]["method"], bucket(x)) for x in L)
for k, v in sorted(c.items()): print(v, k)
# preco diferente
d = [x for x in L if not x["price_eq"]]
print("\npreco da linha != homologado:", len(d), "| sem preco na linha:", sum(1 for x in d if x["ratio"] is None))
import statistics
rs = sorted(x["ratio"] for x in d if x["ratio"])
if rs: print("razao linha/homologado quantis:", [round(rs[int(len(rs)*p)],3) for p in (0,.05,.25,.5,.75,.95,.999)])
print("fora de [0.5,2]:", sum(1 for v in rs if v<.5 or v>2), "fora de [0.8,1.25]:", sum(1 for v in rs if v<.8 or v>1.25))
