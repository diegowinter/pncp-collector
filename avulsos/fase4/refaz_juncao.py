"""Fase 4: refaz, sem custo, a juncao dos blocos de um resultado gravado do teste pequeno
(as leituras por bloco sao reconstruidas pela contagem `itens_por_bloco`; so vale para o
resultado em que a juncao nao tirou nenhuma linha).

    uv run python avulsos/fase4/refaz_juncao.py [arquivo.json]
"""

import json
import re
import sys
from pathlib import Path

import psycopg

from pncp_collector import extraction_rules
from pncp_collector.file_rules import Extraction, merge_extractions

ROOT = Path(__file__).resolve().parents[2]
name = sys.argv[1] if len(sys.argv) > 1 else "teste_pequeno_longos2.json"
report = json.loads((ROOT / "data" / "export" / "fase4" / name).read_text(encoding="utf-8"))
env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")

for entry in report["long"]:
    tipo, doc_id, seq = entry["documento"].split("|")
    counts = entry["itens_por_bloco"]
    if sum(counts) != len(entry["itens"]):
        print(entry["documento"], "ja veio com linhas tiradas na juncao: nao da para refazer")
        continue
    parts, start = [], 0
    for count in counts:
        parts.append(Extraction(None, entry["itens"][start : start + count]))
        start += count
    merged = merge_extractions(parts).itens
    old, cover = con.execute(
        "select e.items, c.valor_global from file_extractions e join contratos c on c.numero_controle_pncp = e.documento_id "
        "where e.documento_tipo = %s and e.documento_id = %s and e.sequencial_documento = %s",
        (tipo, doc_id, int(seq)),
    ).fetchone()
    checks = extraction_rules.document_checks(tipo, merged, None, cover_value=cover)
    number = lambda i: str(i.get("n") or "").lstrip("0")  # noqa: E731
    print(
        entry["documento"],
        {
            "itens_inteiro": len(old),
            "itens_em_blocos": len(merged),
            "faltando": sorted({number(i) for i in old} - {number(i) for i in merged}),
            "a_mais": len(merged) - len(old),
            "soma_x_capa": checks["sum_vs_cover"],
            "razao": checks["sum_ratio"],
            "marcas": checks["flags"],
        },
    )
