"""Monta o pacote final (XLSX + CSV) com as decisoes dos subagentes e, se pedido, grava
as decisoes no banco. uso: monta_pacote.py [--banco]"""
import csv
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from decisoes import descriptions, load  # noqa: E402

from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.ids import parse_ata_key, parse_compra_key, parse_contrato_key
from pncp_collector.plaseg_export import (
    COLUMNS as OLD_COLUMNS,
    _best,
    clean_text,
    end_of_term,
    format_date,
    format_quantity,
    format_value,
)

OUT = Path(__file__).parent
EXPORT = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
NAME = "pacote_plaseg_viatura_nao_letal"
BASE = OLD_COLUMNS[:24]
COLUMNS = BASE + ["Grupo PLASEG", "Tipo do Item", "Confianca do Codigo", "Descricao Enriquecida"]
GROUPS = {"viatura": "Viatura", "arma_nao_letal": "Arma não letal", "municao_nao_letal": "Munição não letal"}
PRICE_FACTOR = 20  # sai o preco 20 vezes acima ou abaixo da mediana da classe
MIN_CLASS = 5  # so em classe com ao menos 5 precos

dec, desc = load(), descriptions()
enriched = {}
for path in sorted(OUT.glob("enriquecida_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        if r.get("id") and (r.get("descricao") or "").strip():
            enriched[r["id"].strip()] = clean_text(r["descricao"])
offer_id = {tuple(o): i for i, r in desc.items() for o in r["offers"]}

# retrabalho de 2026-11-29 (retrabalho_prepara.py): a decisao da unidade substitui a da
# descricao antiga nos precos dela; so vale unidade que o subagente ja decidiu
rw_units = {u["id"]: u for u in json.loads((OUT / "rw_unidades.json").read_text(encoding="utf-8"))} if (OUT / "rw_unidades.json").exists() else {}
rw_dec = {}
for path in sorted(OUT.glob("decisoes_rw_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        if r.get("id") in rw_units:
            rw_dec[r["id"]] = {k: (v or "").strip() for k, v in r.items() if k} | {"source": "subagente"}
rw_offer = {tuple(o): u for u, unit in rw_units.items() if u in rw_dec for o in unit["offers"]}
print("retrabalho:", len(rw_dec), "de", len(rw_units), "unidades decididas;", len(rw_offer), "precos")

factory = build_session_factory(build_engine(settings))
with factory() as session:
    repo = DetailRepository(session)
    inputs = repo.plaseg_export_inputs()
    items = {r[0]: r[1:] for r in session.execute(text("""select i.codigo, i.descricao, c.name, c.context from catalog_items i
        join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code where i.tipo='material'"""))}
    # contrato casado so pela capa (sem arquivo lido): se o PNCP lista arquivo dele, o link
    # e o do arquivo principal (tipo alvo primeiro, depois o de menor sequencial)
    cover_link = {}
    for doc_id, url in session.execute(text("""select documento_id, url from arquivos where url is not null
        order by documento_id, is_target_type desc, sequencial_documento""")):
        cover_link.setdefault(doc_id, url)
    if "--banco" in sys.argv:
        session.execute(text("""create table if not exists package_reviews (
            review_key varchar(12) primary key, package varchar(40) not null, item_group varchar(20) not null,
            descricao text, descricao_pdf text, decision varchar(20) not null, item_code integer,
            confidence varchar(10), item_kind text, reason text, enriched_description text,
            source varchar(40) not null, offers integer not null default 0,
            created_at timestamptz not null default now())"""))
        session.execute(text("delete from package_reviews where package = :p"), {"p": NAME})
        payload = [
            {"k": i, "p": NAME, "g": desc[i]["group"], "d": desc[i]["pncp"], "f": desc[i]["pdf"] or None, "c": d["decisao"],
             "i": int(d["codigo"]) if d["codigo"] else None, "q": d["confianca"] or None, "t": d["tipo"] or None,
             "m": d["motivo"] or None, "e": enriched.get(i), "n": desc[i]["n"],
             "s": "regra" if d["source"] == "regra" else "claude-sonnet-subagente"}
            for i, d in dec.items() if i in desc
        ] + [
            {"k": u, "p": NAME, "g": rw_units[u]["group"], "d": rw_units[u]["pncp"], "f": rw_units[u]["pdf"] or None,
             "c": d["decisao"], "i": int(d["codigo"]) if d["codigo"] else None, "q": d["confianca"] or None,
             "t": d["tipo"] or None, "m": d["motivo"] or None, "e": enriched.get(u), "n": len(rw_units[u]["offers"]),
             "s": "claude-sonnet-subagente-retrabalho"}
            for u, d in rw_dec.items()
        ]
        for start in range(0, len(payload), 1000):
            session.execute(text("""insert into package_reviews (review_key, package, item_group, descricao, descricao_pdf, decision,
                item_code, confidence, item_kind, reason, enriched_description, source, offers)
                values (:k, :p, :g, :d, :f, :c, :i, :q, :t, :m, :e, :s, :n)"""), payload[start : start + 1000])
        session.commit()
        print("banco: package_reviews com", len(payload), "decisoes")

documents = {(d[0], d[1]): d for d in inputs["documents"]}
uf_by_cnpj = dict(inputs["uf_by_cnpj"])
matches: dict = {}
for m in inputs["matches"]:
    matches.setdefault(tuple(m[:3]), []).append(m)

rows, outside = [], []
stats = Counter()
for offer in inputs["offers"]:
    compra_key, numero_item, seq, descricao, unidade, estimado, quantidade, valor, fornecedor, data, _ = offer
    key = offer_id.get((compra_key, numero_item, seq))
    if key is None:
        continue
    stats["precos avaliados"] += 1
    d = dec.get(key)
    if d is None:
        stats["sem decisao"] += 1
        continue
    r = desc[key]
    unit = rw_offer.get((compra_key, numero_item, seq))
    if unit is not None:
        key, d, r = unit, rw_dec[unit], rw_units[unit]
        stats["decididos no retrabalho"] += 1
    if d["decisao"] == "fora":
        stats["fora"] += 1
        outside.append({"Grupo de origem": r["group"], "O que e": d["tipo"], "Motivo": d["motivo"], "Decidido por": d["source"],
                        "Unidade": clean_text(unidade), "Valor Homologado": format_value(valor),
                        "Descricao": (r["pdf"] or r["pncp"])[:500], "Compra": compra_key, "Item": numero_item})
        continue
    linked = matches.get(tuple(offer[:3]), [])
    best = _best(linked, documents)
    tipo, documento_id, link = best[3], best[4], best[7]
    if not link:
        link = cover_link.get(documento_id)
        stats["link pelo arquivo principal do contrato"] += bool(link)
    if not link:  # regra de Diego (2026-11-29): sem arquivo da ata/contrato, nao entra
        stats["fora: sem arquivo do documento"] += 1
        outside.append({"Grupo de origem": r["group"], "O que e": d["tipo"], "Motivo": "documento sem arquivo publicado no PNCP",
                        "Decidido por": "regra", "Unidade": clean_text(unidade), "Valor Homologado": format_value(valor),
                        "Descricao": (r["pdf"] or r["pncp"])[:500], "Compra": compra_key, "Item": numero_item})
        continue
    _, _, orgao, cnpj, uf, term_end, signed = documents[(tipo, documento_id)]
    compra = parse_compra_key(compra_key)
    ata = parse_ata_key(documento_id) if tipo == "ata" else None
    contrato = parse_contrato_key(documento_id) if tipo == "contrato" else None
    others = list(dict.fromkeys(m[7] for m in linked if m[7] and m[7] != link))
    code = int(d["codigo"]) if d["codigo"] else None
    item = items.get(code) if code else None
    rows.append({
        "Codigo CATMAT/CATSER": str(code) if item else "",
        "Material/Servico": "Material",
        "Tipo": clean_text(item[2].split(";")[0]) if item else "",
        "Nome": clean_text(item[1]) if item else "",
        "Descricao Base": clean_text(item[0]) if item else "",
        "Descricao Especifica": r["pdf"] or r["pncp"],
        "Orgao": clean_text(orgao),
        "CNPJ Orgao": cnpj or "",
        "UF": uf or uf_by_cnpj.get(cnpj) or "",
        "Num Controle PNCP": documento_id,
        "Seq Compra": str(compra.sequencial) if compra else "",
        "Seq Ata": str(ata.sequencial_ata) if ata else "",
        "Ano": str(contrato.ano if contrato else compra.ano if compra else ""),
        "Item": str(numero_item),
        "Unidade": clean_text(unidade),
        "Quantidade": format_quantity(quantidade),
        "Valor Homologado": format_value(valor),
        "Valor Estimado": format_value(estimado),
        "Fornecedor": clean_text(fornecedor),
        "Data Resultado": format_date(data),
        "Origem": "Ata" if tipo == "ata" else "Contrato",
        "Fim de Vigencia": format_date(end_of_term(tipo, term_end, signed)),
        "Link PDF": link or "",
        "Outros PDFs": " | ".join(others[:10]),
        "Grupo PLASEG": GROUPS[d["decisao"]],
        "Tipo do Item": d["tipo"],
        "Confianca do Codigo": d["confianca"] if item else "sem codigo",
        "Descricao Enriquecida": enriched.get(key, ""),
        "_price": float(valor or 0),
        "_note": d["motivo"],
    })

# descricao enriquecida final (passo 3, 2026-11-29): feita SO a partir da Descricao Especifica,
# por texto distinto (p3_lotes.key). Substitui a dos passos 2 e 2rw, que usavam o tipo deduzido.
from p3_lotes import key as p3_key  # noqa: E402

p3 = {}
for path in sorted(OUT.glob("enriquecida_p3_*.csv")):
    for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
        if r.get("id") and (r.get("descricao") or "").strip():
            p3[r["id"].strip()] = clean_text(r["descricao"])
if p3:
    for row in rows:
        row["Descricao Enriquecida"] = p3.get(p3_key(" ".join(row["Descricao Especifica"].split())), "")
    stats["enriquecida do passo 3"] = sum(1 for row in rows if row["Descricao Enriquecida"])

# filtro de preco, com cuidado: so o que esta muito longe da mediana da propria classe
by_class: dict = {}
for row in rows:
    by_class.setdefault((row["Grupo PLASEG"], row["Nome"] or row["Tipo do Item"]), []).append(row["_price"])
kept, removed = [], []
for row in rows:
    prices = by_class[(row["Grupo PLASEG"], row["Nome"] or row["Tipo do Item"])]
    median = statistics.median(prices)
    reason = None
    if "unidade de medida" in row["_note"]:
        reason = "preco por unidade de medida (grama, ml), nao por peca"
    elif row["_price"] <= 0:
        reason = "preco zerado"
    elif len(prices) >= MIN_CLASS and row["_price"] > median * PRICE_FACTOR:
        reason = f"mais de {PRICE_FACTOR} vezes a mediana da classe ({format_value(Decimal(str(round(median, 2))))})"
    elif len(prices) >= MIN_CLASS and row["_price"] < median / PRICE_FACTOR:
        reason = f"menos de 1/{PRICE_FACTOR} da mediana da classe ({format_value(Decimal(str(round(median, 2))))})"
    if reason:
        removed.append(row | {"Motivo da Remocao": reason})
    else:
        kept.append(row)
kept.sort(key=lambda r: (r["Grupo PLASEG"], r["Nome"], r["Tipo do Item"], r["_price"]))
stats["no pacote"] = len(kept)
stats["removidos por preco"] = len(removed)

summary = []
groups: dict = {}
for row in kept:
    groups.setdefault((row["Grupo PLASEG"], row["Nome"] or "(sem codigo)"), []).append(row)
for (group, name), items_ in sorted(groups.items(), key=lambda p: (p[0][0], -len(p[1]))):
    prices = [r["_price"] for r in items_]
    conf = Counter(r["Confianca do Codigo"] for r in items_)
    summary.append({"Grupo PLASEG": group, "Nome": name, "Linhas": len(items_), "Confianca alta": conf["alta"],
                    "Confianca media": conf["media"], "Confianca baixa": conf["baixa"],
                    "Menor": format_value(Decimal(str(min(prices)))), "Mediana": format_value(Decimal(str(round(statistics.median(prices), 2)))),
                    "Maior": format_value(Decimal(str(max(prices))))})

from openpyxl import Workbook  # noqa: E402

EXPORT.mkdir(parents=True, exist_ok=True)
book = Workbook(write_only=True)
for title, columns, lines in (
    ("Itens PLASEG", COLUMNS, kept),
    ("Resumo", list(summary[0]) if summary else ["Grupo PLASEG"], summary),
    ("Removidos por preco", COLUMNS + ["Motivo da Remocao"], removed),
    ("Fora do pacote", list(outside[0]) if outside else ["Motivo"], outside),
):
    sheet = book.create_sheet(title)
    sheet.append(columns)
    for line in lines:
        sheet.append([line.get(c, "") for c in columns])
path = EXPORT / f"{NAME}.xlsx"
try:
    book.save(path)
except PermissionError:
    path = EXPORT / f"{NAME}_{datetime.now():%H%M%S}.xlsx"
    book.save(path)
for suffix, columns, lines in (("", COLUMNS, kept), ("_resumo", list(summary[0]) if summary else [], summary),
                               ("_removidos_preco", COLUMNS + ["Motivo da Remocao"], removed)):
    with (EXPORT / f"{NAME}{suffix}.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(lines)

print(dict(stats))
print("por grupo:", Counter(r["Grupo PLASEG"] for r in kept))
print("confianca:", Counter(r["Confianca do Codigo"] for r in kept))
print("com descricao enriquecida:", sum(1 for r in kept if r["Descricao Enriquecida"]), "de", len(kept))
print("origem:", Counter(r["Origem"] for r in kept), "| com link:", sum(1 for r in kept if r["Link PDF"]))
print("fora por tipo:", Counter(o["O que e"] for o in outside).most_common(12))
print("removidos por preco:", Counter(r["Motivo da Remocao"].split("(")[0].strip() for r in removed))
print(path)
