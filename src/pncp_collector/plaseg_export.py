"""Export em arquivo no formato PLASEG (XLSX, aba "Itens PLASEG", e o mesmo em CSV).

As 24 colunas sao as do pipeline antigo (`pipeline-csv-congelado/8_exportar_plaseg.py`),
na mesma ordem e com os mesmos formatos (valor "1.234,56", data "dd/mm/aaaa"), para o
arquivo entrar onde o antigo entrava. O que muda e de onde cada coluna vem:

  - uma linha por PRECO homologado que o casamento (fase 7) fechou como `casado`, e nao
    uma por par item x codigo do catalogo. O preco aparece uma vez, no melhor documento
    (ata antes de contrato; com a linha do PDF antes de so a capa; o mais recente);
    os PDFs dos outros documentos do mesmo preco vao em "Outros PDFs";
  - Tipo, Nome e Material/Servico vem da classe do catalogo (fase 8). O codigo e a
    "Descricao Base" sao do item que o modelo achou compativel; quando ele nao achou
    nenhum, vale o item MAIS PROXIMO dentro da classe (`catalog.NearestItems`, busca por
    palavras, sem modelo), pedido de Diego em 2026-11-29. A coluna extra, no fim,
    "Codigo Atribuido Por" diz qual dos dois: "mais proximo" e aproximacao, nao equivalencia;
  - fica de fora o preco sem classe no catalogo ou com classe de confianca baixa (que
    na conferencia de 2026-11-29 estava quase toda errada);
  - "Descricao Especifica" e a linha do PDF quando o casamento apontou uma e ela tem
    alguma palavra em comum com a descricao do PNCP (`specific_description`), senao a do PNCP;
  - "Fim de Vigencia" do contrato e o da capa (o antigo calculava assinatura + 1 ano; isso
    so vale aqui quando a capa nao traz a data).

A aba "Resumo" (e o CSV de resumo) conta as linhas e os precos por classe.
Regras puras em `build_rows`; o banco entra por `DetailRepository.plaseg_export_inputs`.
"""

from __future__ import annotations

import csv
import re
import statistics
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from .ids import parse_ata_key, parse_compra_key, parse_contrato_key
from .item_rules import normalize_descricao

COLUMNS = [
    "Codigo CATMAT/CATSER", "Material/Servico", "Tipo", "Nome", "Descricao Base", "Descricao Especifica",
    "Orgao", "CNPJ Orgao", "UF", "Num Controle PNCP", "Seq Compra", "Seq Ata", "Ano",
    "Item", "Unidade", "Quantidade", "Valor Homologado", "Valor Estimado",
    "Fornecedor", "Data Resultado", "Origem", "Fim de Vigencia", "Link PDF", "Outros PDFs",
    "Codigo Atribuido Por",
]  # fmt: skip
#: valores de "Codigo Atribuido Por", a unica coluna que o export antigo nao tinha
BY_MODEL, BY_NEAREST = "modelo", "mais proximo"
SUMMARY_COLUMNS = [
    "Material/Servico", "Tipo", "Nome", "Linhas", "Codigo do modelo", "Codigo mais proximo", "Menor", "Mediana", "Maior",
]  # fmt: skip
SHEET = "Itens PLASEG"
LOW_CONFIDENCE = "baixa"
CELL_LIMIT = 32000  # o Excel aceita 32.767 caracteres por celula
OTHER_LINKS = 10

_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"[a-z0-9]{4,}")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # o XLSX recusa esses caracteres


@dataclass
class ExportStats:
    prices: int = 0
    exported: int = 0
    with_code: int = 0
    nearest_code: int = 0
    with_link: int = 0
    pdf_description: int = 0
    pdf_refused: int = 0
    no_class: int = 0
    low_confidence: int = 0
    out_of_scope: int = 0
    no_document: int = 0
    by_origin: Counter = field(default_factory=Counter)
    classes: int = 0
    files: list[Path] = field(default_factory=list)


def format_value(value: Decimal | float | None) -> str:
    """1234.5 -> "1.234,50" (o formato do export antigo)."""
    if value is None:
        return ""
    whole, cents = f"{Decimal(value):,.2f}".split(".")
    return f"{whole.replace(',', '.')},{cents}"


def format_date(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


def format_quantity(value: Decimal | float | None) -> str:
    if value is None:
        return ""
    return format(Decimal(value).normalize(), "f")


def clean_text(value: str | None) -> str:
    return _SPACES.sub(" ", _CONTROL.sub(" ", value or "")).strip()[:CELL_LIMIT]


Keep = Callable[[str | None, str, str, str, str], bool]


def plain_upper(value: str | None) -> str:
    """"VEíCULOS " -> "VEICULOS": o catalogo mistura caixa e acento nos nomes."""
    plain = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    return _SPACES.sub(" ", plain).strip().upper()


def _words(value: str | None) -> set[str]:
    plain = unicodedata.normalize("NFKD", (value or "").lower()).encode("ascii", "ignore").decode()
    return set(_WORD.findall(plain))


def specific_description(descricao: str | None, pdf_desc: str | None) -> tuple[str, bool]:
    """(descricao especifica, a linha do PDF foi recusada?). A linha do PDF so entra se
    tiver ao menos uma palavra em comum com a descricao do PNCP: a classe do catalogo foi
    dada a descricao do PNCP, e a regra fornecedor+preco as vezes aponta outra linha do
    mesmo fornecedor com o mesmo preco (medido em 2026-11-29: 6% das ligacoes com linha
    nao tinham palavra em comum, parte delas item diferente)."""
    api, pdf = clean_text(descricao), clean_text(pdf_desc)
    if not pdf:
        return api, False
    if not api or _words(api) & _words(pdf):
        return pdf, False
    return api, True


def end_of_term(tipo: str, term_end: date | None, signed: date | None) -> date | None:
    """Ata: o fim da vigencia. Contrato: o da capa; sem ele, assinatura + 1 ano."""
    if term_end or tipo != "contrato" or signed is None:
        return term_end
    try:
        return signed.replace(year=signed.year + 1)
    except ValueError:  # 29 de fevereiro
        return signed.replace(year=signed.year + 1, day=28)


def _best(matches: Sequence[Any], documents: dict[tuple[str, str], Any]) -> Any | None:
    """Das ligacoes de um preco, a do documento que vai na linha."""
    known = [m for m in matches if (m[3], m[4]) in documents]
    if not known:
        return None
    signed = lambda m: documents[(m[3], m[4])][6] or date.min  # noqa: E731
    return max(known, key=lambda m: (m[3] == "ata", m[6] is not None, signed(m), m[4]))


def build_rows(
    inputs: dict[str, list[Any]],
    item_texts: dict[tuple[str, int], str],
    compra_keys: Iterable[str] | None = None,
    keep: Keep | None = None,
    nearest: Any | None = None,
) -> tuple[list[dict[str, str]], ExportStats]:
    """Linhas do export, ordenadas por classe e do preco mais barato para o mais caro.
    `nearest` (um `catalog.NearestItems`) da o item mais proximo a quem ficou so com a classe.
    `keep(categoria prevista, descricao, material|servico, grupo do catalogo, classe)` diz
    se o item entra no recorte (grupo e classe em maiusculas, sem acento)."""
    wanted = set(compra_keys) if compra_keys is not None else None
    documents = {(d[0], d[1]): d for d in inputs["documents"]}
    uf_by_cnpj = dict(inputs["uf_by_cnpj"])
    catalog = {c[0]: c for c in inputs["catalog"]}
    context = {(c[0], c[1]): c[2] for c in inputs["class_context"]}
    matches: dict[tuple[str, int, int], list[Any]] = {}
    for match in inputs["matches"]:
        matches.setdefault(tuple(match[:3]), []).append(match)

    stats = ExportStats()
    rows: list[tuple[tuple[Any, ...], dict[str, str]]] = []
    for offer in inputs["offers"]:
        compra_key, numero_item, _, descricao, unidade, estimado, quantidade, valor, fornecedor, data, category = offer
        if wanted is not None and compra_key not in wanted:
            continue
        stats.prices += 1
        found = catalog.get(normalize_descricao(descricao or ""))
        if found is None:
            stats.no_class += 1
            continue
        _, catalog_tipo, class_code, class_name, item_code, confidence = found
        if confidence == LOW_CONFIDENCE:
            stats.low_confidence += 1
            continue
        class_context = context.get((catalog_tipo, class_code)) or ""
        group = plain_upper(class_context.split(";")[-1])
        if keep is not None and not keep(category, descricao or "", catalog_tipo, group, plain_upper(class_name)):
            stats.out_of_scope += 1
            continue
        linked = matches.get(tuple(offer[:3]), [])
        best = _best(linked, documents)
        if best is None:
            stats.no_document += 1
            continue
        tipo, documento_id, pdf_desc, link = best[3], best[4], best[6], best[7]
        _, _, orgao, cnpj, uf, term_end, signed = documents[(tipo, documento_id)]
        compra = parse_compra_key(compra_key)
        ata = parse_ata_key(documento_id) if tipo == "ata" else None
        contrato = parse_contrato_key(documento_id) if tipo == "contrato" else None
        others = list(dict.fromkeys(m[7] for m in linked if m[7] and m[7] != link))
        service = catalog_tipo == "servico"
        specific, refused = specific_description(descricao, pdf_desc)
        stats.pdf_description += bool(pdf_desc) and not refused
        stats.pdf_refused += refused
        base, source = (item_texts.get((catalog_tipo, item_code)), BY_MODEL) if item_code else (None, "")
        if not item_code and nearest is not None:
            picked = nearest.pick(catalog_tipo, class_code, specific)
            if picked is not None:
                item_code, base, source = picked[0], picked[1], BY_NEAREST
        row = {
            "Codigo CATMAT/CATSER": str(item_code) if item_code else "",
            "Material/Servico": "Serviço" if service else "Material",
            "Tipo": clean_text(class_context.split(";")[0]),
            "Nome": clean_text(class_name),
            "Descricao Base": clean_text(base),
            "Descricao Especifica": specific,
            "Orgao": clean_text(orgao),
            "CNPJ Orgao": cnpj or "",
            "UF": uf or uf_by_cnpj.get(cnpj) or "",
            "Num Controle PNCP": documento_id,
            "Seq Compra": str(compra.sequencial) if compra else "",
            "Seq Ata": str(ata.sequencial_ata) if ata else "",
            "Ano": str(contrato.ano if contrato else compra.ano if compra else ""),
            "Item": str(numero_item),
            "Unidade": clean_text(unidade),
            "Quantidade": format_quantity(quantidade),
            "Valor Homologado": format_value(valor),
            "Valor Estimado": format_value(estimado),
            "Fornecedor": clean_text(fornecedor),
            "Data Resultado": format_date(data),
            "Origem": "Ata" if tipo == "ata" else "Contrato",
            "Fim de Vigencia": format_date(end_of_term(tipo, term_end, signed)),
            "Link PDF": link or "",
            "Outros PDFs": " | ".join(others[:OTHER_LINKS]),
            "Codigo Atribuido Por": source,
        }
        stats.exported += 1
        stats.with_code += source == BY_MODEL
        stats.nearest_code += source == BY_NEAREST
        stats.with_link += bool(link)
        stats.by_origin[row["Origem"]] += 1
        rows.append(((row["Material/Servico"], row["Nome"], valor or Decimal(0), compra_key, numero_item), row))
    rows.sort(key=lambda pair: pair[0])
    stats.classes = len({(key[0], key[1]) for key, _ in rows})
    return [row for _, row in rows], stats


def _number(value: str) -> float:
    return float(value.replace(".", "").replace(",", ".")) if value else 0.0


def summarize(rows: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    """Uma linha por classe: quantos precos, quantos com codigo e a faixa de preco."""
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for row in rows:
        groups.setdefault((row["Material/Servico"], row["Tipo"], row["Nome"]), []).append(row)
    out = []
    for (kind, tipo, name), items in groups.items():
        prices = [_number(r["Valor Homologado"]) for r in items]
        out.append(
            {
                "Material/Servico": kind,
                "Tipo": tipo,
                "Nome": name,
                "Linhas": len(items),
                "Codigo do modelo": sum(1 for r in items if r["Codigo Atribuido Por"] == BY_MODEL),
                "Codigo mais proximo": sum(1 for r in items if r["Codigo Atribuido Por"] == BY_NEAREST),
                "Menor": format_value(min(prices)),
                "Mediana": format_value(statistics.median(prices)),
                "Maior": format_value(max(prices)),
            }
        )
    return sorted(out, key=lambda r: -r["Linhas"])


def write_files(rows: Sequence[dict[str, str]], out_dir: Path, name: str = "itens_plaseg") -> list[Path]:
    """Grava `<name>.xlsx` (abas "Itens PLASEG" e "Resumo"), `<name>.csv` e `<name>_resumo.csv`."""
    from openpyxl import Workbook

    out_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize(rows)
    book = Workbook(write_only=True)
    sheet = book.create_sheet(SHEET)
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([row[c] for c in COLUMNS])
    sheet = book.create_sheet("Resumo")
    sheet.append(SUMMARY_COLUMNS)
    for line in summary:
        sheet.append([line[c] for c in SUMMARY_COLUMNS])
    paths = [out_dir / f"{name}.xlsx", out_dir / f"{name}.csv", out_dir / f"{name}_resumo.csv"]
    try:
        book.save(paths[0])
    except PermissionError:  # aberto no Excel: grava ao lado, com a hora no nome
        paths[0] = out_dir / f"{name}_{datetime.now():%H%M%S}.xlsx"
        book.save(paths[0])
    for path, columns, lines in ((paths[1], COLUMNS, rows), (paths[2], SUMMARY_COLUMNS, summary)):
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(lines)
    return paths


def export(
    repo: Any,
    out_dir: Path,
    compra_keys: Iterable[str] | None = None,
    name: str = "itens_plaseg",
    keep: Keep | None = None,
) -> ExportStats:
    inputs = repo.plaseg_export_inputs()
    from .catalog import NearestItems

    codes = {(c[1], c[4]) for c in inputs["catalog"] if c[4]}
    open_classes = {(c[1], c[2]) for c in inputs["catalog"] if not c[4]}
    nearest = NearestItems(repo.catalog_class_items(sorted(open_classes)))
    rows, stats = build_rows(inputs, repo.catalog_item_descriptions(sorted(codes)), compra_keys, keep, nearest)
    stats.files = write_files(rows, out_dir, name)
    return stats


def render_export_summary(console: Any, stats: ExportStats) -> None:
    console.print(f"Precos casados no recorte: {stats.prices:,}")
    console.print(
        f"  exportados: {stats.exported:,} em {stats.classes:,} classes "
        f"({stats.with_code:,} com codigo dado pelo modelo, {stats.nearest_code:,} com o codigo "
        f"mais proximo da classe, {stats.with_link:,} com link do PDF)"
    )
    console.print(f"  por origem: {dict(stats.by_origin)}")
    console.print(
        f"  descricao especifica: {stats.pdf_description:,} da linha do PDF; "
        f"{stats.pdf_refused:,} linhas do PDF recusadas (nenhuma palavra em comum com o PNCP)"
    )
    console.print(
        f"  de fora: {stats.no_class:,} sem classe, {stats.low_confidence:,} com confianca baixa, "
        f"{stats.out_of_scope:,} fora do recorte, {stats.no_document:,} sem documento"
    )
    for path in stats.files:
        console.print(f"  {path}")
