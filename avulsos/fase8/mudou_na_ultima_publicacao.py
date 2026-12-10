"""Fase 8: precos que a ultima `publicar` (maior `price_status.run_id`) deixou fora da
entrega, com etapa, motivo e detalhe (linha publicada que saiu). So leitura.

    uv run python avulsos/fase8/mudou_na_ultima_publicacao.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    run = conn.execute(text("select max(run_id) from price_status")).scalar()
    rows = conn.execute(text(
        """select s.category, s.stage, s.status, s.reason, left(s.detail, 120), s.compra_key, s.numero_item
             from price_status s
            where s.run_id = :run and s.status <> 'publicado'
              and s.category in ('viatura', 'arma_nao_letal', 'drone_rpas', 'camera_corporal')
            order by 1, 2, 4"""), {"run": run}).all()
print("rodada", run, "precos nao publicados tocados:", len(rows))
from collections import Counter
print(Counter((r[0], r[1], r[2], r[3]) for r in rows).most_common(20))
print(Counter(r[4] for r in rows).most_common(8))
with build_engine(settings).connect() as conn:
    print("andando em casar, por rodada que tocou por ultimo:", conn.execute(text(
        """select run_id, count(*) from price_status where stage = 'casar' and status = 'andando'
            group by 1 order by 1""")).all())
