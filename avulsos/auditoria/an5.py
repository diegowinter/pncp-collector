import pickle, sys, re, random
from collections import Counter, defaultdict
from pathlib import Path
import psycopg
S = Path(sys.argv[1]); ext = pickle.load(open(S/"ext.pkl","rb"))
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
ids = sorted({e["documento_id"] for e in ext if e["documento_tipo"]=="contrato"})
cover = {r[0]: r[1:] for r in con.execute("select numero_controle_pncp, ni_fornecedor, valor_global, valor_inicial from contratos where numero_controle_pncp = any(%s)", (ids,))}
flat = lambda s, n=140: " ".join((s or "").split())[:n]
dig = lambda v: re.sub(r"\D", "", str(v or ""))
ok = [e for e in ext if e["status"]=="ok" and e["item_count"]]
items = [(e, i, it) for e in ok for i, it in enumerate(e["items"])]
print("docs com itens:", len(ok), "itens:", len(items))
print("finishReason:", Counter(e["fin"] for e in ext).most_common())
print("tentativas:", Counter(e["attempts"] for e in ext if e["status"]=="ok").most_common())
# --- campos
c = Counter()
for e, i, it in items:
    d = flat(it.get("desc"), 5000)
    c["sem desc"] += not d
    c["desc <= 15 chars"] += 0 < len(d) <= 15
    c["desc >= 2000 chars"] += len(d) >= 2000
    c["sem vu e sem vt"] += not it.get("vu") and not it.get("vt")
    c["sem vu (so vt)"] += not it.get("vu") and bool(it.get("vt"))
    c["sem qtd"] += not it.get("qtd")
    c["sem n"] += not it.get("n")
    c["sem un"] += not it.get("un")
    c["com marca"] += bool(it.get("marca"))
    c["com forn no item"] += bool(it.get("forn"))
    c["com lote"] += bool(it.get("lote"))
    vu, vt, q = it.get("vu"), it.get("vt"), it.get("qtd")
    if vu and vt and q:
        c["vu,vt,qtd presentes"] += 1
        calc = float(vu)*float(q)
        if abs(calc-float(vt)) > max(0.05, 0.01*float(vt)):
            c["  vu*qtd != vt (>1%)"] += 1
            rr = calc/float(vt)
            for name, lo, hi in (("x100", 95, 105), ("x1000", 950, 1050), ("x10", 9.5, 10.5), ("/100", .0095, .0105), ("/1000", .00095,.00105), ("/10", .095, .105), ("x12", 11.9, 12.1), ("/12", 1/12.1, 1/11.9)):
                if lo <= rr <= hi: c[f"    razao {name}"] += 1
    if vu and float(vu) < 0: c["vu negativo"] += 1
    if re.search(r"\b(\d)\1{7,}\b", d): c["digitos repetidos (loop)"] += 1
    if d and not re.search(r"[A-Za-zÀ-ú]{3}", d): c["desc sem palavra"] += 1
    if re.search(r"[A-Za-zÀ-ú] [A-Za-zÀ-ú] [A-Za-zÀ-ú] [A-Za-zÀ-ú] [A-Za-zÀ-ú] ", d): c["desc com letras espacadas (OCR)"] += 1
    if re.search(r"\ufffd|Ã§|Ã£|Ã©", d): c["desc com mojibake"] += 1
for k, v in c.items(): print(f"  {v:7d} {100*v/len(items):5.1f}%  {k}")
# --- nao-item heuristico
NOT = re.compile(r"^(item|lote|total|subtotal|valor (total|global|que se empenha)|processo|conforme|objeto|vide|idem|descri[cç][aã]o|especifica[cç][aã]o|n/?a|-+|\d+)\b[\s\d.:-]*$|restos a pagar|valor que se empenha|^valor ", re.I)
bad = [(e,i,it) for e,i,it in items if NOT.search(flat(it.get("desc"),300))]
print("\nlinhas com cara de nao-item:", len(bad)); random.Random(1).shuffle(bad)
for e,i,it in bad[:15]: print("   ", flat(it.get("desc"),110), "| vu", it.get("vu"))
# --- duplicatas dentro do documento
dup_docs = 0; dup_items = 0; big = 0
for e in ok:
    k = Counter((flat(it.get("desc"),200), it.get("vu"), it.get("n"), it.get("qtd")) for it in e["items"])
    d = sum(v-1 for v in k.values() if v > 1)
    if d: dup_docs += 1; dup_items += d
    if d >= 10: big += 1
print(f"\ndocs com linha repetida identica: {dup_docs} ({dup_items} linhas a mais); com >=10 repeticoes: {big}")
# numero de item repetido com desc diferente
rep = sum(1 for e in ok if any(v>1 for n,v in Counter(str(it.get('n')) for it in e["items"] if it.get("n")).items()))
print("docs com numero de item repetido:", rep)
# --- fornecedor
c = Counter()
for e in ext:
    if e["status"] != "ok": continue
    s = dig(e["supplier_ni"]); t = e["documento_tipo"]
    c[(t, "sem fornecedor no doc" if not s else "cnpj/cpf malformado" if len(s) not in (11,14) else "ok")] += 1
    if t == "contrato" and s and e["documento_id"] in cover:
        cv = dig(cover[e["documento_id"]][0])
        if cv: c[("contrato", "fornecedor PDF == capa" if (s==cv or s[:8]==cv[:8]) else "fornecedor PDF != capa")] += 1
print("\nfornecedor:"); [print("  ", v, k) for k, v in sorted(c.items())]
# itens com forn
print("docs de ata: com forn em algum item:", sum(1 for e in ok if e["documento_tipo"]=="ata" and any(it.get("forn") for it in e["items"])), "de", sum(1 for e in ok if e["documento_tipo"]=="ata"))
print("atas sem fornecedor no doc e sem forn em nenhum item:", sum(1 for e in ok if e["documento_tipo"]=="ata" and not dig(e["supplier_ni"]) and not any(it.get("forn") for it in e["items"])))
# --- valor global x capa x soma
c = Counter()
for e in ok:
    if e["documento_tipo"] != "contrato" or e["documento_id"] not in cover: continue
    cv = cover[e["documento_id"]][1]
    tot = sum(float(it["vt"]) if it.get("vt") else (float(it["vu"])*float(it["qtd"]) if it.get("vu") and it.get("qtd") else 0) for it in e["items"])
    if not cv or not tot: c["sem valor p/ comparar"] += 1; continue
    r = tot/float(cv)
    c["soma itens ~ valor global capa (±1%)" if .99<=r<=1.01 else "soma < 50% da capa" if r<.5 else "soma 50-99%" if r<.99 else "soma 101-200%" if r<=2 else "soma > 200% da capa"] += 1
print("\ncontrato: soma dos itens extraidos x valor global da capa:"); [print("  ", v, k) for k, v in c.most_common()]
print("\ntokens de saida >= 15k:", sum(1 for e in ext if (e["output_tokens"] or 0) >= 15000), "| itens por doc max:", max(e["item_count"] for e in ok), "| docs >200 itens:", sum(1 for e in ok if e["item_count"]>200))
# varios arquivos do mesmo documento
by = defaultdict(list)
for e in ok: by[(e["documento_tipo"], e["documento_id"])].append(e)
print("documentos com mais de um arquivo com itens:", sum(1 for v in by.values() if len(v)>1), "de", len(by))
