"""Fase 4: passa o conferidor (`extraction_rules`) em toda extracao ainda nao conferida.
Sem rede e sem custo; e o passo que a etapa `pdfs` faz a cada rodada.

    uv run python avulsos/fase4/confere.py
"""

from pncp_collector.files import ExtractionChecker
from rich.console import Console

stats = ExtractionChecker(console=Console()).run()
for key, value in stats.as_dict().items():
    print(f"{key}: {value}")
