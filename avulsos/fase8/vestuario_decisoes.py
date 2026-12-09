"""Fase 8, vestuario: decisoes de descricao da categoria (piloto) por classe e escopo. So leitura.

    uv run python avulsos/fase8/vestuario_decisoes.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    for row in conn.execute(text(
        """select d.scope_final, d.class_code, c.name, left(d.note, 40), count(*), min(left(d.descricao_especifica, 80))
             from description_decisions d left join catalog_classes c on c.class_code = d.class_code and c.tipo = coalesce(d.catalog_tipo, 'material')
            where d.category = 'vestuario_operacional'
            group by 1, 2, 3, 4 order by 5 desc limit 70""")):
        print(row)
