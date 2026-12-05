import pickle, sys, re
from collections import Counter
from pathlib import Path
S = Path(sys.argv[1]); out = pickle.load(open(S/"offers2.pkl","rb"))
for g in ("viatura", "nao_letal"):
    t = [x for x in out if x["group"] == g]; n = len(t)
    c = Counter()
    for x in t:
        f = x["catm"]
        if f is None or f[1] is None: c["fase 8 sem classe"] += 1
        elif f[0] == "servico": c["fase 8: classe de SERVICO"] += 1
        else: c[f"fase 8: material, categoria da classe = {f[5] or 'nenhuma'}"] += 1
    print(g, n); [print(f"   {v:6d} {100*v/n:5.1f}%  {k}") for k, v in c.most_common(12)]
    cas = [x for x in t if x["status"] == "casado"]
    ins = sum(1 for x in cas if x.get("dec") and x["dec"] != "fora")
    print(f"   casados {len(cas)}; dentro do escopo apos revisao {ins} = {100*ins/len(cas):.1f}% (precisao do classificador nos casados)")
    print("   confianca prevista (interest) dos fora x dentro:", 
          round(sum(float(x['interest']) for x in cas if x.get('dec') == 'fora')/max(1, sum(1 for x in cas if x.get('dec') == 'fora')), 3),
          round(sum(float(x['interest']) for x in cas if x.get('dec') not in (None, 'fora'))/max(1, ins), 3))
# materiais de servico (campo do PNCP)
t = [x for x in out if x["group"] == "viatura" and x["status"] == "casado"]
print("material_ou_servico do PNCP nos casados viatura:", Counter((x["ms"], "dentro" if x.get("dec") not in (None, "fora") else "fora") for x in t))
