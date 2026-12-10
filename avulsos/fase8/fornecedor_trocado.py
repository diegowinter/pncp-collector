"""Fase 8, correcao 4 (fornecedor trocado): para cada preco retido por `nao_casou` que tem
num documento da compra uma linha de MESMO numero e MESMO preco unitario (ate 0,5%) com
fornecedor DIFERENTE do PNCP, mostra o caso inteiro: descricao do PNCP x linha do PDF,
fornecedor de cada lado, se o fornecedor do PDF venceu outro item da compra no PNCP e
se o do PNCP aparece em alguma linha do documento. So leitura.

    uv run python avulsos/fase8/fornecedor_trocado.py
"""
from collections import Counter
from difflib import SequenceMatcher

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine
from pncp_collector.scope_rules import plain

SQL = text(
    """
    with fora as (
      select s.compra_key, s.numero_item, s.sequencial_resultado, s.category, r.valor_unitario_homologado vu,
             r.ni_fornecedor ni, r.nome_razao_social_fornecedor nome, i.descricao
        from price_status s
        join itens_resultados r using (compra_key, numero_item, sequencial_resultado)
        join itens i using (compra_key, numero_item)
       where s.status = 'retido' and s.reason = 'nao_casou'
    ), docs as (
      select f.*, e.documento_tipo, e.documento_id, e.supplier_ni, e.items, x.value it
        from fora f
        join file_extractions e on e.status = 'ok' and (e.documento_id like f.compra_key || '-%'
             or e.documento_id in (select numero_controle_pncp from contratos c where c.compra_key = f.compra_key))
        cross join lateral jsonb_array_elements(e.items) x
    )
    select compra_key, numero_item, sequencial_resultado, category, vu, ni, nome, descricao,
           documento_tipo, documento_id, supplier_ni, it, items
      from docs
     where it->>'n' is not null and (it->>'n') ~ '^[0-9]{1,6}([.,]0+)?$'
       and split_part(replace(it->>'n', ',', '.'), '.', 1)::int = numero_item
       and jsonb_typeof(it->'vu') = 'number' and vu > 0
       and abs((it->>'vu')::numeric - vu) <= 0.005 * vu
    """
)


def root(ni):
    return str(ni or "")[:8]


with build_engine(settings).connect() as conn:
    rows = conn.execute(SQL).mappings().all()
    winners = {}
    for r in rows:
        if r["compra_key"] not in winners:
            winners[r["compra_key"]] = {
                root(ni): (n, s) for ni, n, s in conn.execute(text(
                    "select ni_fornecedor, numero_item, sequencial_resultado from itens_resultados where compra_key = :c"),
                    {"c": r["compra_key"]}).all()
            }

stats = Counter()
seen = set()
for r in rows:
    it = r["it"]
    line_ni = it.get("forn") or r["supplier_ni"]
    if not line_ni or root(line_ni) == root(r["ni"]):
        continue
    key = (r["compra_key"], r["numero_item"], r["sequencial_resultado"])
    if key in seen:
        continue
    seen.add(key)
    alike = SequenceMatcher(None, plain(r["descricao"])[:200], plain(it.get("desc"))[:200]).ratio()
    pdf_winner = root(line_ni) in winners[r["compra_key"]]
    pncp_in_doc = any(root(x.get("forn")) == root(r["ni"]) for x in (r["items"] or [])) or root(r["supplier_ni"]) == root(r["ni"])
    doc_forn_by_line = sum(1 for x in (r["items"] or []) if x.get("forn"))
    stats["casos"] += 1
    stats[f"cat:{r['category']}"] += 1
    stats[f"descricao parecida>=0.5:{alike >= 0.5}"] += 1
    stats[f"fornecedor do PDF venceu algo na compra:{pdf_winner}"] += 1
    stats[f"fornecedor do PNCP aparece no documento:{pncp_in_doc}"] += 1
    stats[f"fornecedor por linha no documento:{doc_forn_by_line > 0}"] += 1
    print(f"\n{key} {r['category']} {r['documento_tipo']} {r['documento_id']} vu={r['vu']}")
    print(f"  PNCP: {plain(r['descricao'])[:110]} | {r['nome'][:40]} {root(r['ni'])}")
    print(f"  PDF : {plain(it.get('desc'))[:110]} | {str(it.get('forn'))[:20]} doc={root(r['supplier_ni'])}")
    print(f"  parecida={alike:.2f} pdf_venceu_na_compra={pdf_winner} pncp_no_doc={pncp_in_doc} linhas_com_forn={doc_forn_by_line}/{len(r['items'] or [])}")
print()
for k, v in sorted(stats.items()):
    print(f"{k}: {v}")
