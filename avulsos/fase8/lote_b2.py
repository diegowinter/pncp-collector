"""Fase 8, entrega 4: lotes da conferencia nova `B2` (GABARITO.md, secao 4), para subagente.

Entram, das linhas de `export_rows` de agora:
- as linhas da auditoria B que continuam publicadas mas MUDARAM (outro documento, outra
  linha do PDF ou preco corrigido pelo PDF) ou so mudaram de CODIGO (o veredito de
  codigo e enriquecida delas nao vale mais): estrato `B_mudou` / `B_codigo`, peso o de B;
- 300 linhas novas (fora de B), sorteio estavel (md5 da chave), estratificadas por
  categoria e metodo do casamento, com no minimo 8 por estrato que tenha linhas; peso =
  linhas do estrato / amostra do estrato.

Formato do bloco: o da auditoria B (instr_B.md), com a linha do PDF e seus valores.
Grava data/export/fase8/b2/B2-<nn>.txt e keymap.json. So leitura no banco.

    uv run python avulsos/fase8/lote_b2.py
"""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

OUT = Path("data/export/fase8/b2")
NEW = 300
MIN_PER_STRATUM = 8
PER_LOT = 60
PRICE_CHANGED = "unitario_corrigido_pelo_pdf"


def flat(value, size):
    return " ".join(str(value or "").split())[:size]


def stable(key):
    return hashlib.md5("|".join(map(str, key)).encode()).hexdigest()


def method_bucket(method):
    """Mesmos grupos da auditoria B (tallyB.strat), pelo metodo gravado na linha."""
    m = method or ""
    if not m or m.startswith("contrato:") or m.endswith("+valor"):
        return "capa"
    if m.startswith("modelo") or m.startswith("llm"):
        return "modelo"
    if m == "fornecedor+numero":
        return "forn+numero"
    if m in ("preco+numero", "preco+descricao", "lote", "fornecedor+lote"):
        return "sem_fornecedor/lote"
    if "item_unico" in m or "quantidade" in m:
        return "unico/quantidade"
    if m == "fornecedor+preco+descricao":
        return "forn+preco+descricao"
    return "forn+preco+numero"


def main():
    engine = build_engine(settings)
    with engine.connect() as conn:
        rows = [dict(r._mapping) for r in conn.execute(text("select * from export_rows"))]
        b = {
            (r.compra_key, r.numero_item, r.sequencial_resultado): r
            for r in conn.execute(text(
                "select compra_key, numero_item, sequencial_resultado, weight, documento_id, extracted_index,"
                " details->>'codigo_catalogo' as codigo from audit_verdicts where audit = 'B'"))
        }
    by_key = {(r["compra_key"], r["numero_item"], r["sequencial_resultado"]): r for r in rows}
    chosen = []  # (key, stratum, weight)
    for key, v in b.items():
        row = by_key.get(key)
        if row is None:
            continue
        same_line = v.documento_id == row["documento_id"] and v.extracted_index == row["extracted_index"] and PRICE_CHANGED not in (row["warnings"] or ())
        same_code = (v.codigo or "") == (str(row["codigo_catalogo"]) if row["codigo_catalogo"] else "")
        if not same_line:
            chosen.append((key, "B_mudou", float(v.weight or 1)))
        elif not same_code:
            chosen.append((key, "B_codigo", float(v.weight or 1)))
    strata = defaultdict(list)
    for key, row in by_key.items():
        if key not in b:
            strata[f"{row['category']}|{method_bucket(row['match_method'])}"].append(key)
    total = sum(len(v) for v in strata.values())
    take = {s: max(min(MIN_PER_STRATUM, len(keys)), round(NEW * len(keys) / total)) for s, keys in strata.items()}
    while sum(take.values()) > NEW:  # corta dos maiores ate fechar 300
        biggest = max(take, key=lambda s: take[s])
        take[biggest] -= 1
    for s, keys in strata.items():
        picked = sorted(keys, key=stable)[: take[s]]
        for key in picked:
            chosen.append((key, s, len(keys) / len(picked)))
    print("B mudou/codigo:", Counter(s for _, s, _ in chosen if s.startswith("B_")))
    print("novas por estrato:", {s: (take[s], len(strata[s])) for s in sorted(strata)})

    docs = {(by_key[k]["documento_tipo"], by_key[k]["documento_id"], by_key[k]["sequencial_documento"]) for k, _, _ in chosen}
    compras = {k[0] for k, _, _ in chosen}
    with engine.connect() as conn:
        items = {}
        for r in conn.execute(text(
            "select documento_tipo, documento_id, sequencial_documento, items from file_extractions"
            " where documento_id = any(:ids)"), {"ids": list({d[1] for d in docs if d[1]})}):
            items[(r.documento_tipo, r.documento_id, r.sequencial_documento)] = r.items or []
        pncp = {}
        for r in conn.execute(text(
            "select compra_key, numero_item, descricao from itens where compra_key = any(:keys)"), {"keys": list(compras)}):
            pncp[(r.compra_key, r.numero_item)] = r.descricao
    chosen.sort(key=lambda c: stable(c[0]))
    keymap, blocks = {}, []
    for n, (key, stratum, weight) in enumerate(chosen, start=1):
        r = by_key[key]
        lot = (n - 1) // PER_LOT + 1
        rid = f"B2-{lot:02d}-{(n - 1) % PER_LOT + 1:03d}"
        keymap[rid] = {"key": list(key), "stratum": stratum, "weight": weight, "category": r["category"],
                       "documento_id": r["documento_id"], "extracted_index": r["extracted_index"], "codigo_catalogo": r["codigo_catalogo"]}
        doc_items = items.get((r["documento_tipo"], r["documento_id"], r["sequencial_documento"])) or []
        idx = r["extracted_index"]
        it = doc_items[idx] if isinstance(idx, int) and 0 <= idx < len(doc_items) else {}
        blocks.append((lot, (
            f"### {rid} | categoria no pacote: {r['category']}\n"
            f"PNCP: {flat(pncp.get((key[0], key[1])), 420)}\n"
            f"PNCP unidade: {flat(r['unidade'], 25)} | qtd homologada: {r['quantidade']} | VALOR HOMOLOGADO (unitario no pacote): R$ {r['valor_homologado']} | estimado: R$ {r['valor_estimado']} | fornecedor: {flat(r['fornecedor'], 70)}\n"
            f"LINHA DO PDF ({r['origem']}, casamento: {r['match_method'] or 'capa'}): {flat(it.get('desc') or '-', 520)}\n"
            f"PDF marca: {flat(it.get('marca'), 80) or '-'} | un: {it.get('un') or '-'} | qtd: {it.get('qtd')} | valor unitario: {it.get('vu')} | valor total: {it.get('vt')} | n do item no PDF: {it.get('n')} (item {key[1]} no PNCP)\n"
            f"CODIGO {r['codigo_catalogo'] or '-'} [{r['nome']}] {flat(r['descricao_base'], 330)}\n"
            f"TIPO DEDUZIDO: {r['tipo_item']} | tipo de comparacao: {r['tipo_comparacao']} | avisos: {', '.join(r['warnings'] or []) or '-'}\n"
            f"DESCRICAO ESPECIFICA (pacote): {flat(r['descricao_especifica'], 520)}\n"
            f"DESCRICAO ENRIQUECIDA: {flat(r['descricao_enriquecida'], 420)}\n"
        )))
    OUT.mkdir(parents=True, exist_ok=True)
    for lot in sorted({b[0] for b in blocks}):
        part = [text_ for number, text_ in blocks if number == lot]
        (OUT / f"B2-{lot:02d}.txt").write_text("\n".join(part), encoding="utf-8")
        print(f"B2-{lot:02d}.txt", len(part))
    (OUT / "keymap.json").write_text(json.dumps(keymap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("total", len(keymap))


if __name__ == "__main__":
    main()
