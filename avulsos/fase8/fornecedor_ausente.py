"""Fase 8, correcao 4: nos precos bons de fora com `fornecedor_ausente`, o CNPJ do
vencedor no PNCP contra o do documento e o dos itens lidos (raiz de 8 digitos = mesma
empresa, matriz ou filial). So leitura.

    uv run python avulsos/fase8/fornecedor_ausente.py F049 F063 F077 F094
"""
import json
import sys
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

keymap = json.loads(Path("data/export/fase8/fora/keymap.json").read_text(encoding="utf-8"))
with build_engine(settings).connect() as conn:
    cols = [r[0] for r in conn.execute(text("select column_name from information_schema.columns where table_name = 'itens_resultados'"))]
    ni_col = next(c for c in ("ni_fornecedor", "ni_fornecedor_vencedor", "cnpj_fornecedor") if c in cols)
    for fid in sys.argv[1:]:
        key = keymap[fid]["key"]
        ni = conn.execute(text(f"select {ni_col} from itens_resultados where compra_key = :c and numero_item = :n and sequencial_resultado = :s"),
                          {"c": key[0], "n": key[1], "s": key[2]}).scalar()
        print(f"== {fid} PNCP {ni}")
        docs = conn.execute(text(
            "select documento_id, supplier_ni, (select array_agg(distinct i->>'forn') from jsonb_array_elements(items) i) "
            "from file_extractions where status = 'ok' and (documento_id like :ata or documento_id in "
            "(select numero_controle_pncp from contratos where numero_controle_pncp_compra = :c))"), {"ata": key[0] + "-%", "c": key[0]}).all()
        for doc, supplier, forns in docs[:6]:
            same = [x for x in [supplier, *(forns or [])] if x and ni and x[:8] == str(ni)[:8]]
            print(f"   {doc} doc={supplier} itens={forns} | raiz igual: {same}")
