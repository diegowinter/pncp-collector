import pickle, sys, re, random, statistics
from collections import Counter, defaultdict
from datetime import datetime, date
from pathlib import Path
S = Path(sys.argv[1]); rows = pickle.load(open(S/"rows.pkl","rb"))
flat = lambda s, n=110: " ".join((s or "").split())[:n]
num = lambda s: float(s.replace(".", "").replace(",", ".")) if s else None
N = len(rows)
p = lambda v: f"{v:6d} {100*v/N:5.1f}%"
print("=== preco: linha do PDF x homologado (linhas entregues com linha) ===")
c = Counter(); samples = defaultdict(list)
for x in rows:
    it, o = x["it"], x["o"]
    if not it: continue
    r = x["ratio"]
    if r is None: c["linha sem preco no PDF"] += 1; continue
    if x["price_eq"]: c["igual"] += 1; continue
    q_pdf = float(it["qtd"]) if it.get("qtd") else None; q = float(o["qtd"] or 0)
    inv = 1/r  # homologado / pdf
    lab = None
    if q_pdf and q_pdf > 1 and abs(inv - q_pdf)/q_pdf < 0.01: lab = "homologado = unitario do PDF x qtd do PDF (TOTAL lancado como unitario no PNCP)"
    elif any(abs(inv - k)/k < 0.005 for k in (12, 24, 36, 48, 60)): lab = "homologado = PDF x 12/24/36/48/60 (PDF mensal, PNCP total do periodo)"
    elif any(abs(inv - k)/k < 0.005 for k in (10, 100, 1000)): lab = "homologado = PDF x 10/100/1000 (virgula deslocada na extracao)"
    elif any(abs(r - k)/k < 0.005 for k in (10, 100, 1000)): lab = "PDF = homologado x 10/100/1000"
    elif 0.8 <= r <= 1.25: lab = "difere ate 25% (lance final, reajuste, arredondamento)"
    elif abs(inv - round(inv)) < 0.01 and 2 <= round(inv) <= 500: lab = "homologado = PDF x inteiro (qtd/total?)"
    elif abs(r - round(r)) < 0.01 and 2 <= round(r) <= 500: lab = "PDF = homologado x inteiro (PDF traz total?)"
    else: lab = "outra diferenca"
    c[lab] += 1; samples[lab].append(x)
for k, v in c.most_common(): print(" ", p(v), k)
for lab in ("outra diferenca", "homologado = PDF x inteiro (qtd/total?)", "PDF = homologado x inteiro (PDF traz total?)"):
    print("  --", lab)
    for x in samples[lab][:8]: print(f"     R${x['o']['vu']} x pdf vu={x['it'].get('vu')} vt={x['it'].get('vt')} qtd={x['it'].get('qtd')}/{x['o']['qtd']} un={flat(x['o']['un'],8)}|{x['it'].get('un')} | {flat(x['o']['descricao'],70)}")
print("\n=== unidade do PNCP nas linhas entregues ===")
def un(u):
    u = (u or "").strip().lower()
    if re.match(r"^(un|und|unid|unidade|unidades|u|uni|pc|pç|peça|peca|veículo|veiculo|unitário|unitario|1|ud)\b", u) or u == "": return "unidade"
    if re.match(r"^(m[eê]s|mensal|dia|di[aá]ria|hora|h\b|km|quil|ano|anual)", u): return "PERIODO/KM: " + u[:12]
    if re.match(r"^(servi|sv|serv)", u): return "SERVICO"
    if re.match(r"^(lote|global|vb|verba|cj|conj|kit|jogo|par|cx|caixa|pct|pacote)", u): return "LOTE/CONJ: " + u[:10]
    return "outra: " + u[:14]
cu = Counter(un(x["o"]["un"]) for x in rows)
for k, v in cu.most_common(25): print(" ", p(v), k)
print("\n=== resultado nao vencedor / varios precos por item ===")
print("  ordem de classificacao:", Counter(x["o"]["ordem"] for x in rows).most_common(8))
print("  is_winner:", Counter(x["o"]["is_winner"] for x in rows))
per_item = Counter((x["o"]["compra_key"], x["o"]["numero_item"]) for x in rows)
print("  itens com mais de 1 preco no pacote:", sum(1 for v in per_item.values() if v > 1), "| linhas nesses itens:", sum(v for v in per_item.values() if v > 1), "| max:", max(per_item.values()))
big = [k for k, v in per_item.items() if v >= 5]
for k in big[:6]:
    xs = [x for x in rows if (x["o"]["compra_key"], x["o"]["numero_item"]) == k]
    print("   ", k, len(xs), flat(xs[0]["o"]["descricao"], 60), sorted({float(x["o"]["vu"]) for x in xs})[:6], Counter(x["o"]["is_winner"] for x in xs))
print("\n=== vigencia, datas, UF ===")
today = date(2026, 11, 29)
def d(s):
    try: return datetime.strptime(s, "%d/%m/%Y").date()
    except Exception: return None
fv = [d(x["r"]["Fim de Vigencia"]) for x in rows]
print("  sem fim de vigencia:", sum(1 for v in fv if v is None), "| vencido em 29/11/2026:", sum(1 for v in fv if v and v < today), "| vence apos 2030:", sum(1 for v in fv if v and v.year > 2030))
dr = [d(x["r"]["Data Resultado"]) for x in rows]
print("  data resultado por ano:", sorted(Counter(v.year if v else None for v in dr).items(), key=lambda p: str(p[0])))
print("  sem UF:", sum(1 for x in rows if not x["r"]["UF"]), "| origem:", Counter(x["r"]["Origem"] for x in rows))
print("  quantidade homologada vazia/zero:", sum(1 for x in rows if not x["o"]["qtd"] or float(x["o"]["qtd"]) == 0), "| qtd fracionaria:", sum(1 for x in rows if x["o"]["qtd"] and float(x["o"]["qtd"]) % 1))
est = [(num(x["r"]["Valor Homologado"]), num(x["r"]["Valor Estimado"])) for x in rows]
print("  sem valor estimado:", sum(1 for h, e in est if not e), "| homologado > 1,5x estimado:", sum(1 for h, e in est if e and h > 1.5*e), "| homologado < 0,4x estimado:", sum(1 for h, e in est if e and h < 0.4*e))
print("\n=== texto ===")
print("  descricao especifica <= 40 chars:", sum(1 for x in rows if len(x["r"]["Descricao Especifica"]) <= 40), "| == texto do PNCP:", sum(1 for x in rows if x["src"] == "pncp"), "| nem PDF nem PNCP:", sum(1 for x in rows if x["src"] == "outro"))
print("  enriquecida vazia:", sum(1 for x in rows if not x["r"]["Descricao Enriquecida"]), "| enriquecida >= 395 chars (cortada):", sum(1 for x in rows if len(x["r"]["Descricao Enriquecida"]) >= 395))
print("  especifica com placa/chassi/renavam (bem usado/identificado):", sum(1 for x in rows if re.search(r"chassi|renavam|\bplaca[s]?\b[: ]+[A-Z]{3}", x["r"]["Descricao Especifica"], re.I)))
print("  especifica cita seminovo/usado:", sum(1 for x in rows if re.search(r"semi-?novo|\busad[oa]s?\b", x["r"]["Descricao Especifica"], re.I)))
print("\n=== precos extremos por grupo ===")
for g in ("Viatura", "Arma não letal", "Munição não letal"):
    pr = sorted(num(x["r"]["Valor Homologado"]) for x in rows if x["r"]["Grupo PLASEG"] == g)
    print(f"  {g}: n={len(pr)} min={pr[0]} p1={pr[len(pr)//100]} mediana={statistics.median(pr)} p99={pr[-len(pr)//100]} max={pr[-1]}")
print("  viatura < 20 mil:", sum(1 for x in rows if x["r"]["Grupo PLASEG"]=="Viatura" and num(x["r"]["Valor Homologado"]) < 20000), "| > 2 milhoes:", sum(1 for x in rows if x["r"]["Grupo PLASEG"]=="Viatura" and num(x["r"]["Valor Homologado"]) > 2e6))
lo = sorted((x for x in rows if x["r"]["Grupo PLASEG"]=="Viatura"), key=lambda x: num(x["r"]["Valor Homologado"]))
for x in lo[:14]: print("    R$", x["r"]["Valor Homologado"], "|", x["r"]["Nome"][:20], "|", flat(x["o"]["un"],8), "|", flat(x["r"]["Descricao Especifica"], 90))
for x in lo[-14:]: print("    R$", x["r"]["Valor Homologado"], "|", x["r"]["Nome"][:20], "| q", x["o"]["qtd"], "|", flat(x["r"]["Descricao Especifica"], 90))
