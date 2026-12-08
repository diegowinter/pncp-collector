"""Conferencia, por codigo, do que o modelo leu de um PDF (plano do pipeline, fase 4).

Regras puras, sem rede e sem banco. Duas conferencias:

    linha       `line_flags`: marcas em cada item extraido (conta que nao fecha, linha que
                nao e item, descricao sem nome de produto, linha repetida, numero repetido)
    documento   `document_checks`: soma dos itens contra o valor da capa, fornecedor do
                PDF contra o da capa, de onde vem o fornecedor, avisos

Nada e apagado nem corrigido: a lista `file_extractions.items` fica como o modelo
devolveu, e o resultado vai para `file_extractions.checks` (CONTRATOS.md, secao 4). O
casamento le `ignored_indexes` e pula essas linhas. `reread_reason` diz quando o documento
merece voltar ao Gemini com o pedido novo.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

#: muda quando uma regra daqui muda: o documento conferido com outra versao e conferido de novo
#: 1 = primeira; 2 = marca `sem_valor` (2026-12-07, depois do teste de documento longo)
VERSION = 2

SUM_MISMATCH = "conta_nao_fecha"
NOT_ITEM = "nao_e_item"
NO_PRODUCT = "sem_nome_produto"
#: linha sem unitario, sem total e sem quantidade num documento em que outras linhas tem
#: preco: costuma ser especificacao de anexo ou lista de coberturas lida como item
NO_VALUE_LINE = "sem_valor"
REPEATED = "repetida"
NUMBER_REPEATED = "numero_repetido"

#: marcas que tiram a linha do casamento (`match_rules`)
MATCH_IGNORES = frozenset({NOT_ITEM, REPEATED})

# soma x capa
EQUAL = "igual"
BELOW = "abaixo"
ABOVE = "acima"
NO_VALUE = "sem_valor"
# fornecedor do PDF x capa
DIFFERENT = "diferente"
NO_SUPPLIER = "sem_fornecedor"
NO_COVER = "sem_capa"
# de onde vem o fornecedor
FROM_DOCUMENT = "documento"
FROM_ITEMS = "itens"
PARTIAL = "parcial"
ABSENT = "ausente"
# avisos
PARTIAL_LIST = "lista_parcial"
OTHER_SUPPLIER_ITEMS = "itens_de_outro_fornecedor"
SUM_ABOVE_COVER = "soma_acima_da_capa"

SUM_TOLERANCE = 0.01  # 1%: arredondamento
COVER_TOLERANCE = 0.01
#: razoes conhecidas entre unitario x quantidade e o total: valor mensal contra total anual
#: (12) e virgula deslocada (10, 100, 1000), nos dois sentidos
_RATIOS = (("x12", 11.9, 12.1), ("/12", 1 / 12.1, 1 / 11.9)) + tuple(
    (f"{sign}{n}", (n if sign == "x" else 1 / n) * 0.95, (n if sign == "x" else 1 / n) * 1.05)
    for n in (10, 100, 1000)
    for sign in ("x", "/")
)
#: documento com esta parte das linhas conferiveis com a conta errada volta ao Gemini
REREAD_SUM_SHARE = 0.3
REREAD_SUM_MIN_LINES = 5

_NOT_ITEM = re.compile(
    r"^(valor|importancia|impotancia|importncia|quantia) que se empenha"
    r"|^empenho (da|de|das|do|dos|originario|referente|para|global|estimativo|ordinario)\b"
    r"|restos a pagar"
    r"|^(item|lote|grupo)\s*(n[o.]?\W{0,2})?\d+\W*$"
    r"|^(sub\s?)?total(\s+(geral|global|do lote|do item|do grupo))?\W*[\d.,r$ ]*$"
    r"|^valor (total|global|estimado|do contrato|da ata)\W*[\d.,r$ ]*$"
    r"|^processo( administrativo| licitatorio)?( n[o.]?\W{0,2})?\s*[\d./-]+\W*$"
    r"|^(conforme|vide|idem|descricao|especificacao|objeto|n/?a)\W*$"
)
_WORD = re.compile(r"[a-z]{3,}")
_NOISE_WORDS = frozenset({"item", "lote", "ref", "cod", "codigo", "und", "unid"})


def plain(text: Any) -> str:
    """Minusculas, sem acento, espacos juntos."""
    raw = unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode()
    return " ".join(raw.split())


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def sum_mismatch(item: Mapping[str, Any]) -> str | None:
    """Razao entre unitario x quantidade e o total quando a conta nao fecha: `x12`, `/12`,
    `x10`, `/100`... ou `outra`. None quando fecha ou falta um dos tres."""
    vu, vt, qtd = _number(item.get("vu")), _number(item.get("vt")), _number(item.get("qtd"))
    if not vu or not vt or not qtd:
        return None
    calc = vu * qtd
    if abs(calc - vt) <= max(0.05, SUM_TOLERANCE * abs(vt)):
        return None
    ratio = calc / vt
    for name, low, high in _RATIOS:
        if low <= ratio <= high:
            return name
    return "outra"


def is_not_item(desc: Any) -> bool:
    """Linha que o modelo listou e que nao e item: texto de empenho, total, numero de
    processo, "Item 06" sozinho."""
    return bool(_NOT_ITEM.search(plain(desc)))


def names_product(desc: Any) -> bool:
    """A descricao tem ao menos uma palavra (3 letras) que nao seja so "item", "lote"?"""
    return any(word not in _NOISE_WORDS for word in _WORD.findall(plain(desc)))


def _content(item: Mapping[str, Any]) -> tuple[Any, ...]:
    return (plain(item.get("desc"))[:200], item.get("vu"), item.get("qtd"))


def _number_key(item: Mapping[str, Any]) -> tuple[str, str, str] | None:
    number = plain(item.get("n")).lstrip("0")
    if not number:
        return None
    return (_lot(item.get("lote")), re.sub(r"\D", "", str(item.get("forn") or "")), number)


def _lot(value: Any) -> str:
    """O lote para comparar: o numero dele ("LOTE 01: VEICULOS LEVES" e "01" sao o mesmo
    lote), ou o texto quando nao ha numero. Igual a `file_rules.lot_key`."""
    text = plain(value)
    found = re.search(r"\d+", text)
    return (found.group(0).lstrip("0") or "0") if found else text


def line_flags(items: Sequence[Mapping[str, Any]]) -> list[list[str]]:
    """As marcas de cada linha, na ordem de `items`. Lista vazia = nada a apontar.

    `repetida` marca a segunda ocorrencia em diante de uma linha identica (mesmo numero,
    lote, fornecedor, descricao, unitario e quantidade): a primeira fica. `numero_repetido`
    marca todas as linhas de um numero que aparece com conteudos diferentes (dentro do
    mesmo lote e do mesmo fornecedor), porque nao da para saber qual e a certa. `sem_valor`
    marca a linha sem unitario, total nem quantidade quando o documento tem linha com preco."""
    out: list[list[str]] = [[] for _ in items]
    seen: set[tuple[Any, ...]] = set()
    by_number: dict[tuple[str, str, str], list[int]] = {}
    priced = any(_number(item.get("vu")) or _number(item.get("vt")) for item in items)
    for index, item in enumerate(items):
        flags = out[index]
        ratio = sum_mismatch(item)
        if ratio:
            flags.append(f"{SUM_MISMATCH}:{ratio}")
        if priced and not any(_number(item.get(key)) for key in ("vu", "vt", "qtd")):
            flags.append(NO_VALUE_LINE)
        if is_not_item(item.get("desc")):
            flags.append(NOT_ITEM)
        elif not names_product(item.get("desc")):
            flags.append(NO_PRODUCT)
        number = _number_key(item)
        identity = (number, _lot(item.get("lote")), item.get("forn"), *_content(item))
        if identity in seen:
            flags.append(REPEATED)
            continue
        seen.add(identity)
        if number is not None:
            by_number.setdefault(number, []).append(index)
    for indexes in by_number.values():
        if len(indexes) > 1:
            for index in indexes:
                out[index].append(NUMBER_REPEATED)
    return out


def flags_by_index(items: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """So as linhas com marca, com a posicao como texto (e chave de JSON)."""
    return {str(index): flags for index, flags in enumerate(line_flags(items)) if flags}


def ignored_indexes(lines: Mapping[str, Sequence[str]] | None) -> frozenset[int]:
    """Posicoes que o casamento pula, a partir de `checks["lines"]`."""
    return frozenset(
        int(index) for index, flags in (lines or {}).items() if MATCH_IGNORES & set(flags)
    )


def _digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _same_supplier(a: Any, b: Any) -> bool:
    da, db = _digits(a), _digits(b)
    if not da or not db:
        return False
    return da == db or (len(da) == 14 and len(db) == 14 and da[:8] == db[:8])


def _line_total(item: Mapping[str, Any]) -> float:
    vt, vu, qtd = _number(item.get("vt")), _number(item.get("vu")), _number(item.get("qtd"))
    if vt:
        return vt
    return vu * qtd if vu and qtd else 0.0


def supplier_source(items: Sequence[Mapping[str, Any]], supplier: Any) -> str:
    """De onde o casamento tira o fornecedor do documento: do proprio documento, de todos
    os itens, de parte deles (`parcial`) ou de lugar nenhum (`ausente`)."""
    if _digits(supplier):
        return FROM_DOCUMENT
    with_supplier = sum(1 for item in items if _digits(item.get("forn")))
    if items and with_supplier == len(items):
        return FROM_ITEMS
    return PARTIAL if with_supplier else ABSENT


def document_checks(
    documento_tipo: str,
    items: Sequence[Mapping[str, Any]],
    supplier: Any = None,
    *,
    cover_supplier: Any = None,
    cover_value: Any = None,
) -> dict[str, Any]:
    """O resultado da conferencia de um documento lido, pronto para `checks`.

    `cover_supplier` e `cover_value` sao o fornecedor e o valor global da capa do
    contrato no PNCP; a ata nao tem nenhum dos dois na capa."""
    lines = flags_by_index(items)
    ignored = ignored_indexes(lines)
    counts = Counter(flag.split(":")[0] for flags in lines.values() for flag in flags)
    warnings: list[str] = []
    total = sum(_line_total(item) for index, item in enumerate(items) if index not in ignored)
    cover = _number(cover_value)
    ratio = None
    if documento_tipo != "contrato" or not cover or cover <= 0 or total <= 0:
        versus = NO_VALUE
    else:
        ratio = total / cover
        if abs(ratio - 1) <= COVER_TOLERANCE:
            versus = EQUAL
        elif ratio < 1:
            versus = BELOW
            warnings.append(PARTIAL_LIST)
        else:
            versus = ABOVE
            foreign = any(
                _digits(item.get("forn")) and not _same_supplier(item.get("forn"), cover_supplier) for item in items
            )
            warnings.append(OTHER_SUPPLIER_ITEMS if foreign and _digits(cover_supplier) else SUM_ABOVE_COVER)
    if documento_tipo != "contrato" or not _digits(cover_supplier):
        supplier_check = NO_COVER
    elif not _digits(supplier):
        supplier_check = NO_SUPPLIER
    else:
        supplier_check = EQUAL if _same_supplier(supplier, cover_supplier) else DIFFERENT
    return {
        "version": VERSION,
        "lines": lines,
        "flags": dict(sorted(counts.items())),
        "sum_vs_cover": versus,
        "sum_ratio": None if ratio is None else round(ratio, 4),
        "supplier": supplier_source(items, supplier),
        "supplier_vs_cover": supplier_check,
        "warnings": warnings,
    }


def reread_reason(documento_tipo: str, items: Sequence[Mapping[str, Any]], checks: Mapping[str, Any]) -> str | None:
    """Por que o documento, lido com o pedido antigo, deve voltar ao Gemini. None = fica.

    - ata com itens cujo fornecedor nao esta nem no documento nem em todos os itens: o
      casamento por fornecedor nao tem com o que trabalhar;
    - boa parte das linhas com a conta errada: coluna errada ou total inventado."""
    if not items:
        return None
    if documento_tipo == "ata" and checks.get("supplier") in (ABSENT, PARTIAL):
        return NO_SUPPLIER
    checkable = sum(
        1 for item in items if _number(item.get("vu")) and _number(item.get("vt")) and _number(item.get("qtd"))
    )
    wrong = (checks.get("flags") or {}).get(SUM_MISMATCH, 0)
    if checkable >= REREAD_SUM_MIN_LINES and wrong / checkable >= REREAD_SUM_SHARE:
        return SUM_MISMATCH
    return None
