"""Monta o material dos subagentes: descricoes distintas da rodada e o catalogo das familias.
Nao grava nada no banco. Saida em ./ (esta pasta)."""
import hashlib
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, "scripts")
from fatia_viatura_nao_letal import TASER_PY, carregar_fatia  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.item_rules import normalize_descricao
from pncp_collector.plaseg_export import _best, clean_text, specific_description

OUT = Path(__file__).parent
AMMO = re.compile(r"elast[oô]mero|borracha|n[aã]o[ -]?leta|menos[ -]?leta|menor potencial|40 ?mm|lacrimog|impacto controlado|dardo|taser|spark", re.I)
flat = lambda s, n: " ".join((s or "").split())[:n]

factory = build_session_factory(build_engine(settings))
with factory() as session:
    repo = DetailRepository(session)
    limiar = repo.interest_threshold(settings.item_interest_threshold)
    keys, _, _ = carregar_fatia(session, limiar)
    wanted = set(keys)
    inputs = repo.plaseg_export_inputs()
    q = lambda sql: session.execute(text(sql)).all()
    classes = {(r[0], r[1]): (r[2], r[3]) for r in q("select tipo, class_code, category, name from catalog_classes")}
    cat = {r[0]: r[1:] for r in q("select descricao_norm, catalog_tipo, class_code, item_code, confidence from item_catalog_matches where status='ok'")}
    family = q("""select c.category, c.name, i.tipo, i.codigo, i.descricao from catalog_items i
        join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code
        where c.category in ('viatura','arma_nao_letal','municao') order by c.category, c.name, i.codigo""")

documents = {(d[0], d[1]): d for d in inputs["documents"]}
matches: dict = {}
for m in inputs["matches"]:
    matches.setdefault(tuple(m[:3]), []).append(m)

rows: dict[str, dict] = {}
skipped = Counter()
for offer in inputs["offers"]:
    compra_key, numero_item, seq, descricao, unidade, _, _, valor, _, _, category = offer
    if compra_key not in wanted:
        continue
    taser = bool(TASER_PY.search(descricao or ""))
    if category == "viatura":
        group = "viatura"
    elif category == "arma_nao_letal" or taser or (category == "municao" and AMMO.search(descricao or "")):
        group = "nao_letal"
    else:
        skipped["outra categoria"] += 1
        continue
    found = cat.get(normalize_descricao(descricao or ""))
    if found and found[0] == "servico" and found[3] != "baixa":
        skipped[f"{group}: classe de servico"] += 1
        continue
    best = _best(matches.get(tuple(offer[:3]), []), documents)
    if best is None:
        skipped["sem documento"] += 1
        continue
    specific, _ = specific_description(descricao, best[6])
    api = clean_text(descricao)
    key = hashlib.md5(f"{group}|{normalize_descricao(api)}|{normalize_descricao(specific)}".encode()).hexdigest()[:12]
    row = rows.setdefault(key, {"id": key, "group": group, "pncp": api, "pdf": specific if specific != api else "",
                                "units": Counter(), "prices": [], "offers": [], "class": None, "item": None})
    row["units"][flat(unidade, 20)] += 1
    row["prices"].append(float(valor or 0))
    row["offers"].append([compra_key, numero_item, seq])
    if found and found[1] is not None and found[3] != "baixa":
        row["class"] = classes[(found[0], found[1])][1]
        row["item"] = found[2]

print("fora antes dos subagentes:", dict(skipped))
out = []
for row in rows.values():
    row["unit"] = row.pop("units").most_common(1)[0][0]
    prices = row.pop("prices")
    row["price"] = round(statistics.median(prices), 2)
    row["n"] = len(row["offers"])
    out.append(row)
out.sort(key=lambda r: (r["group"], r["id"]))
(OUT / "descricoes.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
by = Counter(r["group"] for r in out)
print("descricoes distintas:", dict(by), "| precos:", {g: sum(r["n"] for r in out if r["group"] == g) for g in by})
print("caracteres (pncp 400 + pdf 500):", {g: sum(len(r["pncp"][:400]) + len(r["pdf"][:500]) for r in out if r["group"] == g) for g in by})
print("com classe do modelo:", sum(1 for r in out if r["class"]), "com item:", sum(1 for r in out if r["item"]))

# catalogo das familias
for name, cats in (("viatura", ("viatura",)), ("nao_letal", ("arma_nao_letal", "municao"))):
    lines, last, count = [], None, 0
    for category, class_name, tipo, codigo, descricao in family:
        if category not in cats:
            continue
        if class_name != last:
            lines.append(f"\n## {class_name}" + ("  (classe de MUNICAO)" if category == "municao" else ""))
            last = class_name
        body = flat(descricao, 600)
        if body.upper().startswith(class_name.upper()):
            body = body[len(class_name):].lstrip(" ,")
        lines.append(f"{codigo}|{body}")
        count += 1
    (OUT / f"catalogo_{name}.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    print(f"catalogo_{name}.txt: {count} itens, {sum(map(len, lines))} caracteres")
print("classes de municao:", sorted({r[1] for r in family if r[0] == "municao"}))
