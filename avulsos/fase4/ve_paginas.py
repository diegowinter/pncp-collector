"""Fase 4: imprime o texto de algumas paginas de um PDF baixado (so leitura, sem custo).

    uv run python avulsos/fase4/ve_paginas.py <documento_tipo> <documento_id> <sequencial> <primeira> <ultima> [largura]
"""

import re
import sys
from pathlib import Path

import psycopg

from pncp_collector.config import settings
from pncp_collector.files import local_path
from pncp_collector.pdf_tools import Poppler

ROOT = Path(__file__).resolve().parents[2]
env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
tipo, doc_id, seq, first, last = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
width = int(sys.argv[6]) if len(sys.argv) > 6 else 150
key = con.execute(
    "select storage_key from arquivos where documento_tipo = %s and documento_id = %s and sequencial_documento = %s",
    (tipo, doc_id, seq),
).fetchone()[0]
pages = Poppler(settings.poppler_dir).text(local_path(settings, key)).split("\f")
for number in range(first, min(last, len(pages)) + 1):
    lines = [line.rstrip()[:width] for line in pages[number - 1].splitlines() if line.strip()]
    print(f"\n######## pagina {number} ({len(lines)} linhas com texto)")
    for line in lines[:28]:
        print(line)
    if len(lines) > 28:
        print(f"... (+{len(lines) - 28} linhas)")
