import pickle, sys, random, re
from collections import Counter
from pathlib import Path
S = Path(sys.argv[1]); out = pickle.load(open(S/"offers2.pkl","rb"))
flat = lambda s, n=150: " ".join((s or "").split())[:n]
sv = [x for x in out if x["group"]!="outra" and x["status"]=="casado" and not x["rid"]]
c = Counter((x["catm"][4], x["catm"][3]) for x in sv)
print("classes de servico dos descartados:"); 
for k,v in c.most_common(30): print(f"  {v:5d} {k}")
# suspeitos: unidade 'unidade', preco alto, sem palavra de servico
SERV = re.compile(r"loca[cç][aã]o|alug|segur|seguro|manuten|servi[cç]o|frete|transporte de|di[aá]ria|mensal|km rodado|motorista|revis[aã]o|lavagem|conserto|reparo|presta[cç][aã]o|ap[oó]lice|cobertura|franquia|sinistro|rastrea|licenciamento|emplacamento|guincho|reboque|blindagem|plotagem|adesiv|instala", re.I)
sus = [x for x in sv if not SERV.search(x["descricao"] or "") and float(x["vu"] or 0) >= 20000 and x["group"]=="viatura"]
print("\nviatura em classe de servico, sem palavra de servico e >= R$20 mil:", len(sus), "de", len(sv))
print(Counter(x["catm"][4] for x in sus).most_common(15))
random.Random(5).shuffle(sus)
for x in sus[:45]: print(f"  R${float(x['vu']):>12.2f} un={flat(x['un'],10)} | {x['catm'][4][:38]} | {flat(x['descricao'],140)}")
nl = [x for x in sv if x["group"]=="nao_letal"]
print("\nnao letal em classe de servico:", len(nl))
for x in nl[:25]: print(f"  R${float(x['vu']):>10.2f} | {x['catm'][4][:38]} | {flat(x['descricao'],130)}")
