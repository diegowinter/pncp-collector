"""Fase 8, teste de releitura: devolve a leitura antiga (foto `antes.json`) a documentos
dados. Usado nos 4 documentos cuja releitura tirou linha publicada (a decisao do pacote
estava presa ao texto antigo da linha). Marca `reread_failed` para nao voltar ao Gemini e
grava `extracted_at` agora para o casamento refazer a compra.

    uv run python avulsos/fase8/restaura_leitura.py <documento_id> ...           # so mostra
    uv run python avulsos/fase8/restaura_leitura.py --gravar <documento_id> ...
"""
import json
import sys
from datetime import datetime, timezone

from rich.console import Console

from pncp_collector.models import FileExtraction
from pncp_collector.stages import StageContext

write = "--gravar" in sys.argv
docs = [a for a in sys.argv[1:] if a != "--gravar"]
snap = {d["key"][1]: d for d in json.loads(open("data/export/fase8/releitura/antes.json", encoding="utf-8").read())["docs"]}
context = StageContext(console=Console())
with context.repository_factory() as repo:
    for doc in docs:
        old = snap[doc]
        e = repo.session.get(FileExtraction, tuple(old["key"]))
        print(doc, "itens", len(e.items or []), "->", len(old["items"] or []), "fornecedor", e.supplier_ni, "->", old["supplier_ni"])
        if write:
            e.items = old["items"]
            e.item_count = len(old["items"] or [])
            e.supplier_ni = old["supplier_ni"]
            e.checks = dict(old["checks"] or {}) | {"reread_failed": "fase8: releitura tirou linha publicada (decisao presa ao texto antigo); leitura antiga devolvida"}
            e.extracted_at = datetime.now(timezone.utc)
    if write:
        repo.session.commit()
        print("gravado")
