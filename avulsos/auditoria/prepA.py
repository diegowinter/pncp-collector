import pickle, sys, random, json, re
from collections import Counter, defaultdict
from pathlib import Path
S = Path(sys.argv[1]); A = S/"audit"
rows = pickle.load(open(S/"rows.pkl","rb")); ext = pickle.load(open(S/"ext.pkl","rb"))
ROOT = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\arquivos")
flat = lambda s, n: " ".join((s or "").split())[:n]
rnd = random.Random(77)
print("global_value preenchido em docs com itens:", sum(1 for e in ext if e["item_count"] and e["global_value"] is not None), "de", sum(1 for e in ext if e["item_count"]))
def pages(e):
    try: b = (ROOT/e["storage_key"]).read_bytes()
    except Exception: return 0
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", b))
old = set(pickle.load(open(A/"A_keymap.pkl","rb")).values())
used = {(x["m"]["documento_tipo"], x["m"]["documento_id"], x["m"]["sd"]) for x in rows if x["it"]}
cand = [e for e in ext if e["status"]=="ok" and (e["documento_tipo"], e["documento_id"], e["sd"]) not in old and (e["size_bytes"] or 9e9) <= 4_000_000]
rnd.shuffle(cand)
def pick(test, n):
    out = []
    for e in cand:
        if len(out) == n: break
        if test(e) and not e.get("_t"):
            p = pages(e)
            if 1 <= p <= 10: e["_t"] = 1; e["_p"] = p; out.append(e)
    return out
key = lambda e: (e["documento_tipo"], e["documento_id"], e["sd"])
docs = (pick(lambda e: e["tipo_documento_nome"].startswith("Ata") and 10 <= e["item_count"] <= 70 and key(e) in used, 10)
      + pick(lambda e: e["tipo_documento_nome"].startswith("Ata") and 10 <= e["item_count"] <= 70, 6)
      + pick(lambda e: e["tipo_documento_nome"]=="Contrato" and 5 <= e["item_count"] <= 60, 10)
      + pick(lambda e: e["tipo_documento_nome"]=="Nota de Empenho" and 3 <= e["item_count"] <= 40, 6)
      + pick(lambda e: e["empty_reason"] in ("so_valor_global", "outro_documento"), 8))
print(len(docs), Counter((e["tipo_documento_nome"], e["_p"]) for e in docs).most_common(8), "itens:", sum(e["item_count"] for e in docs))
rnd.shuffle(docs); amap = pickle.load(open(A/"A_keymap.pkl","rb")); amap = {k: v for k, v in amap.items() if k.startswith("A1-")}
for b in range(0, len(docs), 8):
    nb = b//8 + 2; parts = []
    for j, e in enumerate(docs[b:b+8]):
        did = f"A{nb}-{j+1}"; amap[did] = key(e)
        items = [{k: (flat(v, 400) if k == "desc" else v) for k, v in it.items() if v not in (None, "")} for it in (e["items"] or [])]
        parts.append(f"### {did}\nARQUIVO: {ROOT / e['storage_key']}\nTIPO NO PNCP: {e['tipo_documento_nome']} ({e['_p']} paginas)\n"
            f"EXTRACAO: fornecedor={e['supplier_ni']} | valor_global={e['global_value']} | motivo_vazio={e['empty_reason']} | {e['item_count']} itens\n"
            + "\n".join(f"  [{n}] " + json.dumps(it, ensure_ascii=False) for n, it in enumerate(items)) + "\n")
    (A/f"A{nb}.txt").write_text("\n".join(parts), encoding="utf-8"); print(f"A{nb}.txt", len(parts), sum(map(len, parts)))
pickle.dump(amap, open(A/"A_keymap.pkl","wb"))
# C: restringe a PDFs de ate 10 paginas
