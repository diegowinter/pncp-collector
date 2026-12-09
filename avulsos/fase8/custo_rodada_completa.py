"""Fase 8, pergunta do Diego "quanto custa o que falta antes da rodada completa": mede
(so leitura) a carga das categorias pelo piloto, os documentos lidos com o pedido antigo
(dentro e fora do recorte das categorias ativas) e o custo medio por documento ja pago.

    uv run python avulsos/fase8/custo_rodada_completa.py
"""
from rich.console import Console
from sqlalchemy import text

from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.casar import CasarStage

context = StageContext(console=Console())
with context.repository_factory() as repo:
    s = repo.session
    print("== categorias (estado, piloto: compras, estimado, gasto, carga estimada) ==")
    for name, status, progress in s.execute(text("select name, status, progress from categories order by name")):
        p = (progress or {}).get("piloto") or {}
        print(f"{name:28s} {status:10s} compras={p.get('total_compras')} est={p.get('estimated_usd')} gasto={p.get('cost_usd')} carga={p.get('load_estimate_usd')} arquivos={p.get('files')}")

    print("\n== custo das rodadas pdfs ==")
    for row in s.execute(text(
        """select count(*), sum((stats->>'cost_usd')::numeric),
                  sum((stats->'details'->'collected'->>'actual_cost_usd')::numeric)
             from collection_runs where dataset = 'etapa:pdfs' and (stats->>'cost_usd')::numeric > 0""")):
        print("rodadas com custo", row[0], "US$ estimado", row[1], "real coletado", row[2])
    last = s.execute(text(
        """select stats->'details'->'collected' from collection_runs
            where dataset = 'etapa:pdfs' and stats->'details'->'collected' ? 'actual_cost_usd'
            order by id desc limit 1""")).scalar()
    print("exemplo collected:", str(last)[:600])
    for row in s.execute(text(
        """select coalesce(checks->>'prompt', '1') prompt, status, count(*),
                  sum(case when item_count > 0 then 1 else 0 end),
                  sum(case when empty_reason = 'ilegivel' then 1 else 0 end)
             from file_extractions group by 1, 2 order by 1, 2""")):
        print(row)

scope = build_scope(context)
keys = sorted(set(CasarStage(context).compra_keys(scope)))
with context.repository_factory() as repo:
    s = repo.session
    q = text(
        """
        with docs as (
          select e.documento_tipo, e.documento_id, e.item_count, e.checks,
                 coalesce(a.compra_key, c.compra_key) compra_key
            from file_extractions e
            left join atas a on e.documento_tipo = 'ata' and a.numero_controle_pncp_ata = e.documento_id
            left join contratos c on e.documento_tipo = 'contrato' and c.numero_controle_pncp = e.documento_id
           where e.status = 'ok' and coalesce(e.checks->>'prompt', '1') = '1'
             and coalesce(e.empty_reason, '') <> 'ilegivel'
        )
        select (compra_key = any(:keys)) no_recorte, documento_tipo,
               count(*) docs,
               sum(case when checks ? 'reread' then 1 else 0 end) com_reread,
               sum(case when checks ? 'reread_failed' then 1 else 0 end) reread_falhou,
               sum(case when checks->>'supplier' in ('ausente', 'parcial') then 1 else 0 end) sem_fornecedor
          from docs group by 1, 2 order by 1, 2
        """)
    print("\n== pedido antigo, ok, legivel: no recorte das ativas? ==")
    for row in s.execute(q, {"keys": keys}):
        print(row)
    q2 = text(
        """
        select count(distinct r.documento_id)
          from export_rows r join file_extractions e on e.documento_id = r.documento_id
         where r.run_id = (select max(run_id) from export_rows)
           and coalesce(e.checks->>'prompt', '1') = '1' and e.status = 'ok'
        """)
    try:
        print("documentos de pedido antigo por tras de linhas publicadas:", s.execute(q2).scalar())
    except Exception as exc:  # noqa: BLE001
        print("export_rows sem documento_id?", str(exc)[:200])
