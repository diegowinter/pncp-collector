"""Atributos que tem de bater entre a descricao do PNCP e a linha do PDF (plano do
pipeline, fase 5, entrega 6). Regras puras.

O fornecedor de material nao letal vende produtos vizinhos na mesma faixa de preco:
granada de efeito moral e lacrimogenea, calibre 12 e 37/40 mm, cartucho ativo e inerte de
treino; e o mesmo vale para o micro-onibus de 15+1 e de 20+1 lugares. Numero do item e
preco podem bater e a linha ser de outro produto. Aqui se le, de
cada texto, o que ele AFIRMA sobre alguns atributos; ha conflito quando os dois lados
afirmam e nao tem nada em comum. Texto que nao diz nada sobre o atributo nunca conflita.

Quais atributos valem para cada categoria esta no arquivo dela (`[matching].must_agree`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable

_CALIBRE_NAMED = re.compile(r"\b(?:calibre|cal|car)\b\.?\s*(\d{1,2})(?:[.,]\d)?(?:\s*/\s*(\d{2}))?")
_CALIBRE_MM = re.compile(r"\b(\d{2})(?:[.,]\d)?(?:\s*/\s*(\d{2}))?\s*(?:mm\b|x\s*\d{2}\s*mm\b)")
_GA = re.compile(r"\b(\d{2})\s*ga\b")
_AGENTS = {
    "cs": re.compile(r"\bcs\b|lacrimog"),
    "oc": re.compile(r"\boc\b|pimenta|capsaicina"),
}
_INERT = re.compile(r"\binertes?\b|\bdemo\b|\bde (?:treinamento|treino)\b|\btreina\b")
_ACTIVE = re.compile(r"(?<!principio )(?<!divida )\bativ[oa]s?\b")
_CAPACITY = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(g|gr|gramas|ml)\b")
#: so a forma "15+1": "5 lugares" contra "5 passageiros" (com ou sem o motorista) engana
_SEATS = re.compile(r"\b(\d{1,2})\s*\+\s*([12])\b(?=\s*(?:\(|lugares|passageiros|pessoas|ocupantes))")


def plain(text: str | None) -> str:
    """Minusculas, sem acento, espacos simples."""
    flat = unicodedata.normalize("NFKD", (text or "").lower()).encode("ascii", "ignore").decode()
    return " ".join(flat.split())


def _calibre(text: str) -> frozenset[str]:
    found: set[str] = set()
    for pattern in (_CALIBRE_NAMED, _CALIBRE_MM, _GA):
        for match in pattern.finditer(text):
            found.update(str(int(group)) for group in match.groups() if group)
    return frozenset(found)


def _agent(text: str) -> frozenset[str]:
    return frozenset(name for name, pattern in _AGENTS.items() if pattern.search(text))


def _active(text: str) -> frozenset[str]:
    found = set()
    if _INERT.search(text):
        found.add("inerte")
    if _ACTIVE.search(text):
        found.add("ativo")
    return frozenset(found)


def _capacity(text: str) -> frozenset[str]:
    found = set()
    for number, unit in _CAPACITY.findall(text):
        value = float(number.replace(",", "."))
        found.add(f"{value:g}{'ml' if unit == 'ml' else 'g'}")
    return frozenset(found)


def _seats(text: str) -> frozenset[str]:
    return frozenset(str(int(a) + int(b)) for a, b in _SEATS.findall(text))


#: nome do atributo (o que vai em `[matching].must_agree`) -> o que o texto afirma
EXTRACTORS: dict[str, Callable[[str], frozenset[str]]] = {
    "calibre": _calibre,
    "agente": _agent,
    "ativo_inerte": _active,
    "capacidade": _capacity,
    "lugares": _seats,
}


def values(name: str, text: str | None) -> frozenset[str]:
    return EXTRACTORS[name](plain(text))


def conflicts(a: str | None, b: str | None, names: Iterable[str]) -> list[str]:
    """Atributos de `names` em que os dois textos afirmam coisas sem nada em comum."""
    left, right = plain(a), plain(b)
    out = []
    for name in names:
        one, other = EXTRACTORS[name](left), EXTRACTORS[name](right)
        if one and other and not (one & other):
            out.append(name)
    return out
