"""Fase 8, correcao 4: entre os precos retidos por `nao_casou`, quantos tem num documento
da compra (ata pelo prefixo, contrato pela compra) uma linha com o MESMO numero de item
e o MESMO preco unitario (ate 0,5%), e como fica o fornecedor dessa linha contra o do
PNCP (igual pela raiz do CNPJ, diferente, ausente). So leitura.

    uv run python avulsos/fase8/nao_casou_numero_preco.py
"""
from collections import Counter

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SQL = text(
    """
    with fora as (
      select s.compra_key, s.numero_item, s.sequencial_resultado, r.valor_unitario_homologado vu, r.ni_fornecedor ni
        from price_status s
        join itens_resultados r using (compra_key, numero_item, sequencial_resultado)
       where s.status = 'retido' and s.reason = 'nao_casou'
    ), docs as (
      select f.*, e.documento_id, e.supplier_ni, x.value it
        from fora f
        join file_extractions e on e.status = 'ok' and (e.documento_id like f.compra_key || '-%'
             or e.documento_id in (select numero_controle_pncp from contratos c where c.compra_key = f.compra_key))
        cross join lateral jsonb_array_elements(e.items) x
    )
    select compra_key, numero_item, sequencial_resultado, vu, ni, documento_id, supplier_ni, it->>'forn', it->>'n', it->>'vu'
      from docs
     where it->>'n' is not null and (it->>'n') ~ '^[0-9]{1,6}([.,]0+)?$'
       and split_part(replace(it->>'n', ',', '.'), '.', 1)::int = numero_item
       and jsonb_typeof(it->'vu') = 'number' and vu > 0
       and abs((it->>'vu')::numeric - vu) <= 0.005 * vu
    """
)

with build_engine(settings).connect() as conn:
    total = conn.execute(text("select count(*) from price_status where status = 'retido' and reason = 'nao_casou'")).scalar()
    rows = conn.execute(SQL).all()
by_price: dict[tuple, set] = {}
for c, n, s, vu, ni, doc, doc_ni, forn, *_ in rows:
    line_ni = forn or doc_ni
    if not line_ni:
        kind = "ausente"
    elif ni and str(line_ni)[:8] == str(ni)[:8]:
        kind = "igual"
    else:
        kind = "diferente"
    by_price.setdefault((c, n, s), set()).add(kind)
best = Counter("igual" if "igual" in k else "diferente" if "diferente" in k else "ausente" for k in by_price.values())
print(f"retidos nao_casou: {total}; com linha de mesmo numero e mesmo preco: {len(by_price)}")
print("fornecedor da linha:", dict(best))
for key, kinds in list(by_price.items())[:15]:
    print("  ", key, sorted(kinds))
