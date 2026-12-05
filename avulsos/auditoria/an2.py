import pickle, sys, json, re, csv
from collections import Counter, defaultdict
from pathlib import Path
import psycopg
from pncp_collector.item_rules import normalize_descricao
S = Path(sys.argv[1])
P = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export\pacote_dados")
sys.path.insert(0, str(P)); sys.path.insert(0, r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\scripts")
from decisoes import load, descriptions
TASER_PY = re.compile(r"taser|incapacitante|dardos? energizad|\bspark\b|eletro-?choque|arma de choque", re.I)
AMMO = re.compile(r"elast[oô]mero|borracha|n[aã]o[ -]?leta|menos[ -]?leta|menor potencial|40 ?mm|lacrimog|impacto controlado|dardo|taser|spark", re.I)
base = pickle.load(open(S/"base.pkl","rb")); linked = pickle.load(open(S/"linked.pkl","rb"))
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
cat = {r[0]: r[1:] for r in con.execute("select m.descricao_norm, m.catalog_tipo, m.class_code, m.item_code, m.confidence, m.class_name, c.category, c.context from item_catalog_matches m left join catalog_classes c on c.tipo=m.catalog_tipo and c.class_code=m.class_code where m.status='ok'")}
dec, desc = load(), descriptions()
offer_id = {tuple(o): i for i, r in desc.items() for o in r["offers"]}
rw_units = {u["id"]: u for u in json.loads((P/"rw_unidades.json").read_text(encoding="utf-8"))}
rw_dec = {}
for path in sorted(P.glob("decisoes_rw_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        if r.get("id") in rw_units: rw_dec[r["id"]] = {k: (v or "").strip() for k, v in r.items() if k}
rw_offer = {tuple(o): u for u, unit in rw_units.items() if u in rw_dec for o in unit["offers"]}
delivered = {offs[0] for r, offs, ms in linked}
out = []
for o in base["offers"]:
    k = (o["compra_key"], o["numero_item"], o["seq"]); d = o["descricao"] or ""
    taser = bool(TASER_PY.search(d))
    g = "viatura" if o["cat"] == "viatura" else "nao_letal" if (o["cat"] == "arma_nao_letal" or taser or (o["cat"] == "municao" and AMMO.search(d))) else "outra"
    f = cat.get(normalize_descricao(d))
    o2 = dict(o, key=k, group=g, taser=taser, catm=f, rid=offer_id.get(k), rw=rw_offer.get(k), delivered=k in delivered)
    if o2["rid"]:
        dd = rw_dec[o2["rw"]] if o2["rw"] else dec.get(o2["rid"])
        o2["dec"] = dd["decisao"] if dd else None; o2["dec_src"] = ("rw" if o2["rw"] else dec[o2["rid"]]["source"]) if dd else None
        o2["dec_tipo"] = dd.get("tipo") if dd else None; o2["dec_motivo"] = dd.get("motivo") if dd else None; o2["dec_cod"] = dd.get("codigo") if dd else None
        o2["dec1"] = dec.get(o2["rid"])
    out.append(o2)
pickle.dump(out, open(S/"offers2.pkl","wb"))
print("ofertas por grupo x status:")
c = Counter((x["group"], x["status"], x["reason"] or "") for x in out)
for k,v in sorted(c.items()): print(f"  {v:6d} {k}")
tgt = [x for x in out if x["group"] != "outra"]
print("\nalvo:", len(tgt), Counter(x["group"] for x in tgt))
cas = [x for x in tgt if x["status"] == "casado"]
print("casado:", len(cas))
def why(x):
    if x["rid"]: return "avaliado"
    f = x["catm"]
    if f and f[0] == "servico" and f[3] != "baixa": return "classe de servico (fase 8)"
    return "sem documento conhecido (_best None)"
print(Counter(why(x) for x in cas))
ev = [x for x in cas if x["rid"]]
print("decisao:", Counter((x["group"], x["dec"], x["dec_src"]) for x in ev))
print("entregue:", sum(x["delivered"] for x in ev), "| entregue fora dos avaliados:", sum(1 for x in out if x["delivered"] and not x["rid"]))
print("dentro e nao entregue:", Counter(x["group"] for x in ev if x["dec"] != "fora" and not x["delivered"]))
