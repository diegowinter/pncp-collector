"""Fase 8, correcao 11: a rodada 645 (`etapa:pdfs`, derrubada em 2026-12-08 22:39) mandou
um lote de 440 arquivos e ficou sem `stats`; o gasto nao entrou no teto. Lanca nela o
custo estimado (440 x custo medio por arquivo pago), como a etapa faria no envio.

    uv run python avulsos/fase8/lanca_rodada_645.py
"""
from rich.console import Console

from pncp_collector.models import FileExtraction
from pncp_collector.stages import StageContext
from pncp_collector.stages.pdfs import DEFAULT_FILE_COST

context = StageContext(console=Console(quiet=True))
with context.repository_factory() as repo:
    unit = repo.average_cost(FileExtraction, DEFAULT_FILE_COST)
    before = repo.run_cost(645)
    repo.note_run_cost(645, 440 * unit)
    print(f"rodada 645: {before:.4f} -> {repo.run_cost(645):.4f} (440 x {unit:.5f})")
