"""Fase 2: que dias a etapa `capas` buscaria agora? So le o banco.

    uv run python avulsos/fase2/plano_de_dias.py
"""

from datetime import date

from rich.console import Console

from pncp_collector.config import settings
from pncp_collector.pipeline import DELTAS, Collector

collector = Collector(settings, Console(quiet=True))
for dataset in DELTAS:
    days = collector.delta_plan(dataset, date.today(), settings.capas_rescan_days)
    span = f"{days[0]} a {days[-1]}" if days else "nenhum"
    print(f"{dataset}: {len(days)} dias ({span})")
