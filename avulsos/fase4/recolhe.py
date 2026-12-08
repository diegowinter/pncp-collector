"""Fase 4: recolhe os lotes de PDF ja enviados (e ja pagos) ao Gemini, uma vez, sem
enviar nada novo. E o que a etapa `pdfs` faz no comeco de cada rodada.

    uv run python avulsos/fase4/recolhe.py
"""

from pncp_collector.files import ItemExtractor, render_extraction_summary
from rich.console import Console

console = Console()
stats = ItemExtractor(console=console).collect_batches()
render_extraction_summary(console, stats)
