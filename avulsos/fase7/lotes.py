"""Fase 7: em que estado estao os lotes enviados ao Gemini (arquivos, casamento e
catalogo), sem recolher nem enviar nada. So consulta.

    uv run python avulsos/fase7/lotes.py
"""
from rich.console import Console

from pncp_collector.files import ItemExtractor
from pncp_collector.stages import StageContext


def main():
    context = StageContext(console=Console(quiet=True))
    with context.repository_factory() as repo:
        batches = {f"pdfs:{name}": len(files) for name, files in repo.pending_batches().items()}
        batches.update({f"casar:{name}": len(rows) for name, rows in repo.pending_match_batches().items()})
        batches.update({f"catalogo:{name}": len(rows) for name, rows in repo.pending_catalog_batches().items()})
    if not batches:
        print("nenhum lote esperando")
        return
    with ItemExtractor._default_client(context.config) as client:
        for label, count in sorted(batches.items()):
            kind, name = label.split(":", 1)
            batch = client.get_batch(name)
            print(f"{kind:9} {count:5} itens  {batch.state:30} {name}")


if __name__ == "__main__":
    main()
