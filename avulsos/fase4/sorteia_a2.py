"""Fase 4, entrega 7: sorteia os 40 PDFs longos (mais de 10 paginas) da auditoria `A2`,
que a fase 8 confere (entrega 5 de la). So leitura no banco; grava a lista em
`data/export/fase4/a2_lista.csv`.

    uv run python avulsos/fase4/sorteia_a2.py

Populacao: arquivos lidos com itens, de compra com preco publicado hoje (`export_rows`),
com mais de 10 paginas contadas pelo poppler. Sorteio estavel (md5 do documento): 20 atas
e 20 contratos; dentro de cada tipo, metade com ate 30 paginas e metade acima, para o
documento muito longo nao ficar de fora. Os lidos em blocos entram na conta do tipo.
"""

import csv
import re
from pathlib import Path

import psycopg

from pncp_collector.config import settings
from pncp_collector.files import local_path
from pncp_collector.pdf_tools import Poppler

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "export" / "fase4" / "a2_lista.csv"
PER_CELL = 10  # 2 tipos x 2 faixas de paginas x 10 = 40

env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
poppler = Poppler(settings.poppler_dir)

rows = con.execute(
    """
    select e.documento_tipo, e.documento_id, e.sequencial_documento, a.storage_key, a.url, e.item_count,
           e.input_tokens, coalesce((e.checks->>'chunks')::int, 1), md5(e.documento_id || '|a2')
      from file_extractions e
      join arquivos a using (documento_tipo, documento_id, sequencial_documento)
     where e.status = 'ok' and e.item_count > 0 and a.file_ext = 'pdf' and e.input_tokens >= 6500
       and exists (select 1 from export_rows x where x.documento_tipo = e.documento_tipo
                    and x.documento_id = e.documento_id and x.sequencial_documento = e.sequencial_documento)
     order by 9
    """
).fetchall()
print("candidatos (pelo numero de tokens de entrada):", len(rows))
cells: dict[tuple[str, str], list] = {}
for tipo, doc_id, seq, key, link, count, tokens, chunks, _ in rows:
    if all(len(cells.get((t, band), [])) >= PER_CELL for t in ("ata", "contrato") for band in ("11-30", "31+")):
        break
    path = local_path(settings, key)
    try:
        pages = poppler.pages(path)
    except Exception:  # noqa: BLE001
        continue
    if pages <= 10:
        continue
    cell = cells.setdefault((tipo, "11-30" if pages <= 30 else "31+"), [])
    if len(cell) < PER_CELL:
        cell.append((tipo, doc_id, seq, pages, count, chunks, key, link))

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", encoding="utf-8-sig", newline="") as fh:
    writer = csv.writer(fh, delimiter=";")
    writer.writerow(["row_id", "documento_tipo", "documento_id", "sequencial_documento", "paginas", "itens_extraidos", "blocos", "storage_key", "url"])
    n = 0
    for (tipo, band), chosen in sorted(cells.items()):
        for entry in chosen:
            n += 1
            writer.writerow([f"A2L-{n:02d}", *entry])
        print(f"  {tipo} {band}: {len(chosen)}")
print("gravado:", OUT, "linhas:", n)
