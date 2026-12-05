import pickle, sys, random, re
from collections import Counter
from pathlib import Path
S = Path(sys.argv[1]); out = pickle.load(open(S/"offers2.pkl","rb"))
flat = lambda s, n=150: " ".join((s or "").split())[:n]
ev = [x for x in out if x["rid"] and x["status"]=="casado"]
fora = [x for x in ev if x["dec"]=="fora"]
print("fora por fonte/grupo:", Counter((x["group"], x["dec_src"]) for x in fora))
def norm(t):
    t = (t or "").lower()
    for pat, lab in [(r"segur", "seguro"), (r"loca|alug", "locação"), (r"pe[cç]a|componente|acess[oó]rio|pneu|bateria|motor\b|filtro|kit|sirene|giroflex|sinaliz", "peça/acessório"), (r"manuten|servi[cç]o|reparo|revis|lavag|conserto|instala|adapta|transforma", "serviço"), (r"usad|leil|venda|aliena", "venda/usado"), (r"m[aá]quina|trator|retro|escavad|carregadeira|motonivel|rolo|p[aá] ", "máquina"), (r"reboque|carreta|carroceria|implemento|ba[uú]", "reboque/implemento"), (r"brinqued|miniatura|infantil", "brinquedo"), (r"tricicl|quadricicl|utv|ciclomotor|bicicl|scooter|patinete", "triciclo/quadri/ciclomotor"), (r"vag|gen[eé]ric|sem descri|indetermin", "vago"), (r"embarca|barco|lancha|aeronave|drone", "embarcação/aeronave"), (r"airsoft|simulacro|treinamento", "airsoft/simulacro"), (r"coldre|porta|carregador|cartucho|capa|estojo", "acessório não letal")]:
        if re.search(pat, t): return lab
    return "outros: " + t[:25]
c = Counter((x["group"], x["dec_src"], norm(x["dec_tipo"] + " " + (x["dec_motivo"] or ""))) for x in fora)
for k,v in c.most_common(60): print(f"  {v:5d} {k}")
print("\n-- regra: motivos --"); print(Counter((x["dec_motivo"] or "")[:60] for x in fora if x["dec_src"]=="regra").most_common(10))
rg = [x for x in fora if x["dec_src"]=="regra"]
V = re.compile(r"\b(motocicleta|moto\b|ve[ií]culo|autom[oó]vel|caminh|[oô]nibus|ambul|pick|picape|van\b|viatura|sedan|hatch|suv)", re.I)
NEG = re.compile(r"segur|loca[cç]|alug|manuten|pe[cç]a|pneu|servi[cç]|lavag|franquia|ap[oó]lice|cobertura|di[aá]ria|mensal|km|hora|frete|transporte|revis|[oó]leo|filtro|bateria|troca|plotag|adesiv|rastre|emplac|licenc|brinqued|miniat|carrinho", re.I)
sus = [x for x in rg if V.search(x["descricao"] or "") and not NEG.search((x["descricao"] or "")+" "+(x["un"] or ""))]
print("regra: suspeitos de exclusao indevida:", len(sus), "de", len(rg))
random.Random(2).shuffle(sus)
for x in sus[:40]: print(f"  R${float(x['vu']):>10.2f} un={flat(x['un'],10)} q={x['qtd']} | {flat(x['dec_motivo'],40)} | {flat(x['descricao'],130)}")
