"""Fase 4: confere contra a API de verdade o caminho `pdf:arquivo` (PDF acima de 18 MB
enviado pela Files API e citado no pedido). PAGO: uma chamada avulsa (centavos de dolar).
Nao grava nada no banco; apaga do Google o arquivo enviado.

    uv run python avulsos/fase4/testa_arquivo_grande.py [quantos]
"""

import sys
import time

from pncp_collector.cli import _stage_context
from pncp_collector.file_rules import EXTRACTION_SCHEMA, GEMINI_PRICES_USD_PER_MTOK, KIND_UPLOAD, parse_extraction
from pncp_collector.files import ItemExtractor
from pncp_collector.stages import build_scope
from pncp_collector.stages.pdfs import PdfsStage

limit = int(sys.argv[1]) if len(sys.argv) > 1 else 1
context = _stage_context()
scope = build_scope(context)
stage = PdfsStage(context)
with context.repository_factory() as repo:
    wanted, _ = stage._work(repo, scope)
    plan = [(row, route) for row, route in stage._to_extract(repo, wanted) if route.name == "pdf:arquivo"]
print("arquivos no caminho pdf:arquivo:", len(plan))
extractor = ItemExtractor(context.config, context.console, repository_factory=context.repository_factory)
price_in, price_out = GEMINI_PRICES_USD_PER_MTOK[context.config.gemini_model]
with extractor.client_factory(context.config) as client:
    for row, route in sorted(plan, key=lambda pair: pair[0].size_bytes or 0)[:limit]:
        _, payloads, record = extractor._prepare(row)
        if payloads is None:
            print(row.key, "nao montou:", record and (record.get("error") or record.get("checks")))
            continue
        payload = payloads[0]
        assert payload.kind == KIND_UPLOAD
        started = time.perf_counter()
        name, uri = client.upload_file(payload.data, "application/pdf", "pncp-pdf-teste")
        print(row.key, f"{payload.size / 1e6:.1f} MB enviado em {time.perf_counter() - started:.0f}s ->", name, uri)
        try:
            request = client.batch_file_request(uri, payload.prompt, EXTRACTION_SCHEMA, 16000)
            result = client.generate(request)
            cost = (result.input_tokens * price_in + (result.output_tokens + result.thought_tokens) * price_out) / 1e6
            print("  fim:", result.status, "tokens:", result.input_tokens, result.output_tokens, f"US$ {cost:.4f}")
            try:
                got = parse_extraction(result.text)
                print("  itens:", len(got.itens), "fornecedor:", got.fornecedor, "tipo:", got.real_type, "sem_itens:", got.empty_reason)
                for item in got.itens[:3]:
                    print("   ", {k: (str(v)[:70] if isinstance(v, str) else v) for k, v in item.items() if v is not None})
            except ValueError as exc:
                print("  resposta nao serviu:", exc, "|", result.text[:200])
        finally:
            client.delete_file(name)
            print("  arquivo apagado do Google")
