import csv, sys, pickle, math
from collections import Counter, defaultdict
from pathlib import Path
S = Path(sys.argv[1]); A = S/"audit"
rows = pickle.load(open(S/"rows.pkl","rb")); km = pickle.load(open(A/"B_keymap.pkl","rb"))
def strat(x):
    m = x["m"]["method"]
    if not x["it"]: return "capa"
    if m.startswith("modelo:"): return "modelo"
    if m == "fornecedor+numero": return "forn+numero"
    if m in ("preco+numero", "preco+descricao", "lote", "fornecedor+lote"): return "sem_fornecedor/lote"
    if "item_unico" in m or "quantidade" in m: return "unico/quantidade"
    if m == "fornecedor+preco+descricao": return "forn+preco+descricao"
    return "forn+preco+numero"
pop = Counter(strat(x) for x in rows)
J = []; bad = 0
for p in sorted(A.glob("out_B*.csv")):
    for r in csv.DictReader(p.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        if r.get("id") in km: J.append((r, rows[km[r["id"]]]))
        else: bad += 1
print("julgadas:", len(J), "de", len(km), "| ids invalidos:", bad, "| arquivos:", len(list(A.glob('out_B*.csv'))))
n_s = Counter(strat(x) for r, x in J)
print("amostra por estrato:", dict(n_s)); print("populacao:", dict(pop))
N = sum(pop[s] for s in n_s)
COLS = ["escopo", "casamento", "preco", "codigo", "enriquecida", "linha"]
for col in COLS:
    vals = Counter((r.get(col) or "").strip().lower() for r, x in J)
    print(f"\n== {col} == (bruto na amostra: {dict(vals.most_common(9))})")
    for v in [k for k, c in vals.most_common() if k != "ok"]:
        est = 0; var = 0
        for s in n_s:
            k = sum(1 for r, x in J if strat(x) == s and (r.get(col) or "").strip().lower() == v); p = k/n_s[s]
            est += pop[s]*p; var += pop[s]**2 * p*(1-p)/n_s[s] * (1 - n_s[s]/pop[s])
        print(f"   {v:24s} amostra {vals[v]:4d} | estimado nas {N} linhas com linha de PDF: {est:6.0f} ({100*est/N:4.1f}% ± {100*1.96*math.sqrt(var)/N:.1f})")
print("\n== casamento por estrato ==")
for s in n_s:
    c = Counter((r.get("casamento") or "").strip().lower() for r, x in J if strat(x) == s)
    print(f"   {s:22s} n={n_s[s]:4d} {dict(c)}")
print("\n== preco por estrato ==")
for s in n_s:
    c = Counter((r.get("preco") or "").strip().lower() for r, x in J if strat(x) == s)
    print(f"   {s:22s} {dict(c)}")
print("\n== por grupo ==")
for g in ("Viatura", "Arma não letal", "Munição não letal"):
    sub = [(r, x) for r, x in J if x["r"]["Grupo PLASEG"] == g]
    print("  ", g, len(sub), {col: dict(Counter((r.get(col) or '').strip().lower() for r, x in sub).most_common(5)) for col in ("escopo", "casamento", "codigo")})
allok = sum(1 for r, x in J if all((r.get(c) or "").strip().lower() == "ok" for c in COLS))
core = sum(1 for r, x in J if all((r.get(c) or "").strip().lower() == "ok" for c in ("escopo", "casamento", "preco")))
print(f"\nlinhas sem nenhum apontamento: {allok} ({100*allok/len(J):.0f}%) | ok em escopo+casamento+preco: {core} ({100*core/len(J):.0f}%)")
codes = Counter(x["r"]["Codigo CATMAT/CATSER"] for r, x in J if (r.get("codigo") or "").strip().lower() == "atributo_contraditorio")
print("codigos mais apontados como contraditorios:", codes.most_common(10))
tot = Counter(x["r"]["Codigo CATMAT/CATSER"] for x in rows)
print("   linhas da entrega nesses codigos:", [(c, tot[c]) for c, _ in codes.most_common(10)])
