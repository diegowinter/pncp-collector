import pickle, sys, re, random
from collections import Counter, defaultdict
from pathlib import Path
import psycopg
from pncp_collector.item_rules import normalize_descricao
S = Path(sys.argv[1]); rows = pickle.load(open(S/"rows.pkl","rb")); out = pickle.load(open(S/"offers2.pkl","rb"))
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
items = {r[0]: r[1:] for r in con.execute("select i.codigo, i.class_code, c.name, i.descricao, c.category from catalog_items i join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code where i.tipo='material'")}
o2 = {x["key"]: x for x in out}
flat = lambda s, n=120: " ".join((s or "").split())[:n]
print("=== fase 8 (automatica) x codigo final (subagente), nas linhas entregues ===")
c = Counter(); ex = defaultdict(list)
for x in rows:
    r = x["r"]; k = (x["o"]["compra_key"], x["o"]["numero_item"], x["o"]["seq"]); f = o2[k]["catm"]
    code = int(r["Codigo CATMAT/CATSER"]) if r["Codigo CATMAT/CATSER"] else None
    fin = items.get(code)
    if f is None: c["fase8: descricao nao classificada"] += 1; continue
    tipo, cls, icode, conf, cname, ccat, ctx = f
    if cls is None: c["fase8: sem classe"] += 1; continue
    if conf == "baixa": c["fase8: confianca baixa (tratada como sem classe)"] += 1; continue
    same_cls = fin and tipo == "material" and cls == fin[0]
    c["fase8 classe == classe final" if same_cls else "fase8 classe != classe final"] += 1
    if not same_cls: ex[(cname, fin[1] if fin else None)].append(x)
    if icode is None: c["  fase8 sem item"] += 1
    elif icode == code: c["  fase8 item == item final"] += 1
    else: c["  fase8 item != item final"] += 1
for k, v in c.most_common(): print(f"  {v:6d} {100*v/len(rows):5.1f}%  {k}")
print("\npares (classe fase 8 -> classe final) mais comuns quando diferem:")
for (a, b), v in sorted(ex.items(), key=lambda p: -len(p[1]))[:25]: print(f"  {len(v):5d}  {a[:45]} -> {b}")
print("\n=== codigo final: consistencia ===")
gen = lambda d: "NOME:" in d and d.count(":") == 1
print("generico (so NOME):", sum(1 for x in rows if x["r"]["Codigo CATMAT/CATSER"] and gen(items[int(x["r"]["Codigo CATMAT/CATSER"])][2])))
print("classes finais:", Counter(x["r"]["Nome"] for x in rows).most_common(40))
bys = defaultdict(set); n_rows = Counter()
for x in rows:
    k = normalize_descricao(x["r"]["Descricao Especifica"]); bys[k].add(x["r"]["Codigo CATMAT/CATSER"]); n_rows[k] += 1
multi = {k: v for k, v in bys.items() if len(v) > 1}
print(f"descricoes especificas identicas com codigos diferentes: {len(multi)} descricoes, {sum(n_rows[k] for k in multi)} linhas (de {len(bys)} descricoes distintas)")
for k in list(sorted(multi, key=lambda k: -n_rows[k]))[:12]:
    print("   ", n_rows[k], flat(k, 70), "->", [(c_, items[int(c_)][1][:22]) for c_ in multi[k] if c_])
# mesmo tipo deduzido -> classes
byt = defaultdict(Counter)
for x in rows: byt[x["r"]["Tipo do Item"].lower().strip()][x["r"]["Nome"]] += 1
print("\ntipos deduzidos frequentes espalhados por classes:")
for t, cc in sorted(byt.items(), key=lambda p: -sum(p[1].values()))[:30]:
    if len(cc) > 1: print(f"   {t[:34]:34s} {dict(cc.most_common(5))}")
