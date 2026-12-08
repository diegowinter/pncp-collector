"""Fase 4: olha os dados antes de escrever os validadores (so leitura).

    uv run python avulsos/fase4/explora.py

Imprime: amostras de linha curta, de linha com cara de "nao e item", o que ha dentro dos
ZIP baixados e como sao os PDFs com erro "invalid argument".
"""

import random
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import psycopg

from pncp_collector.config import settings

ROOT = Path(__file__).resolve().parents[2]
env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
flat = lambda s, n=110: " ".join((s or "").split())[:n]  # noqa: E731
rng = random.Random(4)

rows = con.execute("select documento_tipo, documento_id, items from file_extractions where status = 'ok' and item_count > 0").fetchall()
items = [(t, d, i, it) for t, d, its in rows for i, it in enumerate(its)]
print("documentos:", len(rows), "itens:", len(items))

short = [flat(it.get("desc")) for *_, it in items if len(flat(it.get("desc"), 500)) <= 15]
print("\n== descricao com ate 15 caracteres:", len(short))
for text, n in Counter(s.lower() for s in short).most_common(60):
    print(f"  {n:5d}  {text}")
print("  -- sorteio")
for text in rng.sample(short, 60):
    print("        ", text)

noword = [flat(it.get("desc")) for *_, it in items if not re.search(r"[A-Za-zÀ-ú]{4}", it.get("desc") or "")]
print("\n== sem palavra de 4 letras:", len(noword))
for text in rng.sample(noword, min(40, len(noword))):
    print("        ", text)

money = [flat(it.get("desc"), 150) for *_, it in items if re.search(r"empenh|restos a pagar|processo n|dota[cç][aã]o|^valor|^total|subtotal|^lote \d+$|^item \d+$", it.get("desc") or "", re.I)]
print("\n== palavras de empenho, total, processo:", len(money))
for text in rng.sample(money, min(70, len(money))):
    print("        ", text)

files = con.execute("select storage_key, file_ext from arquivos where download_status = 'ok' and file_ext = 'zip'").fetchall()
inside = Counter()
for key, _ in files:
    path = Path(settings.files_dir).joinpath(*key.split("/"))
    try:
        with zipfile.ZipFile(path) as zf:
            exts = sorted(Path(n).suffix.lower().lstrip(".") or "?" for n in zf.namelist() if not n.endswith("/"))
    except Exception as exc:  # noqa: BLE001
        exts = [f"erro:{type(exc).__name__}"]
    inside[" ".join(f"{n}x{e}" for e, n in sorted(Counter(exts).items()))] += 1
print("\n== dentro dos ZIP:", len(files))
for text, n in inside.most_common(25):
    print(f"  {n:5d}  {text}")

bad = con.execute(
    "select a.storage_key, a.size_bytes, e.error from file_extractions e join arquivos a using (documento_tipo, documento_id, sequencial_documento) "
    "where e.status = 'erro' and e.error like '%invalid argument%'"
).fetchall()
print("\n== invalid argument:", len(bad))
for key, size, error in bad[:20]:
    path = Path(settings.files_dir).joinpath(*key.split("/"))
    head = path.read_bytes()[:2000] if path.exists() else b""
    print(f"  {size / 1e6:6.1f} MB  existe={path.exists()}  cifrado={b'/Encrypt' in path.read_bytes() if path.exists() else '?'}  cab={head[:8]!r}")
sys.stdout.flush()
