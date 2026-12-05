import csv
import json
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

base = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\export")
rows = list(csv.DictReader((base / "pacote_plaseg_viatura_nao_letal.csv").open(encoding="utf-8-sig", newline="")))
hit = [r for r in rows if r["Codigo CATMAT/CATSER"] == "150682" and r["CNPJ Orgao"].startswith("00509018") and r["Seq Compra"] == "3462"]
print("linhas:", len(hit))
for r in hit:
    for k, v in r.items():
        print(f"  {k}: {v[:300]}")
doc = hit[0]["Num Controle PNCP"]
with build_engine(settings).connect() as c:
    q = lambda sql, **p: c.execute(text(sql), p).all()
    print("\nCATMAT 150682:", q("select i.tipo, i.codigo, i.descricao, c.name from catalog_items i join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code where i.codigo=150682"))
    print("itens so com NOME: na classe AUTOMOVEL:", q("select codigo, descricao from catalog_items where class_code=3142 and tipo='material' and descricao ilike '%NOME:%'"))
    print("\ncontrato:", q("select numero_controle_pncp, compra_key, ni_fornecedor, valor_global, left(objeto_contrato, 300) from contratos where numero_controle_pncp=:d", d=doc))
    k = q("select compra_key from contratos where numero_controle_pncp=:d", d=doc)[0][0]
    print("itens da compra:", q("select numero_item, left(descricao, 200), predicted_category from itens where compra_key=:k order by 1", k=k))
    print("resultados:", q("select numero_item, sequencial_resultado, ni_fornecedor, valor_unitario_homologado, quantidade_homologada, is_valid, is_winner from itens_resultados where compra_key=:k", k=k))
    print("ligacoes:", q("select documento_tipo, documento_id, sequencial_documento, extracted_index, method, kind, stage from item_matches where compra_key=:k", k=k))
    print("arquivos:", q("select documento_tipo, documento_id, sequencial_documento, tipo_documento_nome, titulo, download_status, file_ext, size_bytes from arquivos where documento_id in (select documento_id from item_matches where compra_key=:k)", k=k))
    for e in q("select documento_id, sequencial_documento, status, error, item_count, empty_reason, global_value, items from file_extractions where documento_id in (select documento_id from item_matches where compra_key=:k)", k=k):
        print("\nextracao:", e[:7])
        print("  itens:", json.dumps(e[7], ensure_ascii=False)[:1500])

# quantas linhas do pacote tem descricao especifica pobre e de onde vem
poor = [r for r in rows if len(r["Descricao Especifica"]) <= 40]
print("\nlinhas com descricao especifica de ate 40 caracteres:", len(poor), "| enriquecida tambem curta (<=40):", sum(1 for r in poor if len(r["Descricao Enriquecida"]) <= 40))
print("codigos 'so NOME' no pacote:", Counter(r["Codigo CATMAT/CATSER"] for r in rows if "NOME:" in r["Descricao Base"] and r["Descricao Base"].count(":") == 1).most_common(12))
print("total linhas com codigo generico (so NOME):", sum(1 for r in rows if "NOME:" in r["Descricao Base"] and r["Descricao Base"].count(":") == 1))
