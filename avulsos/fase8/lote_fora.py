"""Fase 8, entrega 6: amostra dos precos que ficaram de fora no casamento, para subagente.

100 precos retidos `nao_casou` e 50 `preco_diverge` das categorias ativas (sorteio
estavel por md5 da chave), cada um com os documentos que o casamento olhou: os do pedido
ao modelo (`item_match_requests.request_map`) e os ligados pelas regras
(`publish_inputs.matches`), com o caminho do PDF e os itens extraidos. O subagente julga
com o PDF na frente: retido certo ou preco bom que ficou de fora.

Grava data/export/fase8/fora/F-<n>.txt e keymap.json. So leitura no banco.

    uv run python avulsos/fase8/lote_fora.py
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

from rich.console import Console
from sqlalchemy import select

from pncp_collector.models import Arquivo, FileExtraction, ItemMatch, ItemMatchRequest
from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.publicar import PublicarStage

ROOT = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\arquivos")
OUT = Path("data/export/fase8/fora")
TAKE = {"nao_casou": 100, "preco_diverge": 50}
PER_LOT = 25
MAX_ITEMS = 40


def flat(value, size):
    return " ".join(str(value or "").split())[:size]


def stable(key):
    return hashlib.md5("|".join(map(str, key)).encode()).hexdigest()


def main():
    context = StageContext(console=Console(quiet=True))
    scope = build_scope(context)
    with context.repository_factory() as repo:
        outcomes = PublicarStage(context).outcomes(repo, scope)
        chosen = []
        for reason, count in TAKE.items():
            pool = sorted((o for o in outcomes if o.reason == reason and o.price.category != "drone_rpas"), key=lambda o: stable(o.price.key))
            print(reason, "populacao", len(pool), Counter(o.price.category for o in pool))
            chosen += [(reason, o) for o in pool[:count]]
        compras = {o.price.compra_key for _, o in chosen}
        asked = {}
        for key, request_map in repo.session.execute(
            select(ItemMatchRequest.compra_key, ItemMatchRequest.request_map).where(ItemMatchRequest.compra_key.in_(compras))
        ):
            offers = {tuple(x) for x in (request_map or {}).get("offers") or ()}
            for doc in (request_map or {}).get("docs") or ():
                for offer in offers:
                    asked.setdefault((key, *offer), []).append(tuple(doc))
        # ligacoes gravadas (inclusive as rebaixadas pela conferencia de preco), com a linha
        linked, line = {}, {}
        for m in repo.session.scalars(select(ItemMatch).where(ItemMatch.compra_key.in_(compras))):
            key, doc = (m.compra_key, m.numero_item, m.sequencial_resultado), (m.documento_tipo, m.documento_id, m.sequencial_documento)
            if m.sequencial_documento:
                linked.setdefault(key, []).append(doc)
                line[(key, doc)] = (m.extracted_index, m.method, m.price_check)
        # ultima saida: as atas lidas da mesma compra (o id da ata comeca pelo da compra)
        atas = {}
        for doc in repo.session.execute(
            select(FileExtraction.documento_tipo, FileExtraction.documento_id, FileExtraction.sequencial_documento).where(
                FileExtraction.documento_tipo == "ata", FileExtraction.status == "ok"
            )
        ):
            compra = doc[1].rsplit("-", 1)[0]
            if compra in compras:
                atas.setdefault(compra, []).append(tuple(doc))
        blocks, keymap = [], {}
        for number, (reason, o) in enumerate(chosen, start=1):
            p = o.price
            fid = f"F{number:03d}"
            keymap[fid] = {"reason": reason, "category": p.category, "key": list(p.key)}
            docs = list(dict.fromkeys(linked.get(p.key, []) + asked.get(p.key, []))) or atas.get(p.compra_key, [])
            parts = [
                f"### {fid} | retido por: {reason} | categoria: {p.category}",
                f"ITEM DO PNCP (item {p.numero_item}): {flat(p.descricao, 400)}",
                f"unidade: {flat(p.unidade, 25)} | qtd homologada: {p.quantidade} | VALOR UNITARIO HOMOLOGADO: R$ {p.valor} | estimado: R$ {p.estimado} | fornecedor: {flat(p.fornecedor, 80)}",
                f"detalhe do pipeline: {flat(o.detail, 300) or '-'}",
            ]
            if not docs:
                parts.append("DOCUMENTOS: nenhum documento com leitura ligado a este preco")
            for n, doc in enumerate(docs[:4], start=1):
                arquivo = repo.session.get(Arquivo, doc)
                extraction = repo.session.get(FileExtraction, doc)
                path = ROOT / arquivo.storage_key if arquivo and arquivo.storage_key else "(sem arquivo local)"
                items = (extraction.items or []) if extraction else []
                parts.append(f"DOC {n}: {doc[0]} {doc[1]} arquivo {doc[2]} | ARQUIVO: {path}")
                hit = line.get((p.key, doc))
                if hit:
                    parts.append(f"  o pipeline ligou este preco a linha [{hit[0]}] deste documento (regra {hit[1]}, conferencia de preco: {hit[2]})")
                if extraction:
                    parts.append(f"  leitura: fornecedor={extraction.supplier_ni} | valor_global={extraction.global_value} | motivo_vazio={extraction.empty_reason} | {extraction.item_count} itens")
                for i, it in enumerate(items[:MAX_ITEMS]):
                    parts.append(f"  [{i}] n={it.get('n')} lote={it.get('lote') or '-'} | {flat(it.get('desc'), 180)} | marca={flat(it.get('marca'), 40) or '-'} | un={it.get('un')} qtd={it.get('qtd')} vu={it.get('vu')} vt={it.get('vt')} forn={it.get('forn') or '-'}")
                if len(items) > MAX_ITEMS:
                    parts.append(f"  ... mais {len(items) - MAX_ITEMS} itens (veja o PDF)")
            blocks.append("\n".join(parts) + "\n")
    OUT.mkdir(parents=True, exist_ok=True)
    for start in range(0, len(blocks), PER_LOT):
        name = f"F-{start // PER_LOT + 1:02d}"
        (OUT / f"{name}.txt").write_text("\n".join(blocks[start:start + PER_LOT]), encoding="utf-8")
        for fid in list(keymap)[start:start + PER_LOT]:
            keymap[fid]["lote"] = name
        print(name, len(blocks[start:start + PER_LOT]))
    (OUT / "keymap.json").write_text(json.dumps(keymap, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
