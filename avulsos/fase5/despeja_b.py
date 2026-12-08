"""Fase 5: despeja as linhas da auditoria B (e C) com os dois lados do casamento, para
estudar regra de preco e de confianca sem ir ao banco a cada tentativa. So leitura.

Saida: data/export/fase5/b_linhas.jsonl (uma linha de B por linha) e c_linhas.jsonl.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import Settings
from pncp_collector.db import build_engine

OUT = Path("data/export/fase5")

B_SQL = """
select v.row_id, v.compra_key, v.numero_item, v.sequencial_resultado, v.stratum, v.weight,
       v.escopo, v.casamento, v.preco, v.codigo, v.linha, v.obs,
       v.documento_tipo, v.documento_id, v.sequencial_documento, v.extracted_index,
       r.ni_fornecedor, r.quantidade_homologada, r.valor_unitario_homologado, r.valor_total_homologado,
       i.descricao, i.unidade_medida, i.valor_unitario_estimado, i.predicted_category,
       e.supplier_ni, e.items -> v.extracted_index as line, e.checks -> 'lines' -> (v.extracted_index::text) as flags,
       e.checks ->> 'real_type' as real_type, e.item_count,
       x.match_method, x.documento_id as now_doc, x.extracted_index as now_index,
       (select count(*) from itens t where t.compra_key = v.compra_key) as total_items,
       c.ni_fornecedor as capa_forn, c.valor_global, coalesce(c.objeto_contrato, a.objeto_contratacao) as objeto
  from audit_verdicts v
  join itens_resultados r using (compra_key, numero_item, sequencial_resultado)
  join itens i using (compra_key, numero_item)
  left join file_extractions e on e.documento_tipo = v.documento_tipo and e.documento_id = v.documento_id
       and e.sequencial_documento = v.sequencial_documento
  left join export_rows x using (compra_key, numero_item, sequencial_resultado)
  left join contratos c on v.documento_tipo = 'contrato' and c.numero_controle_pncp = v.documento_id
  left join atas a on v.documento_tipo = 'ata' and a.numero_controle_pncp_ata = v.documento_id
 where v.audit = :audit
 order by v.row_id
"""


def main() -> None:
    engine = build_engine(Settings())
    OUT.mkdir(parents=True, exist_ok=True)
    with engine.connect() as conn:
        for audit, name in (("B", "b_linhas.jsonl"), ("C", "c_linhas.jsonl")):
            rows = conn.execute(text(B_SQL), {"audit": audit}).mappings().all()
            with (OUT / name).open("w", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(dict(row), ensure_ascii=False, default=str) + "\n")
            print(audit, len(rows), file=sys.stderr)


if __name__ == "__main__":
    main()
