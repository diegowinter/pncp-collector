import pickle, sys, random
from pathlib import Path
S = Path(sys.argv[1]); rows = pickle.load(open(S/"rows.pkl","rb"))
flat = lambda s, n=170: " ".join((s or "").split())[:n]
def show(name, sel, k=25, seed=3):
    sel = list(sel); random.Random(seed).shuffle(sel)
    print(f"\n===== {name}: {len(sel)} =====")
    for x in sel[:k]:
        o, it, m = x["o"], x["it"], x["m"]
        print(f"[{m['method']}] it#{o['numero_item']} n={it.get('n')} R${o['vu']} linha vu={it.get('vu')} qtd={it.get('qtd')}/{o['qtd']} un={o['un']}|{it.get('un')}")
        print("   PNCP:", flat(o["descricao"])); print("   PDF :", flat(it.get("desc")), "| marca:", flat(it.get("marca"),40)); print("   COD :", flat(x["r"]["Nome"],40), "|", flat(x["r"]["Tipo do Item"],50))
L = [x for x in rows if x["it"]]
which = sys.argv[2]
if which == "sim0": show("sim0 num= preco=", [x for x in L if x["sim"]==0 and x["num_eq"] and x["price_eq"]], 40)
if which == "simlow": show("sim<.34 num=", [x for x in L if 0<x["sim"]<.34 and x["num_eq"]], 30)
if which == "nonum": show("sim<.34 num!=", [x for x in L if x["sim"]<.34 and not x["num_eq"]], 40)
if which == "price": show("preco != fora [0.8,1.25]", [x for x in L if x["ratio"] and (x["ratio"]<.8 or x["ratio"]>1.25)], 40)
if which == "noprice": show("sem preco na linha", [x for x in L if not x["price_eq"] and x["ratio"] is None], 25)
if which == "simok": show("sim>=.34 num!= preco=", [x for x in L if x["sim"]>=.34 and not x["num_eq"] and x["price_eq"] and x["sim"]<0.6], 40)
