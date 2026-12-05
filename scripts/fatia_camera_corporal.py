"""DESCARTAVEL: rodada expressa das fases 6 e 7 so nas compras com camera corporal (2026-12-05).

Mesma ideia de `fatia_viatura_nao_letal.py`: nao tem regra propria, monta a lista de
compras da fatia e chama as funcoes da base inteira, que aceitam `compra_keys`. A categoria
ja esta no pipeline (`item_rules`); este arquivo so existe para nao esperar a carga inteira
dos PDFs. Quando ela rodar, apaga-se.

Fatia = compras com preco valido em item `camera_corporal`.

    uv run python scripts/fatia_camera_corporal.py medir
    uv run python scripts/fatia_camera_corporal.py baixar
    uv run python scripts/fatia_camera_corporal.py casar
    uv run python scripts/fatia_camera_corporal.py casar-modelo      (Gemini, em lote)
"""

from __future__ import annotations

import argparse
from collections import Counter

from rich.console import Console
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.files import FileDownloader, render_download_summary
from pncp_collector.matching import ItemMatcher, ModelMatcher, render_match_summary, render_model_match_summary

CATEGORY = "camera_corporal"

FATIA_SQL = text(
    """
    select i.compra_key, count(*) as itens
      from itens i
     where i.predicted_category = :category
       and i.predicted_interest >= :limiar
       and i.situacao_compra_item_nome = 'Homologado' and i.tem_resultado
       and exists (select 1 from itens_resultados r
                    where r.compra_key = i.compra_key and r.numero_item = i.numero_item
                      and r.is_valid)
     group by 1
    """
)

console = Console()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("acao", choices=["medir", "baixar", "casar", "casar-modelo"])
    args = parser.parse_args()

    factory = build_session_factory(build_engine(settings))
    with factory() as session:
        repo = DetailRepository(session)
        limiar = repo.interest_threshold(settings.item_interest_threshold)
        rows = session.execute(FATIA_SQL, {"limiar": limiar, "category": CATEGORY}).all()
        keys = sorted(k for k, _ in rows)
        console.print(f"Limiar {limiar}. Fatia: {sum(n for _, n in rows)} itens em {len(keys)} compras.")
        files = repo.files_to_read(limiar, compra_keys=keys) if keys else []
        por_estado = Counter(f"{f.documento_tipo}:{f.download_status or 'pendente'}" for f in files)
        console.print(f"Arquivos a ler: {len(files)} {dict(sorted(por_estado.items()))}")
    if not keys:
        return

    if args.acao == "baixar":
        render_download_summary(console, FileDownloader(settings, console).run(limiar, compra_keys=keys))
    if args.acao == "casar":
        render_match_summary(console, ItemMatcher(settings, console).run(limiar, compra_keys=keys))
    if args.acao == "casar-modelo":
        render_model_match_summary(console, ModelMatcher(settings, console).run(limiar, compra_keys=keys))


if __name__ == "__main__":
    main()
