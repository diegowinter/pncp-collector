"""Fase 4: olha o resultado do teste pequeno (`teste_pequeno.json`) contra o que esta no
banco (so leitura).

    uv run python avulsos/fase4/ve_teste.py
"""

import json
import re
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
report = json.loads((ROOT / "data" / "export" / "fase4" / "teste_pequeno.json").read_text(encoding="utf-8"))
env = (ROOT / ".env").read_text(encoding="utf-8")
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
con = psycopg.connect(url, options="-c default_transaction_read_only=on")
flat = lambda s, n=90: " ".join(str(s or "").split())[:n]  # noqa: E731


def show(item):
    return f"n={flat(item.get('n'), 6):6} lote={flat(item.get('lote'), 4):4} vu={item.get('vu')} qtd={item.get('qtd')} vt={item.get('vt')} | {flat(item.get('desc'))}"


for entry in report["long"]:
    tipo, doc_id, seq = entry["documento"].split("|")
    old = con.execute(
        "select items from file_extractions where documento_tipo = %s and documento_id = %s and sequencial_documento = %s",
        (tipo, doc_id, int(seq)),
    ).fetchone()[0]
    print(f"\n=== {entry['documento']} paginas {entry['paginas']} itens por bloco {entry['itens_por_bloco']}")
    start = 0
    for block, count in enumerate(entry["itens_por_bloco"], start=1):
        lines = entry["itens"][start : start + count]
        start += count
        if lines:
            print(f"  bloco {block}: primeira {show(lines[0])}")
            print(f"  bloco {block}: ultima   {show(lines[-1])}")
    old_n = {str(i.get("n") or "").lstrip("0") for i in old}
    new_n = {str(i.get("n") or "").lstrip("0") for i in entry["itens"]}
    for item in old:
        if str(item.get("n") or "").lstrip("0") not in new_n:
            print("  so no inteiro:", show(item))
    print("  sem preco (vu e vt vazios) em blocos:", sum(1 for i in entry["itens"] if i.get("vu") is None and i.get("vt") is None),
          "| no inteiro:", sum(1 for i in old if i.get("vu") is None and i.get("vt") is None))
    extra = [i for i in entry["itens"][len(old):]][:4]
    for item in extra:
        print("  alem do inteiro:", show(item))

for entry in report["audit_a"]:
    notes = [n for n in entry.get("anotacoes", []) if n["resultado"] in ("nao_comparavel", "continua")]
    if notes:
        print(f"\n--- {entry['row_id']} itens {entry['itens_antes']} -> {entry['itens_agora']}")
        for note in notes[:6]:
            print("   ", note)
