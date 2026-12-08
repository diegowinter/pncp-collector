"""Fase 4: o que a etapa `pdfs` enviaria ao Gemini agora, por caminho, e quanto custaria
pela conta do teto. Nao envia e nao grava nada: monta os pedidos no disco temporario so
para contar blocos e achar o arquivo sem conserto.

    uv run python avulsos/fase4/plano_envio.py [--montar]

`--montar` abre cada arquivo dos caminhos de recuperacao (blocos, texto, conversao) e
conta os pedidos; sem ele, so a contagem por caminho.
"""

import sys
from collections import Counter

from pncp_collector.cli import _stage_context
from pncp_collector.files import ItemExtractor
from pncp_collector.models import FileExtraction
from pncp_collector.stages import build_scope
from pncp_collector.stages.pdfs import DEFAULT_FILE_COST, PdfsStage, route_weight

context = _stage_context()
scope = build_scope(context)
stage = PdfsStage(context)
with context.repository_factory() as repo:
    wanted, skipped = stage._work(repo, scope)
    to_download = stage._to_download(repo, scope, wanted)
    plan = stage._to_extract(repo, wanted)
    unit = repo.average_cost(FileExtraction, DEFAULT_FILE_COST)

print(f"arquivos no recorte: {len(wanted)}; contratos pulados (fornecedor que nao venceu): {skipped}")
print(f"a baixar: {to_download}; custo medio por arquivo: US$ {unit:.5f}")
routes = Counter()
reasons = Counter()
cost = Counter()
for row, route in plan:
    name = route.name if route.kind != "ilegivel" else f"ilegivel ({row.file_ext})"
    routes[name] += 1
    cost[name] += unit * route_weight(route)
    if row.extraction_status == "ok":
        reasons[(row.checks or {}).get("reread")] += 1
for name, count in routes.most_common():
    print(f"  {count:6d}  {name:28s} US$ {cost[name]:.2f}")
print(f"  total estimado: US$ {sum(cost.values()):.2f}; releituras por motivo: {dict(reasons)}")

if "--montar" in sys.argv:
    extractor = ItemExtractor(context.config, context.console, repository_factory=context.repository_factory)
    print("poppler:", extractor.poppler.directory)
    built = Counter()
    requests = Counter()
    size = Counter()
    problems = Counter()
    for row, route in plan:
        if route.name == "pdf" and row.file_ext == "pdf":
            continue  # caminho comum: nada a montar
        _, payloads, record = extractor._prepare(row)
        name = f"{route.name} ({row.file_ext})"
        if payloads is None:
            if record is None:
                problems[(name, "sem poppler")] += 1
            elif record["status"] == "ok":
                problems[(name, "ilegivel: " + record["checks"]["unreadable"][:60])] += 1
            else:
                problems[(name, "erro: " + (record["error"] or "")[:60])] += 1
            continue
        built[name] += 1
        requests[name] += len(payloads)
        size[name] += sum(p.size for p in payloads)
    for name, count in built.most_common():
        print(f"  montados {count:5d}  {name:22s} pedidos {requests[name]:5d}  {size[name] / 1e6:8.1f} MB")
    for (name, problem), count in problems.most_common():
        print(f"  {count:5d}  {name:22s} {problem}")
