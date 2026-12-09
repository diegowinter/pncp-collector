"""Fase 8, entrega 11: conferencia `B3` das linhas publicadas que as correcoes mudaram
(rodadas de `publicar` a partir de `--desde`, coluna `export_rows.run_id`). Mesmo bloco
de `lote_b2.py` (julgado com `b2/instr_B2.md`). So leitura no banco.

    uv run python avulsos/fase8/lote_b3.py --desde 773
"""
import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

sys.path.insert(0, str(Path(__file__).parent))
from lote_b2 import flat  # noqa: E402

OUT = Path("data/export/fase8/b3")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--desde", type=int, required=True)
    args = parser.parse_args()
    with build_engine(settings).connect() as conn:
        runs = [r[0] for r in conn.execute(text(
            "select id from collection_runs where dataset = 'etapa:publicar' and id >= :d"), {"d": args.desde})]
        rows = [dict(r._mapping) for r in conn.execute(text(
            "select * from export_rows where run_id = any(:r) order by compra_key, numero_item, sequencial_resultado"), {"r": runs})]
        items = {(r.documento_tipo, r.documento_id, r.sequencial_documento): r.items or [] for r in conn.execute(text(
            "select documento_tipo, documento_id, sequencial_documento, items from file_extractions where documento_id = any(:ids)"),
            {"ids": list({r["documento_id"] for r in rows if r["documento_id"]})})}
        pncp = {(r.compra_key, r.numero_item): r.descricao for r in conn.execute(text(
            "select compra_key, numero_item, descricao from itens where compra_key = any(:k)"), {"k": list({r["compra_key"] for r in rows})})}
    keymap, blocks = {}, []
    for n, r in enumerate(rows, start=1):
        rid = f"B3-01-{n:03d}"
        key = (r["compra_key"], r["numero_item"], r["sequencial_resultado"])
        keymap[rid] = {"key": list(key), "stratum": f"B3|{r['price_check']}|{r['match_method']}", "weight": 1.0,
                       "category": r["category"], "documento_id": r["documento_id"], "extracted_index": r["extracted_index"],
                       "codigo_catalogo": r["codigo_catalogo"]}
        doc_items = items.get((r["documento_tipo"], r["documento_id"], r["sequencial_documento"])) or []
        idx = r["extracted_index"]
        it = doc_items[idx] if isinstance(idx, int) and 0 <= idx < len(doc_items) else {}
        blocks.append(
            f"### {rid} | categoria no pacote: {r['category']}\n"
            f"PNCP: {flat(pncp.get((key[0], key[1])), 420)}\n"
            f"PNCP unidade: {flat(r['unidade'], 25)} | qtd homologada: {r['quantidade']} | VALOR HOMOLOGADO (unitario no pacote): R$ {r['valor_homologado']} | estimado: R$ {r['valor_estimado']} | fornecedor: {flat(r['fornecedor'], 70)}\n"
            f"LINHA DO PDF ({r['origem']}, casamento: {r['match_method'] or 'capa'}): {flat(it.get('desc') or '-', 520)}\n"
            f"PDF marca: {flat(it.get('marca'), 80) or '-'} | un: {it.get('un') or '-'} | qtd: {it.get('qtd')} | valor unitario: {it.get('vu')} | valor total: {it.get('vt')} | n do item no PDF: {it.get('n')} (item {key[1]} no PNCP)\n"
            f"CODIGO {r['codigo_catalogo'] or '-'} [{r['nome']}] {flat(r['descricao_base'], 330)}\n"
            f"TIPO DEDUZIDO: {r['tipo_item']} | tipo de comparacao: {r['tipo_comparacao']} | avisos: {', '.join(r['warnings'] or []) or '-'}\n"
            f"DESCRICAO ESPECIFICA (pacote): {flat(r['descricao_especifica'], 520)}\n"
            f"DESCRICAO ENRIQUECIDA: {flat(r['descricao_enriquecida'], 420)}\n"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "B3-01.txt").write_text("\n".join(blocks), encoding="utf-8")
    (OUT / "keymap.json").write_text(json.dumps(keymap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("B3-01.txt", len(blocks))


if __name__ == "__main__":
    main()
