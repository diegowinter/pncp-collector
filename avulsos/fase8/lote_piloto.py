"""Fase 8: o lote de conferencia do piloto de uma categoria, para subagente.

Le `data/export/categorias/<nome>/linhas_conferencia.csv` (os ids P001...), refaz as
linhas do piloto em memoria (como `piloto`) e grava um bloco por linha, no formato da
auditoria B de 05/12, com a linha do PDF (unidade, quantidade, valores) ao lado do preco
do PNCP. Grava em data/export/fase8/conferencia/<nome>.txt. So leitura no banco.

    uv run python avulsos/fase8/lote_piloto.py drone_rpas [outra ...]
"""
import sys
from pathlib import Path

from rich.console import Console

from pncp_collector import categories as category_files
from pncp_collector.category_rules import read_csv
from pncp_collector.models import FileExtraction
from pncp_collector.stages import Scope, StageContext
from pncp_collector.stages.publicar import PublicarStage

OUT = Path("data/export/fase8/conferencia")


def flat(value, size):
    return " ".join(str(value or "").split())[:size]


def build(name, context):
    sheet = Path(f"data/export/categorias/{name}/linhas_conferencia.csv")
    lines = read_csv(sheet.read_text(encoding="utf-8"))
    category = category_files.load()[name]
    with context.repository_factory() as repo:
        row = repo.category_row(name)
        keys = tuple(row.progress["piloto"]["compra_keys"])
        threshold = repo.interest_threshold(context.config.item_interest_threshold)
        outcomes = PublicarStage(context).outcomes(repo, Scope((name,), threshold, keys))
        by_key = {o.price.key: o for o in outcomes if o.row}
        docs = {}
        for o in by_key.values():
            r = o.row
            docs.setdefault((r["documento_tipo"], r["documento_id"], r["sequencial_documento"]), None)
        for doc in docs:
            extraction = repo.session.get(FileExtraction, doc)
            docs[doc] = extraction.items if extraction else None
    blocks = []
    for line in lines:
        key = (line["compra_key"], int(line["numero_item"]), int(line["sequencial_resultado"]))
        o = by_key.get(key)
        if o is None:
            blocks.append(f"### {line['id']}\n(linha nao encontrada no piloto de agora: julgue so pelo que segue)\nPNCP: {flat(line['descricao_pncp'], 420)}\n")
            continue
        r, p = o.row, o.price
        items = docs.get((r["documento_tipo"], r["documento_id"], r["sequencial_documento"])) or []
        index = r.get("extracted_index")
        it = items[index] if isinstance(index, int) and 0 <= index < len(items) else {}
        blocks.append(
            f"### {line['id']}\n"
            f"PNCP: {flat(p.descricao, 420)}\n"
            f"PNCP unidade: {flat(p.unidade, 25)} | qtd homologada: {p.quantidade} | VALOR HOMOLOGADO (unitario na linha): R$ {r['valor_homologado']} | estimado: R$ {p.estimado} | fornecedor: {flat(p.fornecedor, 80)}\n"
            f"LINHA DO PDF ({r['origem']}, casamento: {r['match_method'] or 'capa'}): {flat(it.get('desc') or (r['descricao_especifica'] if it else '-'), 520)}\n"
            f"PDF marca: {flat(it.get('marca'), 80) or '-'} | un: {it.get('un') or '-'} | qtd: {it.get('qtd')} | valor unitario: {it.get('vu')} | valor total: {it.get('vt')} | n do item no PDF: {it.get('n')} (item {p.numero_item} no PNCP)\n"
            f"CODIGO {r['codigo_catalogo'] or '-'} [{r['nome']}] {flat(r['descricao_base'], 330)}\n"
            f"TIPO DE COMPARACAO: {r['tipo_comparacao']} | avisos: {', '.join(r['warnings']) or '-'}\n"
            f"DESCRICAO ESPECIFICA (linha): {flat(r['descricao_especifica'], 520)}\n"
            f"DESCRICAO ENRIQUECIDA: {flat(r['descricao_enriquecida'], 420)}\n"
        )
    head = (
        f"# Lote: piloto da categoria `{name}` ({len(blocks)} linhas)\n\n"
        f"ESCOPO DA CATEGORIA. Entra: {category.includes}\n"
        f"Nao entra: {category.excludes or '-'}\n"
        f"Natureza esperada: {category.nature} (aquisicao = compra do bem novo; servico = contratacao do servico).\n\n"
    )
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{name}.txt"
    target.write_text(head + "\n".join(blocks), encoding="utf-8")
    print(f"{name}: {len(blocks)} linhas -> {target}")


def main():
    context = StageContext(console=Console(quiet=True))
    for name in sys.argv[1:]:
        build(name, context)


if __name__ == "__main__":
    main()
