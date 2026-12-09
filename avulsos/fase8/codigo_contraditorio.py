"""Fase 8, item 7 da lista: as linhas que a conferencia (B2, B3, pilotos) julgou com
codigo contraditorio ou generico com item melhor, com a linha publicada de agora (codigo,
descricao do item do catalogo, especifica, PNCP). So leitura.

    uv run python avulsos/fase8/codigo_contraditorio.py [categoria] > saida.txt
"""
import sys
from collections import Counter

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

cat = sys.argv[1] if len(sys.argv) > 1 else None
SQL = text(
    """
    select v.audit, v.row_id, v.codigo, v.obs, r.category, r.codigo_catalogo, r.descricao_base,
           r.descricao_especifica, i.descricao, r.codigo_atribuido_por, r.tipo_comparacao, r.warnings
      from audit_verdicts v
      join export_rows r on r.compra_key = v.compra_key and r.numero_item = v.numero_item
           and r.sequencial_resultado = v.sequencial_resultado
      left join itens i on i.compra_key = r.compra_key and i.numero_item = r.numero_item
     where (v.audit in ('B2', 'B3') or v.audit like 'piloto:%')
       and v.codigo is not null and v.codigo not in ('ok', 'sem_codigo')
       and (cast(:cat as text) is null or r.category = :cat)
     order by r.category, v.codigo, v.row_id
    """
)
with build_engine(settings).connect() as conn:
    rows = conn.execute(SQL, {"cat": cat}).all()
print(Counter((r.category, r.codigo) for r in rows))
for r in rows:
    print(f"\n[{r.audit} {r.row_id}] {r.category} veredito={r.codigo} codigo={r.codigo_catalogo} por={r.codigo_atribuido_por} tipo={r.tipo_comparacao}")
    print(f"  CATALOGO: {(r.descricao_base or '')[:230]}")
    print(f"  ESPECIF.: {(r.descricao_especifica or '')[:230]}")
    print(f"  PNCP    : {(r.descricao or '')[:230]}")
    print(f"  OBS     : {(r.obs or '')[:300]}")
