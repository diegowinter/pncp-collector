"""Interface de linha de comando do coletor."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from typing import Annotated

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

from pathlib import Path

from .catalog import CatalogClassifier, CatalogLoader, render_catalog_summary
from . import categories, migrations
from .config import settings
from .db import (
    DetailRepository,
    build_engine,
    build_session_factory,
    create_schema,
    drop_schema,
    sync_categories,
)
from .detail import STEPS, Detailer, render_detail_summary
from .detail_rules import parse_interest_threshold
from .files import (
    FileDownloader,
    ItemExtractor,
    render_download_summary,
    render_batch_submit_summary,
    render_extraction_summary,
)
from .gemini import GeminiError
from .item_classifier import ItemClassifier, render_predict_summary, render_scope_summary, render_train_summary
from .item_labeling import SLICES, ItemLabeler, render_label_summary
from .matching import ItemMatcher, ModelMatcher, render_match_summary, render_model_match_summary
from .models import LabelStatus, TriageStatus
from .pipeline import Collector, render_summary
from .plaseg_export import export as export_plaseg, render_export_summary, write_export
from .triage import Triager, render_triage_summary

REFERENCE_HELP = (
    "Data de referencia (yyyy-MM-dd). Padrao: retoma a ultima varredura incompleta; "
    "se nao houver, hoje."
)

app = typer.Typer(
    help="Pesquisa de precos a partir de atas e contratos do PNCP. O caminho principal e "
    "`atualizar` (roda as etapas), `status` (o funil), `medir` (as metas) e `exportar` (os "
    "arquivos). Os comandos de antes do pipeline (atas, contratos, detalhar, prever-itens, "
    "extrair-itens, casar-itens...) continuam funcionando, fora desta lista.",
    no_args_is_help=True,
)
console = Console()


def _reference(reference: str | None, collector: Collector, datasets: list[str]) -> date:
    if reference:
        return date.fromisoformat(reference)
    pending = collector.pending_reference(datasets)
    if pending is not None:
        console.print(
            f"[yellow]Varredura incompleta com referencia {pending}: retomando. "
            "Use --reference para comecar outra.[/yellow]"
        )
        return pending
    return date.today()


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(message)s",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


@app.command("init-db")
def init_db() -> None:
    """Cria as tabelas que faltam, aplica as migracoes pendentes de `migrations/` e
    alinha a tabela `categories` com os arquivos de `categories/`. Pode rodar sempre."""
    _init_database(build_engine(settings))
    console.print("[green]Schema criado.[/green]")


@app.command("reset-db", hidden=True)
def reset_db(
    yes: Annotated[bool, typer.Option("--yes", help="Confirma a exclusao.")] = False,
) -> None:
    """Remove e recria as tabelas. Destrutivo."""
    if not yes:
        console.print("[red]Use --yes para confirmar: isso apaga todos os dados.[/red]")
        raise typer.Exit(code=1)
    engine = build_engine(settings)
    drop_schema(engine)
    _init_database(engine)
    console.print("[green]Schema recriado.[/green]")


def _init_database(engine) -> None:
    try:
        todo = migrations.init_database(engine)
    except migrations.MigrationError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"Migracoes: {migrations.describe(todo)}.")
    hashes = {
        name: category.config_hash
        for name, category in categories.load().items()
        if name != categories.OUTROS
    }
    with build_session_factory(engine)() as session:
        report = sync_categories(session, hashes)
        session.commit()
    if report["created"]:
        console.print(f"Categorias novas (rascunho): {', '.join(report['created'])}.")
    if report["changed"]:
        console.print(f"Categorias com arquivo alterado: {', '.join(report['changed'])}.")
    if report["orphans"]:
        console.print(
            f"[yellow]Categorias no banco sem arquivo em categories/: {', '.join(report['orphans'])}.[/yellow]"
        )


@app.command(hidden=True)
def atas(
    reference: Annotated[
        str | None,
        typer.Option("--reference", help=REFERENCE_HELP),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Coleta atas de registro de precos (janela por vigencia)."""
    _setup_logging(verbose)
    collector = Collector(settings, console)
    today = _reference(reference, collector, ["atas"])
    render_summary(console, "atas", collector.collect_atas(today))


@app.command(hidden=True)
def contratos(
    reference: Annotated[
        str | None,
        typer.Option("--reference", help=REFERENCE_HELP),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Coleta contratos (janela por publicacao)."""
    _setup_logging(verbose)
    collector = Collector(settings, console)
    today = _reference(reference, collector, ["contratos"])
    render_summary(console, "contratos", collector.collect_contratos(today))


@app.command(hidden=True)
def detalhar(
    tipo: Annotated[
        str, typer.Option("--tipo", help="ata, contrato ou all.")
    ] = "all",
    status: Annotated[
        str | None,
        typer.Option(
            "--status",
            help="Lista de detail_status a revisitar (ex.: pendente,erro). "
            "Padrao: pendente, erro e sem_homologado.",
        ),
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de documentos/compras por passo.")
    ] = None,
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Revisita tambem documentos ok e refaz resultados.")
    ] = False,
    revisit_sem_arquivo: Annotated[
        bool, typer.Option("--revisit-sem-arquivo", help="Revisita documentos sem_arquivo.")
    ] = False,
    only_step: Annotated[
        str | None,
        typer.Option("--only-step", help="Executa so os passos indicados (ex.: A, BC, D)."),
    ] = None,
    triagem: Annotated[
        str | None,
        typer.Option(
            "--triagem",
            help="So capas cuja compra esta nesses triage_status (ex.: potencial ou "
            "potencial,indefinido). Padrao: todas, como antes da fase 3.",
        ),
    ] = None,
    todos_os_itens: Annotated[
        bool,
        typer.Option(
            "--todos-os-itens",
            help="Desliga o filtro do classificador: passo C para todo item homologado de "
            "compra com documento pendente (milhoes de chamadas). Padrao: so itens com "
            "predicted_interest >= limiar guardado no banco (comando `limiar`), e passo A "
            "so nas capas de compras com preco valido nesses itens (ordem C, A, B, D).",
        ),
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 2: arquivos, itens e resultados das capas ja persistidas."""
    _setup_logging(verbose)
    if tipo not in ("ata", "contrato", "all"):
        console.print("[red]--tipo deve ser ata, contrato ou all.[/red]")
        raise typer.Exit(code=2)
    steps = (only_step or STEPS).upper()
    if any(step not in STEPS for step in steps):
        console.print(f"[red]--only-step aceita so letras de {STEPS}.[/red]")
        raise typer.Exit(code=2)
    statuses = [part.strip() for part in status.split(",") if part.strip()] if status else None
    triage_statuses = _parse_triage_statuses(triagem)
    detailer = Detailer(settings, console)
    stats = detailer.run(
        tipo=tipo,
        statuses=statuses,
        limit=limit,
        refresh=refresh,
        revisit_sem_arquivo=revisit_sem_arquivo,
        steps=steps,
        triage_statuses=triage_statuses,
        min_interest=None if todos_os_itens else _interest_threshold(),
    )
    render_detail_summary(console, stats)


@contextmanager
def _repository() -> Iterator[DetailRepository]:
    """Sessao com o esquema garantido (cria tabela nova, como `settings`)."""
    engine = build_engine(settings)
    create_schema(engine)
    with build_session_factory(engine)() as session:
        yield DetailRepository(session)


def _interest_threshold() -> float:
    """Limiar de interesse em vigor: o do banco; o do `.env` so semeia a primeira vez."""
    with _repository() as repo:
        return repo.interest_threshold(settings.item_interest_threshold)


def _render_interest(title: str, counts: dict[str, int]) -> None:
    table = Table(title=title)
    table.add_column("Itens de interesse")
    table.add_column("Quantidade", justify="right")
    table.add_row("resultado ja buscado", str(counts["items_fetched"]))
    table.add_row("a buscar", str(counts["items_pending"]))
    table.add_row("    em compras", str(counts["compras_pending"]))
    console.print(table)


@app.command(hidden=True)
def limiar(
    valor: Annotated[
        str | None,
        typer.Argument(help="Novo limiar, entre 0 e 1 (ex.: 0.4). Sem valor, so mostra o atual."),
    ] = None,
) -> None:
    """Mostra ou muda o limiar de interesse do passo C, guardado no banco.

    O item entra no passo C quando `predicted_interest` (soma das chances das
    categorias de interesse) e maior ou igual ao limiar. Baixar o limiar so
    acrescenta itens a buscar; subir nao apaga resultado ja gravado.
    """
    with _repository() as repo:
        current = repo.interest_threshold(settings.item_interest_threshold)
        if valor is None:
            row = repo.interest_threshold_row()
            console.print(
                f"Limiar de interesse: [bold]{current:g}[/bold] "
                f"(no banco desde {row.updated_at:%Y-%m-%d %H:%M})"
            )
            _render_interest(f"Passo C com limiar {current:g}", repo.count_interest_results(current))
            return
        try:
            new = parse_interest_threshold(valor)
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=2) from None
        before = repo.count_interest_results(current)
        repo.set_interest_threshold(new)
        after = repo.count_interest_results(new)
        console.print(f"Limiar de interesse: {current:g} -> [bold]{new:g}[/bold]")
        _render_interest(f"Antes (limiar {current:g})", before)
        _render_interest(f"Depois (limiar {new:g})", after)


TRIAGE_STATUSES = {
    TriageStatus.PENDENTE,
    TriageStatus.POTENCIAL,
    TriageStatus.FORA_POR_ORA,
    TriageStatus.INDEFINIDO,
    TriageStatus.ERRO,
}


def _parse_triage_statuses(value: str | None) -> list[str] | None:
    if not value:
        return None
    parts = [part.strip() for part in value.split(",") if part.strip()]
    invalid = [part for part in parts if part not in TRIAGE_STATUSES]
    if invalid:
        console.print(
            f"[red]triage_status invalido: {', '.join(invalid)}. "
            f"Use {', '.join(sorted(TRIAGE_STATUSES))}.[/red]"
        )
        raise typer.Exit(code=2)
    return parts


@app.command(hidden=True)
def triar(
    status: Annotated[
        str | None,
        typer.Option(
            "--status",
            help="triage_status a (re)triar, separados por virgula. Padrao: pendente,erro. "
            "Use fora_por_ora,indefinido,potencial para reclassificar com outro modelo.",
        ),
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de compras nesta execucao.")
    ] = None,
    no_seed: Annotated[
        bool, typer.Option("--no-seed", help="Nao cria compras a partir das capas antes.")
    ] = False,
    only_seed: Annotated[
        bool, typer.Option("--only-seed", help="So cria as compras; nao chama o modelo.")
    ] = False,
    origem: Annotated[
        str | None,
        typer.Option(
            "--origem",
            help="So compras cujo objeto veio desse tipo de capa: ata ou contrato. "
            "Padrao: todas. Comece por `ata`: e a fonte principal e custa ~1/3.",
        ),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 3: triagem das compras pelo objeto da capa (modelo de decisoes)."""
    _setup_logging(verbose)
    if origem not in (None, "ata", "contrato"):
        console.print("[red]--origem deve ser ata ou contrato.[/red]")
        raise typer.Exit(code=2)
    if not only_seed and not settings.openrouter_api_key:
        console.print("[red]Defina PNCP_OPENROUTER_API_KEY (.env) para chamar o modelo.[/red]")
        raise typer.Exit(code=2)
    statuses = _parse_triage_statuses(status)
    triager = Triager(settings, console)
    stats = triager.run(
        statuses=statuses, limit=limit, seed=not no_seed, triage=not only_seed, source=origem
    )
    render_triage_summary(console, stats, settings)


@app.command("triar-itens", hidden=True)
def triar_itens(
    status: Annotated[
        str | None,
        typer.Option(
            "--status",
            help="label_status a (re)rotular, separados por virgula. Padrao: pendente,erro.",
        ),
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de descricoes nesta execucao.")
    ] = None,
    fatia: Annotated[
        str | None,
        typer.Option("--fatia", help="So uma fatia da amostra: peneira, reserva, aleatorio ou ativo."),
    ] = None,
    sample_reserva: Annotated[
        int, typer.Option("--sample-reserva", help="Tamanho alvo da fatia reserva.")
    ] = 10_000,
    sample_aleatorio: Annotated[
        int, typer.Option("--sample-aleatorio", help="Tamanho alvo da fatia aleatorio.")
    ] = 40_000,
    no_seed: Annotated[
        bool, typer.Option("--no-seed", help="Nao semeia item_labels a partir de itens antes.")
    ] = False,
    only_seed: Annotated[
        bool, typer.Option("--only-seed", help="So semeia; nao chama o modelo.")
    ] = False,
    padrao: Annotated[
        str | None,
        typer.Option(
            "--padrao",
            help="Rotulagem direcionada: regex (sintaxe do Postgres) das descricoes a rotular. "
            "As que batem e ainda nao estao em item_labels entram na fatia ativo; as que ja "
            "tinham rotulo sao rotuladas de novo. Nao semeia a peneira inteira. Use ao criar "
            "categoria ou ao mudar um criterio.",
        ),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 4: rotula descricoes distintas de item (modelo de decisoes) para o treino.

    Semeia `item_labels` com a peneira inteira mais as fatias reserva e aleatorio, e
    pede ao modelo a categoria de cada descricao pendente. Teto de gasto:
    PNCP_TRIAGE_MAX_COST_USD. Com --padrao, so a vizinhanca indicada.
    """
    _setup_logging(verbose)
    if fatia is not None and fatia not in SLICES:
        console.print(f"[red]--fatia deve ser uma de {', '.join(SLICES)}.[/red]")
        raise typer.Exit(code=2)
    if not only_seed and not settings.openrouter_api_key:
        console.print("[red]Defina PNCP_OPENROUTER_API_KEY (.env) para chamar o modelo.[/red]")
        raise typer.Exit(code=2)
    statuses = None
    if status:
        statuses = [s.strip() for s in status.split(",") if s.strip()]
        known = {LabelStatus.PENDENTE, LabelStatus.OK, LabelStatus.ERRO}
        bad = [s for s in statuses if s not in known]
        if bad:
            console.print(f"[red]label_status desconhecido: {', '.join(bad)}.[/red]")
            raise typer.Exit(code=2)
    labeler = ItemLabeler(settings, console)
    stats = labeler.run(
        statuses=statuses,
        limit=limit,
        seed=not no_seed,
        label=not only_seed,
        sample_slice=fatia,
        sample_reserva=sample_reserva,
        sample_aleatorio=sample_aleatorio,
        pattern=padrao,
    )
    render_label_summary(console, stats)


@app.command("treinar-itens", hidden=True)
def treinar_itens(
    class_weight: Annotated[
        str | None,
        typer.Option(
            "--class-weight",
            help="balanced (favorece recall, padrao) ou none (favorece precisao). "
            "Padrao: PNCP_ITEM_CLASS_WEIGHT.",
        ),
    ] = None,
    holdout: Annotated[
        float, typer.Option("--holdout", help="Fracao separada para medir (padrao 0,1).")
    ] = 0.1,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 5: treina o classificador local de itens com os rotulos de item_labels.

    Exclui o gabarito humano (PNCP_ITEM_VALIDATION_CSV), mede no holdout e no gabarito e
    salva o modelo em PNCP_MODELS_DIR (fora do git). So banco e disco.
    """
    _setup_logging(verbose)
    if class_weight not in (None, "balanced", "none"):
        console.print("[red]--class-weight deve ser balanced ou none.[/red]")
        raise typer.Exit(code=2)
    stats = ItemClassifier(settings, console).train(holdout=holdout, class_weight=class_weight)
    render_train_summary(console, stats)


@app.command("treinar-escopo", hidden=True)
def treinar_escopo(
    limite: Annotated[
        float | None,
        typer.Option(
            "--limite",
            help="Quanto das compras de verdade o escopo pode derrubar na validacao (ex.: 0.015). "
            "Padrao: PNCP_SCOPE_MAX_FALSE_DROP.",
        ),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 3 do plano: treina o modelo de escopo (compra, locacao, servico, seguro, peca,
    usado) com os rotulos de `scope_labels`, mede no conjunto de teste gravado la e salva
    em PNCP_MODELS_DIR. So banco e disco.

    Depois do treino todo item fica sem previsao atual: o proximo `atualizar` (etapa
    `classificar`) refaz o banco inteiro, cerca de 1 hora.
    """
    _setup_logging(verbose)
    stats = ItemClassifier(settings, console).train_scope(max_false_drop=limite)
    render_scope_summary(console, stats)


@app.command("prever-itens", hidden=True)
def prever_itens(
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Refaz tambem itens ja previstos por este modelo.")
    ] = False,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de compras nesta execucao.")
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 5: grava em `itens` a categoria prevista, a confianca e o interesse de cada item.

    Retomavel: sem --refresh, so itens ainda sem previsao do modelo atual.
    """
    _setup_logging(verbose)
    classifier = ItemClassifier(settings, console)
    try:
        summary = classifier.predict(refresh=refresh, limit=limit)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc
    render_predict_summary(console, summary)


def _check_tipo(tipo: str | None) -> None:
    if tipo not in (None, "ata", "contrato"):
        console.print("[red]--tipo deve ser ata ou contrato.[/red]")
        raise typer.Exit(code=2)


@app.command("baixar-arquivos", hidden=True)
def baixar_arquivos(
    tipo: Annotated[
        str | None, typer.Option("--tipo", help="So ata ou so contrato. Padrao: os dois.")
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de arquivos nesta execucao.")
    ] = None,
    amostra: Annotated[
        bool,
        typer.Option(
            "--amostra",
            help="Com --limit: pega os arquivos em ordem pseudoaleatoria estavel, em vez "
            "da ordem do banco (piloto e previsao de custo).",
        ),
    ] = False,
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Baixa de novo o que ja foi baixado.")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 6: baixa os arquivos das atas e contratos do recorte de interesse.

    So os tipos da cascata de `file_rules` (ata: a ata, senao "Outros Documentos";
    contrato: o contrato, senao a nota de empenho, senao "Outros Documentos"). Grava
    em PNCP_FILES_DIR/<storage_key>; o banco guarda a chave relativa. Retomavel.
    """
    _setup_logging(verbose)
    _check_tipo(tipo)
    stats = FileDownloader(settings, console).run(
        _interest_threshold(), tipo=tipo, limit=limit, refresh=refresh, sample=amostra
    )
    render_download_summary(console, stats)


@app.command("extrair-itens", hidden=True)
def extrair_itens(
    tipo: Annotated[
        str | None, typer.Option("--tipo", help="So ata ou so contrato. Padrao: os dois.")
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximo de arquivos nesta execucao.")
    ] = None,
    amostra: Annotated[
        bool,
        typer.Option("--amostra", help="Com --limit: ordem pseudoaleatoria estavel (piloto)."),
    ] = False,
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Extrai de novo o que ja foi extraido (paga de novo).")
    ] = False,
    max_cost: Annotated[
        float | None,
        typer.Option("--max-cost", help="Teto de gasto desta execucao, em dolares (so chamada avulsa)."),
    ] = None,
    lote: Annotated[
        bool,
        typer.Option(
            "--lote",
            help="Envia em lote (metade do preco; o Google responde em ate 24 h). "
            "Nao grava itens: depois rode --coletar.",
        ),
    ] = False,
    coletar: Annotated[
        bool,
        typer.Option(
            "--coletar",
            help="Acompanha os lotes ja enviados: pergunta de tempos em tempos e grava os "
            "itens de cada lote que volta, ate o ultimo. Ctrl+C interrompe sem perder nada.",
        ),
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 6: manda cada PDF baixado ao Gemini e grava a lista de itens.

    Usa PNCP_GEMINI_API_KEY e PNCP_GEMINI_MODEL. Custa dinheiro: comece com
    `--limit 20 --amostra` para medir tokens e custo por arquivo. Retomavel.

    Sem opcao, chama o Gemini arquivo a arquivo e grava na hora. Com --lote, envia e
    marca os arquivos como enviados; --coletar fica acompanhando e grava cada lote
    assim que ele volta (intervalo em PNCP_EXTRACTION_BATCH_POLL_SECONDS).
    """
    _setup_logging(verbose)
    _check_tipo(tipo)
    if not settings.gemini_api_key:
        console.print("[red]PNCP_GEMINI_API_KEY nao configurada no .env.[/red]")
        raise typer.Exit(code=2)
    if lote and coletar:
        console.print("[red]Use --lote ou --coletar, um de cada vez.[/red]")
        raise typer.Exit(code=2)
    if (lote or coletar) and max_cost is not None:
        console.print("[red]--max-cost so vale na chamada avulsa; no lote use --limit.[/red]")
        raise typer.Exit(code=2)
    if coletar:
        extractor = ItemExtractor(settings, console)
        try:
            stats = extractor.watch_batches()
        except KeyboardInterrupt:
            console.print("[yellow]Interrompido. O que ja voltou esta gravado; rode --coletar de novo para seguir.[/yellow]")
            raise typer.Exit(code=130) from None
        render_extraction_summary(console, stats)
        return
    if lote:
        try:
            sent = ItemExtractor(settings, console).submit_batches(
                tipo=tipo, limit=limit, refresh=refresh, sample=amostra
            )
        except GeminiError as exc:
            console.print(f"[red]Envio interrompido pelo Gemini: {exc}[/red]")
            console.print(
                "Os lotes ja enviados estao gravados. Resolvido o motivo, rode --lote de novo: "
                "ele continua do que falta."
            )
            raise typer.Exit(code=1) from None
        render_batch_submit_summary(console, sent)
        return
    config = settings
    if max_cost is not None:
        config = settings.model_copy(update={"extraction_max_cost_usd": max_cost})
    stats = ItemExtractor(config, console).run(
        tipo=tipo, limit=limit, refresh=refresh, sample=amostra
    )
    render_extraction_summary(console, stats)


@app.command("casar-itens", hidden=True)
def casar_itens(
    modelo: Annotated[
        bool,
        typer.Option(
            "--modelo",
            help="Manda ao Gemini, em lote, os precos que as regras nao fecharam, espera a "
            "resposta e grava. Interrompido, e so rodar de novo.",
        ),
    ] = False,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Com --modelo: maximo de compras enviadas (piloto).")
    ] = None,
    reaplicar: Annotated[
        bool,
        typer.Option(
            "--reaplicar",
            help="Le de novo as respostas do modelo ja guardadas, sem custo (quando a conferencia muda).",
        ),
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 7: liga cada preco homologado de interesse ao documento em que ele esta.

    Sem opcao, so regras, sem modelo e sem custo (`match_rules`): fornecedor, preco,
    numero do item, quantidade, lote e, nos contratos, o valor global da capa. Grava em
    `item_matches` e `item_match_status`. Pode ser rodado de novo a qualquer momento.
    Com --modelo, a etapa seguinte: so texto (sem PDF), em lote (`match_prompt`).
    """
    _setup_logging(verbose)
    if reaplicar:
        render_model_match_summary(console, ModelMatcher(settings, console).reapply(_interest_threshold()))
        return
    if modelo:
        try:
            stats = ModelMatcher(settings, console).run(_interest_threshold(), limit=limit)
        except GeminiError as exc:
            console.print(f"[red]Interrompido pelo Gemini: {exc}[/red]")
            raise typer.Exit(code=1) from None
        except KeyboardInterrupt:
            console.print("[yellow]Interrompido. O que ja voltou esta gravado; rode de novo para seguir.[/yellow]")
            raise typer.Exit(code=130) from None
        render_model_match_summary(console, stats)
        return
    render_match_summary(console, ItemMatcher(settings, console).run(_interest_threshold()))


@app.command("carregar-catalogo", hidden=True)
def carregar_catalogo(
    materiais: Annotated[Path, typer.Option("--materiais", help="Parquet do CATMAT (itens de material).")],
    servicos: Annotated[Path, typer.Option("--servicos", help="Parquet do CATSER (servicos).")],
) -> None:
    """Fase 8: grava no banco os itens ativos e as classes do catalogo federal. Sem custo."""
    counts = CatalogLoader(settings, console).run(materiais, servicos)
    console.print(f"Catalogo no banco: {counts['items']:,} itens em {counts['classes']:,} classes.")


@app.command("classificar-catalogo", hidden=True)
def classificar_catalogo(
    limit: Annotated[
        int | None, typer.Option("--limit", help="Poe na fila so N descricoes novas (piloto).")
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Fase 8: classifica as descricoes dos itens de interesse no CATMAT/CATSER.

    Grava a classe (PDM do CATMAT, classe do CATSER) e, quando existe um compativel, o
    item do catalogo, em `item_catalog_matches`. Vetores do Gemini para achar candidatos
    e Gemini em lote para escolher. Um comando so, retomavel: interrompido, rode de novo.
    """
    _setup_logging(verbose)
    try:
        stats = CatalogClassifier(settings, console).run(_interest_threshold(), limit=limit)
    except GeminiError as exc:
        console.print(f"[red]Interrompido pelo Gemini: {exc}[/red]")
        raise typer.Exit(code=1) from None
    except KeyboardInterrupt:
        console.print("[yellow]Interrompido. O que ja voltou esta gravado; rode de novo para seguir.[/yellow]")
        raise typer.Exit(code=130) from None
    render_catalog_summary(console, stats)


@app.command("exportar-plaseg", hidden=True)
def exportar_plaseg(
    saida: Annotated[
        Path | None, typer.Option("--saida", help="Pasta dos arquivos. Padrao: PNCP_EXPORT_DIR (data/export).")
    ] = None,
) -> None:
    """Grava em arquivo (XLSX e CSV), no formato PLASEG, os precos casados e classificados.

    Uma linha por preco homologado que a fase 7 casou com ata ou contrato e que a fase 8
    pos numa classe do catalogo. Nao grava nada no banco e nao tem custo (`plaseg_export`).
    """
    with _repository() as repo:
        stats = export_plaseg(repo, saida or Path(settings.export_dir))
    render_export_summary(console, stats)


@app.command("status-detalhe", hidden=True)
def status_detalhe() -> None:
    """O status de antes do pipeline: documentos por detail_status, compras por
    items/results_status, arquivos e triagem."""
    with _repository() as repo:
        documents = repo.count_documents_by_status()
        compras = repo.count_compras_by_status()
        triage = repo.count_compras_by_triage()
        threshold = repo.interest_threshold(settings.item_interest_threshold)
        interest = repo.count_interest_results(threshold)
        files = repo.count_files(threshold)

    table = Table(title="Documentos por detail_status")
    table.add_column("Status")
    table.add_column("Atas", justify="right")
    table.add_column("Contratos", justify="right")
    for key in sorted(set(documents.get("ata", {})) | set(documents.get("contrato", {}))):
        table.add_row(
            key,
            str(documents.get("ata", {}).get(key, 0)),
            str(documents.get("contrato", {}).get(key, 0)),
        )
    console.print(table)

    table = Table(title="Compras")
    table.add_column("Status")
    table.add_column("items_status", justify="right")
    table.add_column("results_status", justify="right")
    for key in sorted(set(compras["items"]) | set(compras["results"])):
        table.add_row(key, str(compras["items"].get(key, 0)), str(compras["results"].get(key, 0)))
    console.print(table)

    _render_interest(
        f"Passo C filtrado (interesse >= {threshold:g}, homologado com resultado)", interest
    )

    table = Table(title="Arquivos a ler (fase 6)")
    table.add_column("Tipo:estado")
    table.add_column("Download", justify="right")
    table.add_column("Extracao", justify="right")
    for key in sorted(set(files["download"]) | set(files["extraction"])):
        table.add_row(
            key, str(files["download"].get(key, 0)), str(files["extraction"].get(key, 0))
        )
    console.print(table)

    table = Table(title="Compras por triage_status (fase 3)")
    table.add_column("Status")
    table.add_column("Compras", justify="right")
    for key in sorted(triage):
        table.add_row(key, str(triage[key]))
    console.print(table)


@app.command(hidden=True)
def all(
    reference: Annotated[
        str | None,
        typer.Option("--reference", help=REFERENCE_HELP),
    ] = None,
    skip_detail: Annotated[
        bool, typer.Option("--skip-detail", help="So a fase 1 (atas e contratos).")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Coleta atas, depois contratos (a ordem importa para o dedup) e detalha.

    Nao tria: a fase 3 e `triar`, e o `detalhar` recortado e `detalhar --triagem potencial`.
    """
    _setup_logging(verbose)
    collector = Collector(settings, console)
    today = _reference(reference, collector, ["atas", "contratos"])
    render_summary(console, "atas", collector.collect_atas(today))
    render_summary(console, "contratos", collector.collect_contratos(today))
    if not skip_detail:
        render_detail_summary(console, Detailer(settings, console).run())


# --- pipeline (plano, fase 1): atualizar, status, medir, exportar ----------------------


def _stage_context():
    from .stages import StageContext

    return StageContext(config=settings, console=console)


def _count(value: int) -> str:
    """1234567 -> "1.234.567"."""
    return f"{value:,}".replace(",", ".")


def _percent(value: float | None) -> str:
    return "a conferir" if value is None else f"{value:.1f}%".replace(".", ",")


@app.command()
def atualizar(
    ate: Annotated[
        str | None, typer.Option("--ate", help="Roda da primeira etapa ate esta (ex.: precos).")
    ] = None,
    so: Annotated[str | None, typer.Option("--so", help="Roda so esta etapa (ex.: publicar).")] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Roda as etapas do pipeline, em ordem, fazendo so o que falta.

    capas, itens, classificar, precos (tudo; sem custo) e pdfs, casar, codificar,
    publicar (so categorias ativas). As etapas pagas respeitam o teto de gasto guardado no
    banco (settings: budget_usd_day e budget_usd_month; 0 = nao gasta) e nunca ficam
    esperando lote: enviam, e a rodada seguinte coleta. Interrompido, e so rodar de novo.
    """
    from .stages import STAGE_NAMES, build_budget, build_scope, run_pipeline

    _setup_logging(verbose)
    for name in (ate, so):
        if name is not None and name not in STAGE_NAMES:
            console.print(f"[red]Etapa desconhecida: {name}. Use uma de: {', '.join(STAGE_NAMES)}.[/red]")
            raise typer.Exit(code=2)
    if ate and so:
        console.print("[red]Use --ate ou --so, um de cada vez.[/red]")
        raise typer.Exit(code=2)
    context = _stage_context()
    scope = build_scope(context)
    budget = build_budget(context)
    console.print(
        f"Categorias ativas: {', '.join(scope.categories) or 'nenhuma'}. "
        f"Teto de gasto: US$ {budget.day_limit:g} por dia, US$ {budget.month_limit:g} por mes "
        f"(gasto: US$ {budget.spent_day:.2f} hoje, US$ {budget.spent_month:.2f} no mes)."
    )

    def show(outcome) -> None:
        result = outcome.result
        if result is None:
            console.print(f"  {outcome.name}: nada a fazer")
            return
        parts = [f"faltava {_count(outcome.pending)}", f"feito {_count(result.processed)}"]
        if result.waiting:
            parts.append(f"esperando lote {_count(result.waiting)}")
        if result.failed:
            parts.append(f"falhou {_count(result.failed)}")
        if result.cost_usd:
            parts.append(f"US$ {result.cost_usd:.2f}")
        if result.stopped:
            parts.append(f"parou: {result.stopped}")
        console.print(f"  {outcome.name}: " + ", ".join(parts))
        not_sent = result.details.get("not_sent")
        if not_sent:
            what, count = next((k, v) for k, v in not_sent.items() if k != "estimated_usd")
            what = {"files": "arquivos", "descriptions": "descricoes"}.get(what, what)
            console.print(
                f"    [yellow]nao enviado por falta de teto: {_count(count)} ({what}), "
                f"cerca de US$ {not_sent['estimated_usd']:.2f}[/yellow]"
            )

    try:
        run_pipeline(context, only=so, until=ate, scope=scope, budget=budget, on_stage=show)
    except GeminiError as exc:
        console.print(f"[red]Interrompido pelo Gemini: {exc}[/red]")
        console.print("O que ja foi gravado esta no banco; rode de novo para continuar.")
        raise typer.Exit(code=1) from None
    except KeyboardInterrupt:
        console.print("[yellow]Interrompido. O que ja foi gravado esta no banco; rode de novo para continuar.[/yellow]")
        raise typer.Exit(code=130) from None


@app.command()
def status() -> None:
    """O funil: o que falta em cada etapa, a ultima rodada de cada uma, onde esta cada
    preco das categorias ativas (com o motivo quando parou) e o gasto do mes."""
    from .stages import STAGES, build_budget, build_scope

    context = _stage_context()
    scope = build_scope(context)
    budget = build_budget(context)
    with context.repository_factory() as repo:
        runs = repo.last_stage_runs()
        funnel = repo.price_funnel()

    table = Table(title="Etapas")
    for column, justify in (("Etapa", "left"), ("Falta", "right"), ("Ultima rodada", "left"), ("Feito", "right"), ("Esperando", "right"), ("US$", "right"), ("Parou", "left")):
        table.add_column(column, justify=justify)
    for stage_class in STAGES:
        stage = stage_class(context)
        run = runs.get(stage.name)
        stats = (run.stats or {}) if run is not None else {}
        table.add_row(
            stage.name,
            f"{_count(stage.pending(scope))}",
            f"{run.started_at.astimezone():%d/%m %H:%M}" if run is not None else "-",
            f"{_count(stats.get('processed', 0))}" if run is not None else "-",
            f"{_count(stats.get('waiting', 0))}" if run is not None else "-",
            f"{stats.get('cost_usd', 0):.2f}" if run is not None else "-",
            stats.get("stopped") or "",
        )
    console.print(table)

    table = Table(title=f"Precos das categorias ativas ({', '.join(scope.categories)})")
    for column, justify in (("Categoria", "left"), ("Etapa", "left"), ("Situacao", "left"), ("Motivo", "left"), ("Precos", "right")):
        table.add_column(column, justify=justify)
    totals: dict[str, int] = {}
    for category, stage_name, state, reason, count in funnel:
        table.add_row(category, stage_name, state, reason or "", f"{_count(count)}")
        totals[state] = totals.get(state, 0) + count
    console.print(table)
    _render_categories(context)
    if funnel:
        console.print("Total: " + ", ".join(f"{state} {_count(count)}" for state, count in sorted(totals.items())))
    else:
        console.print("[yellow]Nenhum preco com estado ainda: rode `atualizar`.[/yellow]")
    console.print(
        f"Gasto das etapas: US$ {budget.spent_day:.2f} hoje e US$ {budget.spent_month:.2f} no mes "
        f"(teto: US$ {budget.day_limit:g} por dia, US$ {budget.month_limit:g} por mes)."
    )


def _render_categories(context) -> None:
    """Em que passo do comando `categoria` cada categoria esta (fase 7 do plano)."""
    from . import category_rules

    with context.repository_factory() as repo:
        rows = repo.category_rows()
    table = Table(title="Categorias")
    for column in ("Categoria", "Estado", "Proximo passo", "Piloto"):
        table.add_column(column)
    for row in rows:
        progress = row.progress or {}
        pilot = progress.get("piloto") or {}
        if pilot.get("closed_at"):
            note = f"fechado: {pilot.get('published', 0)} linhas em {len(pilot.get('compra_keys') or ())} compras, US$ {float(pilot.get('cost_usd') or 0):.2f}"
            if pilot.get("verdicts"):
                note += f"; {pilot['verdicts']} conferidas, {100 * float(pilot.get('essential') or 0):.0f}% certas"
        elif pilot.get("compra_keys"):
            note = f"andando: {len(pilot['compra_keys'])} compras, US$ {float(pilot.get('cost_usd') or 0):.2f}"
        else:
            note = ""
        table.add_row(row.name, row.status, category_rules.next_step(row.status, progress) or "-", note)
    console.print(table)


@app.command()
def categoria(
    nome: Annotated[str, typer.Argument(help="Nome da categoria (o do arquivo em categories/).")],
    passo: Annotated[str, typer.Argument(help="criar, rotular, treinar, catalogo, piloto ou ativar.")],
    sim: Annotated[bool, typer.Option("--sim", help="rotular e piloto: autoriza o gasto estimado (sem isto, so mostra a estimativa).")] = False,
    ler: Annotated[bool, typer.Option("--ler", help="rotular: le as correcoes do CSV de rotulos. piloto: le as linhas conferidas.")] = False,
    arquivo: Annotated[Path | None, typer.Option("--arquivo", help="Com --ler: o CSV a ler, se nao for o que o passo gravou.")] = None,
    novas: Annotated[bool, typer.Option("--novas", help="rotular: manda tambem as descricoes novas da vizinhanca numa categoria ja rotulada.")] = False,
    grupo: Annotated[str | None, typer.Option("--grupo", help="criar: grupo da capa (um dos de categories/_cover_groups.toml).")] = None,
    ordem: Annotated[int | None, typer.Option("--ordem", help="criar: posicao na lista do rotulador. Padrao: a primeira livre.")] = None,
    ensaio: Annotated[bool, typer.Option("--ensaio", help="treinar: treina e compara, sem trocar o modelo nem prever.")] = False,
    forcar: Annotated[bool, typer.Option("--forcar", help="treinar: treina mesmo sem rotulo novo.")] = False,
    sem_prever: Annotated[bool, typer.Option("--sem-prever", help="treinar: troca o modelo e deixa a previsao do banco para o proximo `atualizar`.")] = False,
    confirmar: Annotated[bool, typer.Option("--confirmar", help="catalogo: voce conferiu as classes e os tipos no arquivo.")] = False,
    compras: Annotated[int, typer.Option("--compras", help="piloto: quantas compras entram.")] = 200,
    sem_conferencia: Annotated[bool, typer.Option("--sem-conferencia", help="ativar: ativa sem as linhas do piloto conferidas.")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Leva uma categoria do arquivo dela ate a tabela de exportacao, em seis passos:
    criar, rotular, treinar, catalogo, piloto, ativar. Cada passo mostra exemplos, diz o
    proximo e pode ser rodado de novo. Os passos pagos (rotular, piloto) mostram a
    estimativa e so gastam com --sim."""
    from .category_flow import CategoryFlow

    _setup_logging(verbose)
    flow = CategoryFlow(nome, _stage_context())
    try:
        code = flow.run(
            passo, sim=sim, ler=ler, arquivo=arquivo, novas=novas, grupo=grupo, ordem=ordem, ensaio=ensaio, forcar=forcar,
            sem_prever=sem_prever, confirmar=confirmar, compras=compras, sem_conferencia=sem_conferencia,
        )  # fmt: skip
    except GeminiError as exc:
        console.print(f"[red]Interrompido pelo Gemini: {exc}[/red]")
        console.print("O que ja foi gravado esta no banco; rode o passo de novo para continuar.")
        raise typer.Exit(code=1) from None
    except KeyboardInterrupt:
        console.print("[yellow]Interrompido. Rode o passo de novo para continuar.[/yellow]")
        raise typer.Exit(code=130) from None
    if code:
        raise typer.Exit(code=code)


@app.command()
def medir() -> None:
    """Compara o estado atual com a lista de conferencia e imprime as metas do plano:
    ponto de partida (2026-12-05), valor de agora, meta e de onde vem o numero."""
    from . import categories as category_files
    from .measure import (
        BASELINE,
        CODE_BASELINE,
        CODE_GOALS,
        EXTRACTION_BASELINE,
        EXTRACTION_GOALS,
        GOAL_CALLS_PERCENT,
        GOALS,
        MATCH_BASELINE,
        MATCH_GOALS,
        A2_GOALS,
        code_measures,
        collect,
        collection_report,
        extraction_measures,
        final_check,
        match_measures,
        scope_measures,
        still_to_check,
    )
    from .publish import load_families, load_targets
    from .stages import build_scope

    context = _stage_context()
    scope = build_scope(context)
    with context.repository_factory() as repo:
        targets = load_targets(repo, category_files.load(), scope.categories, scope.min_interest)
        data = collect(repo, targets)
        coleta = collection_report(repo)
        leitura = extraction_measures(repo, context.config.extraction_max_attempts)
        escopo = scope_measures(repo, targets, category_files.load(), scope.categories, scope.min_interest)
        casamento = match_measures(repo, category_files.price_bands())
        codigo = code_measures(repo, load_families(repo, category_files.load(), scope.categories, date.today().year))
        final = final_check(repo)
    report = data["b"]
    rates = report.rates
    source_b = f"auditoria B, {report.kept} de {report.total} linhas (com peso)"
    # desde a fase 3 a medida e por item, no conjunto de teste de `scope_labels`
    # (GABARITO.md, secao 3); a conta antiga, por preco com decisao, fica no rodape
    viatura_test = escopo["report"].get("viatura") or {}
    viatura = 100.0 * viatura_test["purchase_share"] if viatura_test.get("purchase_share") is not None else None
    viatura_old = 100.0 * data["viatura_inside"] / data["viatura_decided"] if data["viatura_decided"] else None
    lost = data["without_status"] + data["held_without_reason"]

    table = Table(title="Metas do plano")
    for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
        table.add_column(column, justify=justify)
    table.add_row(
        "Linhas entregues sem nenhum apontamento",
        f"{_percent(BASELINE['sem_apontamento'])} (sem peso: {_percent(BASELINE['sem_apontamento_bruto'])})",
        f"{_percent(rates['sem_apontamento'])} (sem peso: {_percent(rates['sem_apontamento_bruto'])})",
        _percent(GOALS["sem_apontamento"]),
        source_b,
    )
    table.add_row(
        "Linhas certas em escopo, casamento e preco",
        f"{_percent(BASELINE['essencial_ok'])} (sem peso: {_percent(BASELINE['essencial_ok_bruto'])})",
        f"{_percent(rates['essencial_ok'])} (sem peso: {_percent(rates['essencial_ok_bruto'])})",
        _percent(GOALS["essencial_ok"]),
        source_b,
    )
    table.add_row(
        'Itens "viatura" que sao compra de veiculo',
        _percent(BASELINE["viatura_compra"]),
        _percent(viatura),
        _percent(GOALS["viatura_compra"]),
        f"teste de escopo: {_count(viatura_test.get('kept', 0))} de {_count(viatura_test.get('n', 0))} itens passam "
        f"(conta antiga, por preco com decisao: {_percent(viatura_old)})",
    )
    table.add_row("Preco errado na entrega", _percent(BASELINE["preco_errado"]), _percent(rates["preco_errado"]), _percent(GOALS["preco_errado"]), source_b)
    table.add_row(
        "Codigo com atributo contraditorio",
        _percent(BASELINE["codigo_contraditorio"]),
        _percent(rates["codigo_contraditorio"]),
        _percent(GOALS["codigo_contraditorio"]),
        source_b,
    )
    table.add_row(
        "Precos que somem sem motivo gravado",
        f"{_count(BASELINE['sem_motivo'])}",
        f"{_count(lost)}",
        f"{_count(GOALS['sem_motivo'])}",
        f"{_count(data['targets'])} precos-alvo; {_count(data['without_status'])} sem estado, {_count(data['held_without_reason'])} retidos sem motivo",
    )
    console.print(table)

    if final["b2_new"] or final["a2_docs"]:
        b2 = final["b2_rates"]
        source = f"B2: {final['b2_new']} linhas novas sorteadas da publicacao de agora (com peso)"
        table = Table(title="Conferencia final (fase 8): a publicacao de agora")
        for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
            table.add_column(column, justify=justify)
        table.add_row("Linhas entregues sem nenhum apontamento", _percent(BASELINE["sem_apontamento"]), _percent(b2.get("sem_apontamento")), _percent(GOALS["sem_apontamento"]), source + "; enriquecida vazia conta")
        table.add_row(
            "Linhas certas em escopo, casamento e preco",
            _percent(BASELINE["essencial_ok"]),
            f"{_percent(b2.get('essencial_ok'))} (sem peso: {_percent(b2.get('essencial_ok_bruto'))})",
            _percent(GOALS["essencial_ok"]),
            source,
        )
        table.add_row("Preco errado na entrega", _percent(BASELINE["preco_errado"]), _percent(b2.get("preco_errado")), _percent(GOALS["preco_errado"]), source)
        table.add_row("Codigo com atributo contraditorio", _percent(BASELINE["codigo_contraditorio"]), _percent(b2.get("codigo_contraditorio")), _percent(GOALS["codigo_contraditorio"]), source)
        table.add_row(
            "Documentos com erro de item (curtos + longos)",
            "9 de 48",
            f"{_percent(final['a2_error_percent'])} ({final['a2_with_error']} de {final['a2_docs']})",
            f"ate {_percent(A2_GOALS['docs_com_erro'])}",
            "A2: faltando + inventados + valor + qtd",
        )
        table.add_row(
            "Itens faltando em documento longo",
            "nao medido",
            f"{_percent(final['a2_missing_percent'])} ({final['a2_long_missing']} de {final['a2_long_items']})",
            f"ate {_percent(A2_GOALS['faltando_longos'])}",
            "A2, estrato longo",
        )
        console.print(table)

    table = Table(title="Apoio")
    table.add_column("Medida")
    table.add_column("Partida", justify="right")
    table.add_column("Agora", justify="right")
    table.add_row("Linhas na tabela de exportacao", f"{_count(BASELINE['entregues'])}", f"{_count(data['published'])}")
    table.add_row("Casamento errado", _percent(BASELINE["casamento_errado"]), _percent(rates["casamento_errado"]))
    table.add_row("Casamento sem base", _percent(BASELINE["casamento_sem_base"]), _percent(rates["casamento_sem_base"]))
    changed, pending = still_to_check(data["verdicts"], data["published_map"], final["b2_rejudged"])
    table.add_row("Linhas da auditoria B que mudaram (a conferir)", "0", f"{_count(pending)} (de {_count(changed)}; as outras foram conferidas de novo em B2)")
    table.add_row("Linhas da auditoria B que sairam, com apontamento", "0", f"{_count(report.removed_with_issue)}")
    table.add_row(
        "Linhas certas que sairam da publicacao", "0", f"{_count(report.removed_right)} de {_count(report.essential_right)}"
    )
    console.print(table)
    console.print(
        "As taxas da auditoria B valem para as linhas dela que continuam publicadas e iguais; "
        "linha que mudou so entra depois de conferida de novo (GABARITO.md, secao 4)."
    )

    table = Table(title="Escopo (fase 3): no conjunto de teste, dos itens que passam, quantos sao compra do bem")
    for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
        table.add_column(column, justify=justify)
    share = lambda value: None if value is None else 100.0 * value  # noqa: E731
    for name, title in (("viatura", 'Itens "viatura" de compra que sao compra de veiculo'), ("arma_nao_letal", "Itens nao letais que sao do escopo")):
        m = escopo["report"].get(name)
        if m is None:
            continue
        table.add_row(
            title,
            _percent(BASELINE[f"escopo_{name}"]),
            _percent(share(m["purchase_share"])),
            _percent(GOALS[f"escopo_{name}"]),
            f"{_count(m['kept'])} de {_count(m['n'])} itens de teste passam",
        )
        table.add_row(
            f"    compras de verdade derrubadas ({name})",
            "nao medido",
            f"{_percent(share(m['false_drop']))} ({_count(m['true_dropped'])} de {_count(m['true'])})",
            f"ate {_percent(GOALS['compras_derrubadas'])}",
            "rotulo `aquisicao` do teste",
        )
    right = 100.0 * report.removed_right / report.essential_right if report.essential_right else None
    table.add_row(
        "Linhas certas da auditoria B que sairam da publicacao",
        "0",
        f"{_percent(right)} ({_count(report.removed_right)} de {_count(report.essential_right)})",
        f"ate {_percent(GOALS['certas_derrubadas'])}",
        "auditoria B, certas em escopo, casamento e preco",
    )
    table.add_row(
        "Documentos lidos de compra que saiu do caminho (PDF que nao seria mais lido)",
        "0",
        f"{_percent(escopo['files_avoided_percent'])} ({_count(escopo['files_avoided'])} de {_count(escopo['files_read'])})",
        f"ao menos {_percent(GOALS['pdfs_evitados'])}",
        f"{_count(escopo['targets_in_scope'])} de {_count(data['targets'])} precos-alvo seguem",
    )
    table.add_row(
        "Precos tirados por regra so na exportacao",
        f"{_count(BASELINE['so_na_exportacao'])}",
        f"{_count(escopo['export_only_rules'])}",
        f"{_count(GOALS['so_na_exportacao'])}",
        "`price_status`: unidade ou piso aplicados em `codificar` ou `publicar`",
    )
    console.print(table)
    if escopo["test_rows_with_scope"] < escopo["test_rows"]:
        console.print(
            f"Escopo gravado em {_count(escopo['test_rows_with_scope'])} de {_count(escopo['test_rows'])} itens de teste: "
            "os demais contam como antes da fase 3 (rode `atualizar --so classificar`)."
        )

    table = Table(title="Casamento e preco (fase 5)")
    for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
        table.add_column(column, justify=justify)
    for key, title in (("casamento_errado", "Casamento errado na entrega"), ("casamento_sem_base", "Casamento sem base na entrega")):
        table.add_row(title, _percent(BASELINE[key]), _percent(rates[key]), _percent(MATCH_GOALS[key]), source_b)
    table.add_row("Preco com problema na entrega", _percent(BASELINE["preco_errado"]), _percent(rates["preco_errado"]), _percent(GOALS["preco_errado"]), source_b)
    for key, title, source in (
        ("total_uncorrected", 'Linhas "total como unitario" publicadas sem correcao', "`export_rows`: conferencia diz total e o preco publicado e o do PNCP"),
        ("rental_published", "Linhas de locacao (valor mensal no PDF) publicadas como compra", "`export_rows` com ligacao unica `mensal_x_n`"),
        ("outside_band_unchecked", "Precos fora da faixa da categoria sem conferencia no PDF", "viatura: abaixo de 20 mil ou acima de 2 milhoes"),
        ("not_winner_published", "Linhas de fornecedor nao vencedor", "`itens_resultados.is_winner`"),
        ("shared_lines", "Linhas de PDF que sao a ligacao unica de dois itens", "`item_matches` ja conferidas"),
    ):
        table.add_row(title, f"{_count(MATCH_BASELINE[key])}", f"{_count(casamento[key])}", f"{_count(MATCH_GOALS[key])}", source)
    table.add_row(
        "Linhas publicadas com preco nao conferido e sem aviso",
        "nao medido",
        f"{_count(casamento['unchecked_without_warning'])}",
        f"{_count(MATCH_GOALS['unchecked_without_warning'])}",
        "`price_check` diferente de `igual` sem `unitario_corrigido_pelo_pdf` nem `sem_preco_no_pdf`",
    )
    right_weighted = 100.0 * report.removed_right_weight / report.essential_right_weight if report.essential_right_weight else None
    table.add_row(
        "Linhas certas da auditoria B que sairam da publicacao",
        "0",
        f"{_percent(right_weighted)} com peso; sem peso {_percent(right)} ({_count(report.removed_right)} de {_count(report.essential_right)})",
        f"ate {_percent(GOALS['certas_derrubadas'])}",
        "com peso = parte da entrega; sem peso = parte da amostra, que exagera os estratos fracos",
    )
    console.print(table)
    label = lambda counts: ", ".join(f"{name} {_count(count)}" for name, count in sorted(counts.items(), key=lambda kv: -kv[1])) or "nada"  # noqa: E731

    code_table = Table(title="Codigo do catalogo e descricao (fase 6)")
    for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
        code_table.add_column(column, justify=justify)
    code_table.add_row(
        "Codigo com atributo contraditorio (linhas que mantiveram o codigo)",
        _percent(BASELINE["codigo_contraditorio"]),
        _percent(rates["codigo_contraditorio"]),
        _percent(CODE_GOALS["codigo_contraditorio"]),
        f"auditoria B, {report.kept - report.code_changed} de {report.total} linhas; a taxa nova so vale com a conferencia da fase 8",
    )
    for key, title, source in (
        ("contradiction_unflagged", "Linhas com codigo que contradiz a descricao, sem aviso", "conferidor de atributos (`code_rules`) em toda `export_rows`"),
        ("same_text_two_codes", "Descricoes identicas com codigos diferentes", "`export_rows`: mesma categoria e mesma descricao especifica"),
        ("without_type", "Linhas publicadas sem tipo de comparacao", "`export_rows.tipo_comparacao`"),
    ):
        code_table.add_row(title, f"{_count(CODE_BASELINE[key])}", f"{_count(codigo[key])}", f"{_count(CODE_GOALS[key])}", source)
    code_table.add_row(
        "Linhas com codigo generico da classe",
        _percent(CODE_BASELINE["generic_percent"]),
        f"{_percent(codigo['generic_percent'])} ({_count(codigo['generic'])} de {_count(codigo['rows'])})",
        "declarado",
        "aviso `codigo_generico`; pode subir: generico certo vale mais que especifico errado",
    )
    code_table.add_row("Linhas da auditoria B que so mudaram de codigo (a conferir)", "0", f"{_count(report.code_changed)}", "", "valem para casamento e preco, nao para codigo")
    console.print(code_table)
    console.print(
        f"Linhas sem descricao enriquecida: {_count(codigo['without_enriched'])}. Linhas com a marca do PDF: {_count(codigo['with_brand'])}. "
        f"Tipos de comparacao: {label({f'{c}/{k}': n for (c, k), n in codigo['by_type'].items()})}."
    )
    console.print(f"Conferencia de preco das linhas publicadas: {label(casamento['by_price_check'])}.")
    console.print(f"Confianca das linhas publicadas: {label(casamento['by_confidence'])}. Avisos: {label(casamento['by_warning'])}.")
    console.print(f"Retidos no casamento e no preco: {label(casamento['held'])}. Ligacoes que ficaram fracas, por motivo: {label(casamento['weak_reasons'])}.")
    if casamento["ungraded_links"]:
        console.print(
            f"{_count(casamento['ungraded_links'])} ligacoes ainda sem conferencia de preco: sao de compras fora do recorte "
            "de hoje (item fora do escopo ou de categoria nao ativa); a etapa `casar` confere as do recorte."
        )

    table = Table(title="Leitura dos PDFs (fase 4)")
    for column, justify in (("Medida", "left"), ("Partida", "right"), ("Agora", "right"), ("Meta", "right"), ("De onde vem", "left")):
        table.add_column(column, justify=justify)
    base, goals = EXTRACTION_BASELINE, EXTRACTION_GOALS
    without_document = 100.0 * leitura["atas_without_document_supplier"] / leitura["atas"] if leitura["atas"] else None
    table.add_row(
        "Documentos descartados por resposta cortada",
        f"{_count(base['cut_discarded'])}",
        f"{_count(leitura['cut']['discarded'])}",
        f"{_count(goals['cut_discarded'])}",
        f"{_count(leitura['cut']['waiting'])} cortados esperam a releitura em blocos",
    )
    table.add_row(
        "Atas sem fornecedor no documento nem nos itens",
        f"{_count(base['atas_without_any_supplier'])}",
        f"{_count(leitura['atas_without_any_supplier'])}",
        f"menos de {_count(goals['atas_without_any_supplier'])}",
        f"{_count(leitura['atas'])} atas lidas",
    )
    table.add_row(
        "Atas sem fornecedor do documento",
        _percent(base["atas_without_document_supplier_percent"]),
        f"{_percent(without_document)} ({_count(leitura['atas_without_document_supplier'])})",
        _percent(goals["atas_without_document_supplier_percent"]),
        "inclui a ata de varios fornecedores, que traz o fornecedor em cada item",
    )
    table.add_row(
        'Linhas "nao e item" sem marca',
        f"{_count(base['not_item_unflagged'])}",
        f"{_count(leitura['unflagged']['nao_e_item'])}",
        f"{_count(goals['not_item_unflagged'])}",
        f"{_count(leitura['flagged'].get('nao_e_item', 0))} marcadas",
    )
    table.add_row(
        "Itens com conta que nao fecha, sem marca",
        f"{_count(base['sum_mismatch_unflagged'])}",
        f"{_count(leitura['unflagged']['conta_nao_fecha'])}",
        f"{_count(goals['sum_mismatch_unflagged'])}",
        f"{_count(leitura['flagged'].get('conta_nao_fecha', 0))} marcados",
    )
    table.add_row(
        "Custo por arquivo (US$)",
        f"{base['cost_per_file']:.4f}",
        "-" if leitura["cost_per_file"] is None else f"{leitura['cost_per_file']:.4f}",
        f"ate {goals['cost_per_file']:.4f}",
        f"media de {_count(leitura['paid_files'])} arquivos pagos",
    )
    console.print(table)
    states = ", ".join(f"{name} {_count(count)}" for name, count in sorted(leitura["by_state"].items()))
    queue = ", ".join(f"{name} {_count(count)}" for name, count in leitura["queue"].items()) or "nada"
    console.print(f"Arquivos: {states}. Em erro, por proximo caminho: {queue}.")
    if leitura["unchecked"]:
        console.print(f"{_count(leitura['unchecked'])} documentos lidos ainda sem conferencia (rode `atualizar --so pdfs`).")

    yesterday = date.today() - timedelta(days=1)
    table = Table(title="Coleta (fase 2)")
    for column, justify in (("Medida", "left"), ("Agora", "right"), ("Meta", "right")):
        table.add_column(column, justify=justify)
    day = lambda value: f"{value:%d/%m/%Y}" if value else "-"  # noqa: E731
    table.add_row("Contratos no banco: publicacao ate", day(coleta["contratos_until"]), day(yesterday))
    table.add_row("Atas no banco: atualizacao ate", day(coleta["atas_until"]), day(yesterday))
    table.add_row("Compras sem itens", f"{_count(coleta['compras_without_items'])}", "0")
    table.add_row("Itens sem previsao", f"{_count(coleta['items_without_prediction'])}", "0")
    if coleta["last_run_calls"] is None:
        table.add_row("Chamadas de listagem na ultima rodada de capas", "-", f"menos de {GOAL_CALLS_PERCENT:g}%")
    else:
        table.add_row(
            f"Chamadas de listagem na ultima rodada de capas ({coleta['last_run_at'].astimezone():%d/%m}, "
            f"{_count(coleta['last_run_days'])} dias buscados)",
            f"{_count(coleta['last_run_calls'])} = {_percent(coleta['last_run_calls_percent'])} de uma varredura completa",
            f"menos de {GOAL_CALLS_PERCENT:g}%",
        )
    console.print(table)

    # fase 7 do plano: as linhas conferidas do piloto de cada categoria nova
    from . import category_rules

    with context.repository_factory() as repo:
        pilots = {row.name: category_rules.pilot_rates(repo.pilot_verdicts(row.name)) for row in repo.category_rows()}
    pilots = {name: rates for name, rates in pilots.items() if rates["total"]}
    if pilots:
        table = Table(title="Pilotos de categoria (fase 7): linhas conferidas")
        for column, justify in (("Categoria", "left"), ("Linhas", "right"), ("Certas em escopo, casamento e preco", "right"), ("Meta", "right")):
            table.add_column(column, justify=justify)
        for name, rates in sorted(pilots.items()):
            table.add_row(name, _count(rates["total"]), _percent(100 * rates["essential"]), f"{100 * category_rules.PILOT_GOAL:.0f}%")
        console.print(table)


@app.command()
def exportar(
    saida: Annotated[
        Path | None, typer.Option("--saida", help="Pasta dos arquivos. Padrao: PNCP_EXPORT_DIR (data/export).")
    ] = None,
) -> None:
    """Despeja a tabela de exportacao (`export_rows`) em XLSX e CSV: as colunas do arquivo
    entregue em 2026-11-29 e, depois, as de controle. Nao decide nada: quem monta a tabela
    e a etapa `publicar` do `atualizar`."""
    context = _stage_context()
    with context.repository_factory() as repo:
        rows = repo.export_rows()
        if not rows:
            console.print("[yellow]A tabela de exportacao esta vazia: rode `atualizar` antes.[/yellow]")
            raise typer.Exit(code=1)
        paths = write_export(rows, saida or Path(settings.export_dir))
    console.print(f"{_count(len(rows))} linhas exportadas:")
    for path in paths:
        console.print(f"  {path}")


if __name__ == "__main__":
    app()
