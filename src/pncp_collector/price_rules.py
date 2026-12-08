"""Conferencia de preco de uma ligacao (plano do pipeline, fase 5). Regras puras.

O casamento diz em que linha do documento o item esta. Aqui se compara o que o PNCP
informa (preco unitario, quantidade e total homologados) com o que a linha do PDF traz
(`vu`, `qtd`, `vt`), e se diz que relacao os dois precos tem:

  igual                 o unitario do PDF e o do PNCP
  total_como_unitario   o "unitario" do PNCP e o total da linha (unitario x quantidade do
                        PDF): o unitario certo e o do PDF
  mensal_x_n            um e o outro vezes 12, 24, 36, 48 ou 60, ou o total de uma linha
                        medida em meses: e locacao ou servico, nao compra
  virgula_deslocada     um e o outro vezes 100 ou 1.000
  diverge               precos diferentes sem explicacao
  sem_preco_no_pdf      a linha nao traz preco, ou a ligacao e com o documento inteiro

E a quantidade (`quantity_check`): igual, diferente ou sem_quantidade.

Quem decide o que cada resultado faz com o preco (publica, corrige, retem) e
`publish_rules`; quem decide a confianca da ligacao e `match_rules.confidence`.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

IGUAL = "igual"
TOTAL_COMO_UNITARIO = "total_como_unitario"
MENSAL_X_N = "mensal_x_n"
VIRGULA_DESLOCADA = "virgula_deslocada"
DIVERGE = "diverge"
SEM_PRECO_NO_PDF = "sem_preco_no_pdf"
PRICE_CHECKS = (IGUAL, TOTAL_COMO_UNITARIO, MENSAL_X_N, VIRGULA_DESLOCADA, DIVERGE, SEM_PRECO_NO_PDF)

Q_IGUAL = "igual"
Q_DIFERENTE = "diferente"
Q_SEM = "sem_quantidade"

TOLERANCE = 0.005  # a mesma do casamento: arredondamento de 4 para 2 casas
MONTHS = (12, 24, 36, 48, 60)
COMMA = (100, 1000)

#: unidade ou descricao que diz que a linha e medida no tempo (texto sem acento, minusculo)
_PERIODIC = re.compile(r"\b(mes|meses|mensal|mensais|mensalidades?|diarias?|locacao|aluguel)\b")
#: marcas do conferidor da leitura (`extraction_rules`) que dizem o mesmo
_PERIODIC_FLAGS = ("conta_nao_fecha:x12", "conta_nao_fecha:/12")


@dataclass(frozen=True)
class PriceCheck:
    check: str
    quantity: str = Q_SEM
    #: unitario do PNCP dividido pelo unitario do PDF (None sem preco no PDF)
    ratio: float | None = None
    #: o unitario que a linha do PDF da (o que se publica em `total_como_unitario`)
    pdf_unit: float | None = None
    #: em `mensal_x_n`, o numero de meses
    months: int | None = None


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def close(a: float | None, b: float | None, tolerance: float = TOLERANCE) -> bool:
    if a is None or b is None or a <= 0 or b <= 0:
        return False
    return abs(a - b) <= max(0.011, tolerance * max(a, b))


def _plain(text: Any) -> str:
    return unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode()


def is_periodic(line: Mapping[str, Any], flags: Sequence[str] = (), unit: str | None = None) -> bool:
    """A linha (ou a unidade do item no PNCP) e medida em meses ou diarias?"""
    if any(flag in _PERIODIC_FLAGS for flag in flags):
        return True
    return bool(_PERIODIC.search(_plain(f"{line.get('un') or ''} {unit or ''}")))


def quantity_check(quantity: float | None, line: Mapping[str, Any]) -> str:
    pdf = _number(line.get("qtd"))
    have = _number(quantity)
    if pdf is None or have is None:
        return Q_SEM
    return Q_IGUAL if close(pdf, have) else Q_DIFERENTE


def _factor(ratio: float, factors: Sequence[int]) -> int | None:
    for factor in factors:
        if abs(ratio - factor) <= TOLERANCE * factor or abs(1 / ratio - factor) <= TOLERANCE * factor:
            return factor
    return None


def _nearer(estimated: float, a: float, b: float) -> bool:
    """`a` esta mais perto do preco estimado que `b` (em razao, nao em diferenca)?"""
    return abs(math.log(a / estimated)) <= abs(math.log(b / estimated))


def check_price(
    unit: float | None,
    quantity: float | None,
    total: float | None,
    line: Mapping[str, Any] | None,
    flags: Sequence[str] = (),
    unit_of_measure: str | None = None,
    estimated: float | None = None,
) -> PriceCheck:
    """Compara o preco do PNCP (`unit`, `quantity`, `total`) com a linha do PDF.
    `flags` sao as marcas do conferidor da leitura para a linha; `unit_of_measure` e a
    unidade do item no PNCP; `estimated` e o unitario estimado do item, que so desempata
    o caso ambiguo de `total_como_unitario`. `line` None = ligacao com o documento inteiro."""
    unit, total, have, estimated = _number(unit), _number(total), _number(quantity), _number(estimated)
    if line is None or unit is None:
        return PriceCheck(SEM_PRECO_NO_PDF)
    vu, vt, qtd = _number(line.get("vu")), _number(line.get("vt")), _number(line.get("qtd"))
    quantity_result = quantity_check(quantity, line)
    derived = vt / qtd if vt and qtd else None
    candidates = [value for value in (vu, derived) if value]
    if not candidates and vt:  # so um valor na linha, sem quantidade: vale como unitario
        candidates = [vt]
    if not candidates:
        return PriceCheck(SEM_PRECO_NO_PDF, quantity_result)
    pdf_unit = vu or candidates[0]

    def result(check: str, pdf: float | None = pdf_unit, months: int | None = None) -> PriceCheck:
        return PriceCheck(check, quantity_result, round(unit / pdf, 6) if pdf else None, pdf, months)

    # A propria linha diz que o valor e por mes: unitario x 12 (24, 36...) = total / quantidade
    # ("3.000 x 1 = 36.000"), ou a unidade da linha e mes. Vale antes de tudo: mesmo com o
    # preco "igual", o que se tem e o valor de uma locacao.
    if vu and derived and not close(vu, derived):
        months = _factor(derived / vu, MONTHS)
        if months is not None and derived > vu and any(close(value, unit) for value in (vu, derived, vt)):
            return result(MENSAL_X_N, vu, months)
    periodic = is_periodic(line, flags, unit_of_measure)
    line_total = vt or (vu * qtd if vu and qtd else None)
    if periodic and (any(close(value, unit) for value in candidates) or close(line_total, unit)):
        return result(MENSAL_X_N, vu or derived, int(round(qtd)) if qtd and qtd > 1 else None)
    for value in candidates:
        if close(value, unit):
            return result(IGUAL, value)
    # o PDF pos o total na coluna do unitario: mesma quantidade (maior que 1) e total igual
    if vu and total and have and have > 1 and close(vu, total) and (qtd is None or close(qtd, have)) and (vt is None or close(vt, vu)):
        return result(IGUAL, unit)
    # o "unitario" do PNCP e o total da linha (unitario x quantidade do PDF)
    if qtd and qtd > 1 and close(line_total, unit):
        per_unit = vu if vu and (derived is None or close(vu, derived)) else derived or vu
        if have and close(have, qtd):
            # Mesma quantidade dos dois lados: ou o PNCP traz o total como unitario, ou o
            # PDF dividiu o unitario pela quantidade (visto em atas: 97.930 / 90 = 1.088).
            # So o preco estimado desempata; sem ele, nao se afirma nada.
            if estimated is None:
                return result(DIVERGE, per_unit)
            return result(IGUAL, unit) if _nearer(estimated, unit, per_unit) else result(TOTAL_COMO_UNITARIO, per_unit)
        return result(TOTAL_COMO_UNITARIO, per_unit)
    for value in candidates:
        months = _factor(unit / value, MONTHS)
        if months is not None:
            return result(MENSAL_X_N, value, months)
    for value in candidates:
        if _factor(unit / value, COMMA) is not None:
            return result(VIRGULA_DESLOCADA, value)
    return result(DIVERGE)
