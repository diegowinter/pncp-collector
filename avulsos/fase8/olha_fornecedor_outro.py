"""Fase 8, correcao 4: as linhas publicadas pela regra `fornecedor_outro` (preco do PNCP,
fornecedor do PNCP e do PDF, linha do PDF), para conferir. So leitura.

    uv run python avulsos/fase8/olha_fornecedor_outro.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    rows = conn.execute(text(
        """select r.category, r.compra_key, r.numero_item, r.match_method, r.valor_homologado, r.descricao_especifica,
                  i.descricao, res.nome_razao_social_fornecedor, m.documento_id, e.items -> m.extracted_index as line
             from export_rows r
             join itens i using (compra_key, numero_item)
             join itens_resultados res using (compra_key, numero_item, sequencial_resultado)
             join item_matches m on (m.compra_key, m.numero_item, m.sequencial_resultado) = (r.compra_key, r.numero_item, r.sequencial_resultado)
                                and m.method = r.match_method
             left join file_extractions e on (e.documento_tipo, e.documento_id) = (m.documento_tipo, m.documento_id)
            where r.match_method like 'fornecedor_outro%'""")).mappings().all()
for r in rows:
    line = r["line"] or {}
    print(f"\n{r['category']} {r['compra_key']} item {r['numero_item']} {r['match_method']} R$ {r['valor_homologado']}")
    print(f"  PNCP: {(r['descricao'] or '')[:120]} | {r['nome_razao_social_fornecedor'][:40]}")
    print(f"  PDF ({r['documento_id']}): n={line.get('n')} vu={line.get('vu')} forn={line.get('forn')} | {(line.get('desc') or '')[:120]}")
