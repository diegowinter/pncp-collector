import pickle, sys, re, random
from collections import Counter, defaultdict
from pathlib import Path
import psycopg
from pncp_collector.match_rules import similarity, close, same_supplier, _unit_price, item_number
S = Path(sys.argv[1]); ext = pickle.load(open(S/"ext.pkl","rb")); out = pickle.load(open(S/"offers2.pkl","rb")); base = pickle.load(open(S/"base.pkl","rb"))
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
ids = sorted({e["documento_id"] for e in ext})
ck = dict(con.execute("select numero_controle_pncp, compra_key from contratos where numero_controle_pncp = any(%s)", (ids,)).fetchall())
ck.update(con.execute("select numero_controle_pncp_ata, compra_key from atas where numero_controle_pncp_ata = any(%s)", (ids,)).fetchall())
csup = dict(con.execute("select numero_controle_pncp, ni_fornecedor from contratos where numero_controle_pncp = any(%s)", (ids,)).fetchall())
docs = defaultdict(list)
for e in ext:
    if e["status"] == "ok" and e["items"]: docs[ck.get(e["documento_id"])].append(e)
flat = lambda s, n=100: " ".join((s or "").split())[:n]
tgt = [x for x in out if x["group"] != "outra"]
print("=== precos-alvo nao casados: ha linha candidata nos documentos lidos da compra? ===")
res = Counter(); ex = defaultdict(list)
for x in tgt:
    if x["status"] == "casado": continue
    st = x["status"] + (":" + x["reason"] if x["reason"] else "")
    best = None
    for e in docs.get(x["compra_key"], []):
        for it in e["items"]:
            sup = it.get("forn") or e["supplier_ni"] or csup.get(e["documento_id"])
            ss = same_supplier(sup, x["forn"]); pe = close(_unit_price(it), float(x["vu"] or 0)); sim = similarity(it.get("desc"), x["descricao"])
            ne = item_number(it.get("n")) == x["numero_item"]
            score = (3 if pe and ss and sim >= .5 else 2.5 if pe and sim >= .5 else 2 if ss and sim >= .6 and ne else 1.5 if ss and sim >= .6 else 1 if pe and ss else 0)
            if best is None or score > best[0]: best = (score, it, e)
    lab = {None: "sem linha extraida na compra", 3: "A: fornecedor+preco+descricao (deveria casar)", 2.5: "B: preco+descricao, fornecedor nao bate/ausente", 2: "C: fornecedor+numero+descricao, preco diferente", 1.5: "D: fornecedor+descricao forte, preco e numero diferentes", 1: "E: so fornecedor+preco", 0: "nenhuma linha parecida"}[best[0] if best else None]
    res[(st, lab)] += 1; ex[(st, lab)].append((x, best))
for k, v in sorted(res.items()): print(f"  {v:5d} {k}")
for key in [k for k in ex if k[1].startswith(("A", "B", "C"))][:6]:
    print(" --", key); random.Random(1).shuffle(ex[key])
    for x, b in ex[key][:5]:
        it = b[1]; print(f"     R${x['vu']} q={x['qtd']} | PNCP: {flat(x['descricao'],70)} || PDF vu={it.get('vu')} q={it.get('qtd')} n={it.get('n')}/{x['numero_item']}: {flat(it.get('desc'),70)}")
print("\n=== uma linha do PDF ligada (unico) a mais de um preco ===")
bl = defaultdict(set)
for m in base["matches"]:
    if m["kind"] == "unico" and m["idx"] is not None: bl[(m["documento_tipo"], m["documento_id"], m["sd"], m["idx"])].add((m["compra_key"], m["numero_item"], m["seq"]))
multi = {k: v for k, v in bl.items() if len(v) > 1}
print("  linhas com 2+ precos distintos:", len(multi), "de", len(bl), "| precos envolvidos:", len(set().union(*multi.values())) if multi else 0)
print("  desses, 2+ ITENS distintos (nao so varios resultados do mesmo item):", sum(1 for v in multi.values() if len({(a, b) for a, b, c in v}) > 1))
print("\n=== um preco ligado a varias linhas / documentos ===")
bo = defaultdict(list)
for m in base["matches"]:
    if m["kind"] == "unico": bo[(m["compra_key"], m["numero_item"], m["seq"])].append(m)
nd = Counter(len({(m["documento_tipo"], m["documento_id"]) for m in v}) for v in bo.values())
print("  documentos por preco:", sorted(nd.items())[:8], "... max", max(nd))
same_doc_multi = 0; conflict = 0
for v in bo.values():
    by = defaultdict(list)
    for m in v:
        if m["idx"] is not None: by[(m["documento_id"], m["sd"])].append(m)
    if any(len(l) > 1 for l in by.values()): same_doc_multi += 1
    descs = [m["item"].get("desc") for m in v if m["item"]]
    if len(descs) > 1 and min(similarity(descs[0], d) for d in descs[1:]) < 0.2: conflict += 1
print("  precos com 2+ linhas no MESMO arquivo:", same_doc_multi, "| precos cujas linhas em documentos diferentes nao se parecem (sim<0,2):", conflict)
print("\n=== etapa com modelo (llm_texto) ===")
print("  ", Counter((m["kind"], m["method"].split("+")[0]) for m in base["matches"] if m["stage"] == "llm_texto").most_common())
