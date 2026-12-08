"""Fase 6: despeja, para estudo sem banco, em data/export/fase6/:
  linhas.jsonl    toda linha de export_rows com o item do catalogo do codigo dela;
  b.jsonl         as linhas da auditoria B com o codigo julgado e o texto dele;
  catalogo.jsonl  os itens das classes da familia de cada categoria ativa.
So leitura."""
import json
import re
from pathlib import Path

import psycopg

from pncp_collector import categories as category_files

OUT = Path("data/export/fase6")
OUT.mkdir(parents=True, exist_ok=True)
env = Path(".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")


def dump(conn, name, sql, params=None):
    cur = conn.execute(sql, params or {})
    cols = [d.name for d in cur.description]
    n = 0
    with (OUT / name).open("w", encoding="utf-8") as fh:
        for row in cur:
            fh.write(json.dumps(dict(zip(cols, row)), ensure_ascii=False, default=str) + "\n")
            n += 1
    print(name, n)


with psycopg.connect(url, options="-c default_transaction_read_only=on") as conn:
    dump(
        conn,
        "linhas.jsonl",
        """select e.compra_key, e.numero_item, e.sequencial_resultado, e.category, e.codigo_catalogo, e.nome,
                  e.descricao_base, e.descricao_especifica, e.descricao_enriquecida, e.tipo_item, e.grupo_plaseg,
                  e.confianca_codigo, e.codigo_atribuido_por, e.description_key, e.valor_homologado, e.unidade,
                  e.documento_tipo, e.documento_id, e.sequencial_documento, e.extracted_index, e.match_method,
                  c.descricao as cat_desc, c.class_code, k.name as class_name,
                  d.descricao as pncp_desc, d.descricao_especifica as dec_especifica, d.decided_by, d.source_text,
                  (select f.items -> e.extracted_index from file_extractions f
                    where f.documento_tipo = e.documento_tipo and f.documento_id = e.documento_id
                      and f.sequencial_documento = e.sequencial_documento) as line
           from export_rows e
           left join catalog_items c on c.codigo = e.codigo_catalogo and c.tipo = 'material'
           left join catalog_classes k on k.class_code = c.class_code and k.tipo = c.tipo
           left join description_decisions d on d.description_key = e.description_key""",
    )
    dump(
        conn,
        "b.jsonl",
        """select a.row_id, a.compra_key, a.numero_item, a.sequencial_resultado, a.stratum, a.weight,
                  a.escopo, a.casamento, a.preco, a.codigo, a.enriquecida, a.linha, a.obs,
                  (a.details->>'codigo_catalogo')::int as codigo_julgado, a.details->>'grupo_plaseg' as grupo,
                  c.descricao as cat_desc, c.class_code, k.name as class_name,
                  e.codigo_catalogo as codigo_agora, e.descricao_base, e.descricao_especifica, e.descricao_enriquecida,
                  e.category, e.description_key,
                  (select d.descricao from description_decisions d where d.description_key = e.description_key) as pncp_desc
           from audit_verdicts a
           left join catalog_items c on c.codigo = (a.details->>'codigo_catalogo')::int and c.tipo = 'material'
           left join catalog_classes k on k.class_code = c.class_code and k.tipo = c.tipo
           left join export_rows e on e.compra_key = a.compra_key and e.numero_item = a.numero_item
                and e.sequencial_resultado = a.sequencial_resultado
           where a.audit = 'B'""",
    )
    rows = [r for r in category_files.catalog_class_rows()]
    pairs = sorted({(r["tipo"], r["class_code"], r["category"]) for r in rows})
    n = 0
    with (OUT / "catalogo.jsonl").open("w", encoding="utf-8") as fh:
        for tipo, class_code, category in pairs:
            cur = conn.execute(
                """select i.codigo, i.descricao, k.name from catalog_items i
                   join catalog_classes k on k.tipo = i.tipo and k.class_code = i.class_code
                   where i.tipo = %s and i.class_code = %s order by i.codigo""",
                (tipo, class_code),
            )
            for codigo, descricao, name in cur:
                fh.write(json.dumps({"category": category, "tipo": tipo, "class_code": class_code, "class_name": name, "codigo": codigo, "descricao": descricao}, ensure_ascii=False) + "\n")
                n += 1
    print("catalogo.jsonl", n)
