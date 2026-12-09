"""Fase 8: linhas publicadas e documentos por tras delas, pelo pedido da leitura (1 = antigo,
2 = fase 4), e o custo real por arquivo dos lotes recolhidos. So leitura.

    uv run python avulsos/fase8/custo_releitura.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    for row in conn.execute(text(
        """
        select coalesce(e.checks->>'prompt', '1') prompt, r.category, count(*) linhas,
               count(distinct r.documento_id) docs,
               sum(coalesce((e.checks->>'chunks')::int, 1)) blocos
          from export_rows r
          join file_extractions e on e.documento_tipo = r.documento_tipo and e.documento_id = r.documento_id
               and e.sequencial_documento = r.sequencial_documento
         group by 1, 2 order by 2, 1
        """)):
        print(row)
    print(conn.execute(text(
        """
        select count(distinct r.documento_id) from export_rows r
          join file_extractions e on e.documento_tipo = r.documento_tipo and e.documento_id = r.documento_id
               and e.sequencial_documento = r.sequencial_documento
         where coalesce(e.checks->>'prompt', '1') = '1'
        """)).scalar(), "documentos de pedido antigo atras de linha publicada (todas as categorias)")
    print(conn.execute(text("select count(*) from export_rows")).scalar(), "linhas publicadas")
    files, cost = conn.execute(text(
        """select sum((stats->'details'->'collected'->>'files')::int),
                  sum((stats->'details'->'collected'->>'actual_cost_usd')::numeric)
             from collection_runs where dataset = 'etapa:pdfs'
              and stats->'details'->'collected' ? 'actual_cost_usd'""")).one()
    print(f"lotes recolhidos: {files} arquivos, US$ {cost}, US$ {float(cost) / max(files or 1, 1):.4f} por arquivo")
