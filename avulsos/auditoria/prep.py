import pickle, sys, random, json
from collections import Counter, defaultdict
from pathlib import Path
S = Path(sys.argv[1]); A = S/"audit"
rows = pickle.load(open(S/"rows.pkl","rb")); ext = pickle.load(open(S/"ext.pkl","rb"))
ROOT = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\arquivos")
flat = lambda s, n: " ".join((s or "").split())[:n]
rnd = random.Random(20261205)
# ---------- B: linhas entregues
strata = defaultdict(list)
for i, x in enumerate(rows):
    x["i"] = i; m = x["m"]["method"]
    if not x["it"]: s = "capa"
    elif m.startswith("modelo:"): s = "modelo"
    elif m == "fornecedor+numero": s = "forn+numero"
    elif m in ("preco+numero", "preco+descricao", "lote", "fornecedor+lote"): s = "sem_fornecedor/lote"
    elif "item_unico" in m or "quantidade" in m: s = "unico/quantidade"
    elif m == "fornecedor+preco+descricao": s = "forn+preco+descricao"
    else: s = "forn+preco+numero"
    x["stratum"] = s; strata[s].append(x)
take = {"modelo": 142, "forn+numero": 110, "sem_fornecedor/lote": 156, "unico/quantidade": 132, "forn+preco+descricao": 120, "forn+preco+numero": 180}
sample = []
for s, n in take.items():
    pool = strata[s][:]; rnd.shuffle(pool)
    # garante nao letal na amostra dos estratos grandes
    sample += pool[:n]
print({s: len(v) for s, v in strata.items()}, "amostra B:", len(sample), Counter(x["r"]["Grupo PLASEG"] for x in sample))
rnd.shuffle(sample)
keymap = {}
SIZE = 105
for b in range(0, len(sample), SIZE):
    lines = []
    for j, x in enumerate(sample[b:b+SIZE]):
        rid = f"B{b//SIZE+1:02d}-{j+1:03d}"; keymap[rid] = x["i"]
        r, o, it = x["r"], x["o"], x["it"]
        lines.append(f"### {rid} | grupo no pacote: {r['Grupo PLASEG']}\n"
            f"PNCP: {flat(o['descricao'], 420)}\n"
            f"PNCP unidade: {flat(o['un'], 25)} | qtd homologada: {o['qtd']} | VALOR HOMOLOGADO (unitario no pacote): R$ {r['Valor Homologado']} | estimado: R$ {r['Valor Estimado']}\n"
            f"LINHA DO PDF: {flat(it.get('desc'), 520)}\n"
            f"PDF marca: {flat(it.get('marca'), 80) or '-'} | un: {it.get('un') or '-'} | qtd: {it.get('qtd')} | valor unitario: {it.get('vu')} | valor total: {it.get('vt')} | n do item no PDF: {it.get('n')} (item {o['numero_item']} no PNCP)\n"
            f"CODIGO {r['Codigo CATMAT/CATSER']} [{r['Nome']}] {flat(r['Descricao Base'], 330)}\n"
            f"TIPO DEDUZIDO: {r['Tipo do Item']} | confianca do codigo: {r['Confianca do Codigo']}\n"
            f"DESCRICAO ESPECIFICA (pacote): {flat(r['Descricao Especifica'], 520)}\n"
            f"DESCRICAO ENRIQUECIDA: {flat(r['Descricao Enriquecida'], 420)}\n")
    (A/f"B{b//SIZE+1:02d}.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"B{b//SIZE+1:02d}.txt", len(lines), sum(map(len, lines)))
pickle.dump(keymap, open(A/"B_keymap.pkl","wb"))
# ---------- A: extracao x PDF
used_docs = {(x["m"]["documento_tipo"], x["m"]["documento_id"], x["m"]["sd"]) for x in rows if x["it"]}
byk = {(e["documento_tipo"], e["documento_id"], e["sd"]): e for e in ext}
pool = [byk[k] for k in used_docs if k in byk and (byk[k]["size_bytes"] or 9e9) <= 3_000_000 and byk[k]["item_count"] <= 60]
by_type = defaultdict(list)
for e in pool: by_type[e["tipo_documento_nome"]].append(e)
print({k: len(v) for k, v in by_type.items()})
docs = []
for t, n in (("Ata de Registro de Preços", 16), ("Contrato", 18), ("Nota de Empenho", 6), ("Outros Documentos", 2)):
    p = sorted(by_type[t], key=lambda e: e["documento_id"]); rnd.shuffle(p); docs += p[:n]
empty = [e for e in ext if e["status"]=="ok" and e["empty_reason"] in ("so_valor_global", "outro_documento") and (e["size_bytes"] or 9e9) <= 2_000_000]
empty.sort(key=lambda e: e["documento_id"]); rnd.shuffle(empty); docs += empty[:6]
rnd.shuffle(docs)
amap = {}
for b in range(0, len(docs), 8):
    parts = []
    for j, e in enumerate(docs[b:b+8]):
        did = f"A{b//8+1}-{j+1}"; amap[did] = (e["documento_tipo"], e["documento_id"], e["sd"])
        items = [{k: (flat(v, 400) if k == "desc" else v) for k, v in it.items() if v not in (None, "")} for it in (e["items"] or [])]
        parts.append(f"### {did}\nARQUIVO: {ROOT / e['storage_key']}\nTIPO NO PNCP: {e['tipo_documento_nome']} ({e['size_bytes']} bytes)\n"
            f"EXTRACAO: fornecedor={e['supplier_ni']} | valor_global={e['global_value']} | motivo_vazio={e['empty_reason']} | {e['item_count']} itens\n"
            + "\n".join(f"  [{n}] " + json.dumps(it, ensure_ascii=False) for n, it in enumerate(items)) + "\n")
    (A/f"A{b//8+1}.txt").write_text("\n".join(parts), encoding="utf-8"); print(f"A{b//8+1}.txt", len(parts), sum(map(len, parts)))
pickle.dump(amap, open(A/"A_keymap.pkl","wb"))
# ---------- C: casamento pela capa x PDF
cov = [x for x in rows if not x["it"]]
files = defaultdict(list)
for e in ext:
    if e["status"] == "ok" and (e["size_bytes"] or 9e9) <= 3_000_000: files[e["documento_id"]].append(e)
cov = [x for x in cov if files.get(x["m"]["documento_id"])]
print("capa com arquivo local lido:", len(cov), "de", sum(1 for x in rows if not x["it"]), Counter(x["m"]["method"] for x in cov))
rnd.shuffle(cov); cmap = {}
sel = cov[:40]
for b in range(0, len(sel), 10):
    parts = []
    for j, x in enumerate(sel[b:b+10]):
        cid = f"C{b//10+1}-{j+1}"; cmap[cid] = x["i"]; r, o = x["r"], x["o"]
        fl = files[x["m"]["documento_id"]]
        parts.append(f"### {cid} | metodo: {x['m']['method']}\nITEM DO PNCP (item {o['numero_item']}): {flat(o['descricao'], 400)}\n"
            f"unidade: {flat(o['un'],25)} | qtd homologada: {o['qtd']} | valor unitario homologado: R$ {r['Valor Homologado']} | total homologado: {o['vt']} | fornecedor: {r['Fornecedor']} ({o['forn']})\n"
            f"CONTRATO: {x['m']['documento_id']} | " + " ; ".join(f"ARQUIVO: {ROOT / e['storage_key']} (extracao: {e['empty_reason'] or str(e['item_count'])+' itens'}, valor_global={e['global_value']})" for e in fl[:3]) + "\n")
    (A/f"C{b//10+1}.txt").write_text("\n".join(parts), encoding="utf-8"); print(f"C{b//10+1}.txt", len(parts))
pickle.dump(cmap, open(A/"C_keymap.pkl","wb"))
