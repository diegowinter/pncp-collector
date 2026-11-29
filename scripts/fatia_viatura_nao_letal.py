"""DESCARTAVEL: roda a fase 6 so na fatia de viaturas e armas nao letais (2026-11-28).

Experimento e demanda pontual de Diego. Nao tem regra propria: monta a lista de compras
da fatia e chama as mesmas funcoes da base inteira (`FileDownloader` etc.), que aceitam
`compra_keys`. Quando o trabalho acabar, apaga-se so este arquivo.

Fatia = compras com preco valido em item de interesse (o recorte de sempre) que seja:
  - viatura:    predicted_category = 'viatura'
  - nao letal:  predicted_category = 'arma_nao_letal', ou descricao que cita o taser
                pelos nomes de catalogo (o classificador joga parte deles em municao
                ou outros)

    uv run python scripts/fatia_viatura_nao_letal.py medir
    uv run python scripts/fatia_viatura_nao_letal.py baixar [--limit N]
    uv run python scripts/fatia_viatura_nao_letal.py casar
    uv run python scripts/fatia_viatura_nao_letal.py casar-modelo [--limit N]
    uv run python scripts/fatia_viatura_nao_letal.py casar-reaplicar
    uv run python scripts/fatia_viatura_nao_letal.py catalogo [--limit N]             (Gemini, em lote)
    uv run python scripts/fatia_viatura_nao_letal.py catalogo-openrouter [--limit N]       (temporario, chamadas diretas)
    uv run python scripts/fatia_viatura_nao_letal.py catalogo-openrouter-lote [--limit N]  (temporario, metade do preco)
    uv run python scripts/fatia_viatura_nao_letal.py exportar                         (arquivos no formato PLASEG)
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

from rich.console import Console
from sqlalchemy import text

from pncp_collector.catalog import CatalogClassifier, render_catalog_summary
from pncp_collector.catalog_openrouter import OpenRouterCatalogClassifier
from pncp_collector.config import settings
from pncp_collector.db import DetailRepository, build_engine, build_session_factory
from pncp_collector.files import FileDownloader, render_download_summary
from pncp_collector.matching import ItemMatcher, ModelMatcher, render_match_summary, render_model_match_summary
from pncp_collector.plaseg_export import export, render_export_summary

TASER = r"taser|incapacitante|dardos? energizad|\yspark\y|eletro-?choque|arma de choque"

FATIA_SQL = text(
    """
    select i.compra_key,
           case when i.predicted_category = 'viatura' then 'viatura' else 'nao_letal' end as grupo,
           count(*) as itens
      from itens i
     where i.predicted_interest >= :limiar
       and i.situacao_compra_item_nome = 'Homologado' and i.tem_resultado
       and (i.predicted_category in ('viatura', 'arma_nao_letal') or i.descricao ~* :taser)
       and exists (select 1 from itens_resultados r
                    where r.compra_key = i.compra_key and r.numero_item = i.numero_item
                      and r.is_valid)
     group by 1, 2
    """
)

console = Console()

# Recorte do export: o item so entra quando o classificador local e o catalogo concordam.
# As compras da fatia trazem tambem os outros itens de interesse delas (fardamento,
# computador), e o classificador marca como viatura muito seguro, peca e locacao
# (3.828 seguros entre os precos casados, medido em 2026-11-29).
TASER_PY = re.compile(TASER.replace(r"\y", r"\b"), re.IGNORECASE)
GRUPOS_VIATURA = {"VEICULOS"}
GRUPOS_NAO_LETAL = {"ARMAMENTO", "MUNICOES E EXPLOSIVOS"}
CLASSES_NAO_LETAL = {"TONFA", "BASTAO ANTITUMULTO", "APARELHO CHOQUE ELETRICO"}


def no_recorte(categoria: str | None, descricao: str, tipo: str, grupo: str, classe: str) -> bool:
    if tipo != "material":
        return False
    if categoria == "viatura":
        return grupo in GRUPOS_VIATURA
    if categoria == "arma_nao_letal" or TASER_PY.search(descricao):
        return grupo in GRUPOS_NAO_LETAL or classe in CLASSES_NAO_LETAL
    return False


def carregar_fatia(session, limiar: float) -> tuple[list[str], Counter, Counter]:
    """(compras da fatia, itens por grupo, compras por grupo)."""
    itens: Counter = Counter()
    compras: Counter = Counter()
    keys: set[str] = set()
    for key, grupo, n in session.execute(FATIA_SQL, {"limiar": limiar, "taser": TASER}):
        keys.add(key)
        itens[grupo] += n
        compras[grupo] += 1
    return sorted(keys), itens, compras


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("acao", choices=["medir", "baixar", "casar", "casar-modelo", "casar-reaplicar", "catalogo", "catalogo-openrouter", "catalogo-openrouter-lote", "exportar"],
    )
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    factory = build_session_factory(build_engine(settings))
    with factory() as session:
        repo = DetailRepository(session)
        limiar = repo.interest_threshold(settings.item_interest_threshold)
        keys, itens, compras = carregar_fatia(session, limiar)
        console.print(f"Limiar {limiar}. Fatia: {len(keys)} compras.")
        for grupo in sorted(itens):
            console.print(f"  {grupo}: {itens[grupo]} itens em {compras[grupo]} compras")
        files = repo.files_to_read(limiar, compra_keys=keys)
        por_estado = Counter(f"{f.documento_tipo}:{f.download_status or 'pendente'}" for f in files)
        console.print(f"Arquivos a ler: {len(files)} {dict(sorted(por_estado.items()))}")

    if args.acao == "baixar":
        stats = FileDownloader(settings, console).run(limiar, limit=args.limit, compra_keys=keys)
        render_download_summary(console, stats)
    if args.acao == "casar":
        render_match_summary(console, ItemMatcher(settings, console).run(limiar, compra_keys=keys))
    if args.acao == "casar-modelo":
        stats = ModelMatcher(settings, console).run(limiar, compra_keys=keys, limit=args.limit)
        render_model_match_summary(console, stats)
    if args.acao == "catalogo":
        stats = CatalogClassifier(settings, console).run(limiar, compra_keys=keys, limit=args.limit)
        render_catalog_summary(console, stats)
    if args.acao.startswith("catalogo-openrouter"):
        stage = OpenRouterCatalogClassifier(settings, console, batch=args.acao.endswith("-lote"))
        render_catalog_summary(console, stage.run(limiar, compra_keys=keys, limit=args.limit))
    if args.acao == "exportar":
        with factory() as session:
            stats = export(
                DetailRepository(session),
                Path(settings.export_dir),
                keys,
                name="itens_plaseg_viatura_nao_letal_v2",
                keep=no_recorte,
            )
        render_export_summary(console, stats)
    if args.acao == "casar-reaplicar":
        render_model_match_summary(console, ModelMatcher(settings, console).reapply(limiar, compra_keys=keys))


if __name__ == "__main__":
    main()
