"""Conferidor de atributos do codigo do catalogo e tipo de comparacao (plano do pipeline,
fase 6, entregas 4 e 5). Regras puras, sem banco e sem rede.

O item do CATMAT desce ate potencia, portas e cambio ("AUTOMOVEL, TIPO MOTOR: 1.0L,
QUANTIDADE PORTAS: 3, POTENCIA: 61 CV"). Na entrega de 2026-11-29, 19% das linhas tinham
codigo que afirmava o que a descricao desmentia. Aqui se le o que CADA lado afirma sobre
uma lista fixa de atributos; ha contradicao quando os dois afirmam e nao combinam. Lado
que nao diz nada sobre o atributo nunca contradiz. Codigo com contradicao cai para o
generico da classe ("NOME: AUTOMOVEL"): generico certo vale mais que especifico errado.

O tipo de comparacao (sedan, picape cabine dupla, moto ate 160 cc) e o grupo em que faz
sentido comparar preco. Cada categoria lista os dela em `[[comparison_types]]`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import attribute_rules
from .attribute_rules import plain

# --- o que um texto afirma ------------------------------------------------------------

_NUMBER_WORDS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
    "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "quinze": 15, "dezesseis": 16, "vinte": 20,
}  # fmt: skip
_WORDS = "|".join(_NUMBER_WORDS)
_COUNT = rf"(?:(\d{{1,3}})|({_WORDS}))\s*(?:\(\s*[a-z ]+\s*\)\s*)?"

_POWER = re.compile(r"(\d{2,3}(?:[.,]\d{1,2})?)\s*(?:\([a-z ]+\)\s*)?(?:cv|hp|cavalos)\b")
_DOORS = re.compile(_COUNT + r"portas\b")
_SEATS = re.compile(_COUNT + r"(?:lugares|passageiros|ocupantes|pessoas|estudantes|alunos)\b")
_SEATS_PLUS = re.compile(r"\b(\d{1,2})\s*\+\s*([12])\b(?=\s*(?:\(|lugares|passageiros|pessoas|ocupantes))")
_GEAR_ANCHOR = re.compile(r"cambio|transmissao|caixa de (?:marchas|cambio|mudancas?)")
_GEAR_KIND = re.compile(r"(manual|mecanic|automatic|automatizad|cvt)")
_FUELS = {
    "diesel": re.compile(r"\bdiesel\b"),
    "gasolina": re.compile(r"\bgasolina\b"),
    "alcool": re.compile(r"\balcool\b|\betanol\b"),
    "flex": re.compile(r"\bflex\b|bi-?\s?combustivel|biocombustivel|total ?flex|flexpower"),
    "gnv": re.compile(r"\bgnv\b"),
}
_HYBRID = re.compile(r"\bhibrid[oa]s?\b|\bphev\b|\bhev\b")
_ELECTRIC = re.compile(
    r"(?:veiculo|automovel|carro|moto|motocicleta|motor|propulsao|caminhao|onibus|van|furgao|utilitario|tracao)s?"
    r" (?:100% |totalmente |puramente )?eletric[oa]s?\b|100% eletric|\beletric[oa] a bateria"
)
_TRACTION = re.compile(r"\b([468])\s*x\s*([24])\b")
_CC = re.compile(r"\b(\d{1,2}[.,]\d{3}|\d{2,4})\s*(?:cc\b|cm3|cm\b|cilindradas?\b)")
_LITERS = re.compile(
    r"(?:motor(?:izacao)?|cilindrada)\b[^.;:]{0,25}?\b(\d[.,]\d)\b(?!\s*(?:m\b|mm|kg|ton|cv))"
    r"|\b(\d[.,]\d)\s*(?:l\b|litros?\b|turbo|flex\b|16v|12v|8v|tsi|mpi)"
)
_CAB = re.compile(r"cabine?s?\s+(simples|dupla|estendida)|\b(cd|cs)\b(?= 4x)")
_YEAR = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
_FORM = re.compile(r"\b(spray|gel|espuma|jato)\b")


def _number(text: str) -> float:
    return float(text.replace(".", "").replace(",", ".")) if re.fullmatch(r"\d{1,2}[.,]\d{3}", text) else float(text.replace(",", "."))


def _counts(pattern: re.Pattern[str], text: str) -> set[int]:
    found = set()
    for digits, word in pattern.findall(text):
        found.add(int(digits) if digits else _NUMBER_WORDS[word])
    return found


def _power(text: str) -> frozenset[float]:
    return frozenset(float(v.replace(",", ".")) for v in _POWER.findall(text))


def _doors(text: str) -> frozenset[str]:
    # 4 e 5 portas e o mesmo carro (a tampa traseira conta ou nao); 2 e 3 tambem
    return frozenset("2" if n <= 3 else "4" for n in _counts(_DOORS, text) if 2 <= n <= 5)


def _seats(text: str) -> frozenset[float]:
    found = {float(int(a) + int(b)) for a, b in _SEATS_PLUS.findall(text)}
    found.update(float(n) for n in _counts(_SEATS, text) if 1 < n <= 130)
    return frozenset(found)


def _gear(text: str) -> frozenset[str]:
    found = set()
    for anchor in _GEAR_ANCHOR.finditer(text):
        window = text[anchor.start() : anchor.end() + 60]
        for kind in _GEAR_KIND.findall(window):
            found.add("manual" if kind in ("manual", "mecanic") else "automatico")
    return frozenset(found)


def _fuel(text: str) -> frozenset[str]:
    found = {name for name, pattern in _FUELS.items() if pattern.search(text)}
    if "flex" in found or {"gasolina", "alcool"} <= found:
        found |= {"flex", "gasolina", "alcool"}
    return frozenset(found)


def _propulsion(text: str) -> frozenset[str]:
    if _HYBRID.search(text):
        return frozenset({"hibrido"})
    if _ELECTRIC.search(text):
        return frozenset({"eletrico"})
    return frozenset({"combustao"}) if _fuel(text) else frozenset()


def _traction(text: str) -> frozenset[str]:
    return frozenset(f"{a}x{b}" for a, b in _TRACTION.findall(text))


def _displacement(text: str) -> frozenset[float]:
    found = set()
    for value in _CC.findall(text):
        number = _number(value)
        if 49 <= number <= 16000:
            found.add(number)
    for a, b in _LITERS.findall(text):
        found.add(float((a or b).replace(",", ".")) * 1000)
    return frozenset(found)


def _cab(text: str) -> frozenset[str]:
    names = {"cd": "dupla", "cs": "simples"}
    return frozenset(a or names[b] for a, b in _CAB.findall(text))


def _form(text: str) -> frozenset[str]:
    return frozenset(_FORM.findall(text))


def _near(tolerance: float) -> Callable[[frozenset[float], frozenset[float]], bool]:
    """Numeros combinam quando algum par difere ate `tolerance` (fracao do maior)."""

    def agree(a: frozenset[float], b: frozenset[float]) -> bool:
        return any(abs(x - y) <= tolerance * max(x, y) for x in a for y in b)

    return agree


def _within(units: float) -> Callable[[frozenset[float], frozenset[float]], bool]:
    def agree(a: frozenset[float], b: frozenset[float]) -> bool:
        return any(abs(x - y) <= units for x in a for y in b)

    return agree


def _overlap(a: frozenset[Any], b: frozenset[Any]) -> bool:
    return bool(a & b)


@dataclass(frozen=True)
class Attribute:
    extract: Callable[[str], frozenset[Any]]
    agree: Callable[[frozenset[Any], frozenset[Any]], bool] = _overlap


#: nome (o que vai em `[catalog].attributes`) -> como ler e como comparar
ATTRIBUTES: dict[str, Attribute] = {
    "potencia": Attribute(_power, _near(0.05)),
    "portas": Attribute(_doors),
    "lugares": Attribute(_seats, _within(1)),
    "cambio": Attribute(_gear),
    "combustivel": Attribute(_fuel),
    "propulsao": Attribute(_propulsion),
    "tracao": Attribute(_traction),
    "cilindrada": Attribute(_displacement, _near(0.10)),
    "cabine": Attribute(_cab),
    "forma": Attribute(_form),
    **{name: Attribute(extract) for name, extract in attribute_rules.EXTRACTORS.items() if name != "lugares"},
}
YEAR = "ano"  # atributo so do catalogo: ano de fabricacao fixo e antigo
TYPE = "tipo"  # o tipo de comparacao dos dois lados
KNOWN = frozenset(ATTRIBUTES) | {YEAR, TYPE}

# --- o item do catalogo ---------------------------------------------------------------

_KEY = re.compile(r"(?:^|,)\s*([a-z][a-z0-9 /.\-]{2,45}?)\s*:")
_FIRST_INT = re.compile(r"^\D{0,12}(\d{1,3})\b")
_BARE_NUMBER = re.compile(r"\d{2,3}(?:[.,]\d)?")


def item_fields(description: str | None) -> dict[str, str]:
    """"AUTOMOVEL, TIPO MOTOR: 1.0L , QUANTIDADE PORTAS: 3" -> {"tipo motor": "1.0l", ...}.
    Texto ja sem acento e em minusculas. A chave repetida fica com os valores juntos."""
    text = plain(description)
    marks = list(_KEY.finditer(text))
    fields: dict[str, str] = {}
    for position, mark in enumerate(marks):
        end = marks[position + 1].start() if position + 1 < len(marks) else len(text)
        value = text[mark.end() : end].strip(" ,")
        key = mark.group(1).strip()
        fields[key] = f"{fields[key]} / {value}" if key in fields else value
    return fields


def is_generic(description: str | None, class_name: str | None = None) -> bool:
    """O item generico da classe: "NOME: AUTOMOVEL", ou so o nome dela."""
    fields = item_fields(description)
    if set(fields) == {"nome"}:
        return True
    return not fields and bool(class_name) and plain(description) == plain(class_name)


def item_claims(description: str | None, names: Iterable[str]) -> dict[str, frozenset[Any]]:
    """O que o item do catalogo afirma. Le o texto livre como o da descricao e, alem
    disso, o numero solto dos campos que o catalogo nomeia ("POTENCIA: 85")."""
    text = plain(description)
    fields = item_fields(description)
    claims: dict[str, frozenset[Any]] = {}
    for name in names:
        if name in ATTRIBUTES:
            claims[name] = ATTRIBUTES[name].extract(text)
    if "potencia" in claims and not claims["potencia"]:
        for key, value in fields.items():
            if key.startswith("potencia") and " cc" not in value:
                found = _BARE_NUMBER.search(value)
                if found:
                    claims["potencia"] = frozenset({float(found.group().replace(",", "."))})
    if "portas" in claims and not claims["portas"]:
        value = fields.get("quantidade portas", "")
        found = _FIRST_INT.search(value)
        if found and len(re.findall(r"\d+", value)) == 1 and 2 <= int(found.group(1)) <= 5:
            claims["portas"] = frozenset({"2" if int(found.group(1)) <= 3 else "4"})
    if "lugares" in claims and not claims["lugares"]:
        for key, value in fields.items():
            if "passageiro" in key or key in ("quantidade lugares", "capacidade pessoas", "lotacao"):
                found = _FIRST_INT.search(value)
                if found and 1 < int(found.group(1)) <= 130:
                    claims["lugares"] = frozenset({float(found.group(1))})
    if "cambio" in claims and not claims["cambio"]:
        for key, value in fields.items():
            if "cambio" in key or key == "transmissao":
                kinds = _GEAR_KIND.findall(value)
                claims["cambio"] = frozenset("manual" if k in ("manual", "mecanic") else "automatico" for k in kinds)
    if "cilindrada" in claims and not claims["cilindrada"]:
        motor = re.search(r"\b(\d[.,]\d)\b", fields.get("tipo motor", ""))
        if motor:
            claims["cilindrada"] = frozenset({float(motor.group(1).replace(",", ".")) * 1000})
    return claims


MINIMUM_SLACK = 0.05
_MINIMUM_KEYS = {"potencia": "potencia", "cilindrada": "cilindrada"}


def item_minimums(description: str | None) -> frozenset[str]:
    """Atributos que o item do catalogo da como MINIMO ("POTENCIA: MINIMA 65 CV"): ai a
    descricao so contradiz se ficar abaixo dele. Um carro de 75 cv atende "minimo 65"."""
    found = set()
    for key, value in item_fields(description).items():
        for name, start in _MINIMUM_KEYS.items():
            if key.startswith(start) and ("minim" in key or "minim" in value or "superior" in value):
                found.add(name)
    return frozenset(found)


def fixed_old_year(description: str | None, newest_old: int) -> int | None:
    """Ano de fabricacao que o item do catalogo fixa, se for `newest_old` ou anterior
    ("ANO/MODELO: 2005"). O codigo serve para um carro daquele ano, nao para o zero km."""
    for key, value in item_fields(description).items():
        if key.startswith("ano") or key == "fabricacao":
            years = [int(y) for y in _YEAR.findall(value)]
            if years and max(years) <= newest_old:
                return max(years)
    return None


# --- tipo de comparacao ---------------------------------------------------------------


@dataclass(frozen=True)
class ComparisonType:
    """Um tipo de `[[comparison_types]]`. Vale o primeiro, na ordem do arquivo, em que
    `pattern` bate na descricao (sem acento) e `unless` nao bate; `classes` sao as
    classes do catalogo que, sozinhas, ja dizem o tipo (quando o texto nao diz)."""

    name: str
    pattern: re.Pattern[str] | None = None
    unless: re.Pattern[str] | None = None
    classes: tuple[int, ...] = ()  # a primeira e a do codigo generico do tipo
    below_cc: float | None = None  # so vale se a cilindrada lida for ate este valor
    above_cc: float | None = None  # ou acima deste
    #: familia do tipo ("picape" para as picapes). O tipo de nome igual ao da familia e o
    #: generico dela e combina com qualquer outro da familia
    group: str | None = None

    @property
    def family(self) -> str:
        return self.group or self.name

    @property
    def first_class(self) -> int | None:
        return self.classes[0] if self.classes else None


def compile_types(rows: Sequence[Mapping[str, Any]]) -> tuple[ComparisonType, ...]:
    out = []
    for row in rows:
        out.append(
            ComparisonType(
                name=row["name"],
                pattern=_compile(row.get("pattern")),
                unless=_compile(row.get("unless")),
                classes=tuple(row.get("classes") or ()),
                below_cc=row.get("below_cc"),
                above_cc=row.get("above_cc"),
                group=row.get("group"),
            )
        )
    return tuple(out)


def _compile(pattern: str | None) -> re.Pattern[str] | None:
    # os arquivos de categoria usam a sintaxe do Postgres: `\y` e fronteira de palavra
    return re.compile(pattern.replace(r"\y", r"\b")) if pattern else None


def types_agree(a: str | None, b: str | None, types: Sequence[ComparisonType]) -> bool:
    """Dois tipos combinam se sao o mesmo, ou da mesma familia sendo um deles o generico
    dela ("picape" com "picape_cabine_dupla"). Tipo ausente combina com tudo."""
    if not a or not b or a == b:
        return True
    family = {kind.name: kind.family for kind in types}
    if family.get(a, a) != family.get(b, b):
        return False
    return a == family.get(a, a) or b == family.get(b, b)


def _cc_fits(kind: ComparisonType, text: str) -> bool:
    if kind.below_cc is None and kind.above_cc is None:
        return True
    values = _displacement(text)
    if not values:
        return False
    value = min(values)
    if kind.below_cc is not None and value > kind.below_cc:
        return False
    return kind.above_cc is None or value > kind.above_cc


def type_from_text(text: str | None, types: Sequence[ComparisonType]) -> str | None:
    """O tipo que o TEXTO afirma (so o comeco dele: o resto lista acessorios)."""
    flat = plain(text)[:TYPE_WINDOW]
    for kind in types:
        if kind.pattern is not None and kind.pattern.search(flat) and not (kind.unless and kind.unless.search(flat)) and _cc_fits(kind, plain(text)):
            return kind.name
    return None


def type_from_class(class_code: int | None, types: Sequence[ComparisonType]) -> str | None:
    if class_code is None:
        return None
    for kind in types:
        if class_code in kind.classes:
            return kind.name
    return None


TYPE_WINDOW = 400


def comparison_type(texts: Sequence[str | None], class_code: int | None, types: Sequence[ComparisonType], fallback: str | None = None) -> str | None:
    """Tipo de comparacao de uma descricao: o primeiro texto que afirma um tipo (a
    especifica antes do PNCP), senao o da classe do codigo, senao `fallback`."""
    for text in texts:
        found = type_from_text(text, types)
        if found:
            return found
    return type_from_class(class_code, types) or fallback


# --- a conferencia --------------------------------------------------------------------

OLD_AFTER_YEARS = 3


def old_year_limit(this_year: int) -> int:
    """O ano mais novo que ainda conta como "antigo" quando o catalogo o fixa."""
    return this_year - OLD_AFTER_YEARS


@dataclass(frozen=True)
class CatalogItem:
    code: int
    class_code: int
    class_name: str
    description: str
    tipo: str = "material"
    context: str = ""  # o contexto da classe (grupo do catalogo), para a linha publicada


@dataclass(frozen=True)
class Rules:
    """O que a categoria manda conferir: `[catalog]` e `[[comparison_types]]` do arquivo
    dela, mais o ano a partir do qual o catalogo "fixa ano antigo"."""

    names: tuple[str, ...] = ()
    types: tuple[ComparisonType, ...] = ()
    fallback: str | None = None
    blocked: frozenset[int] = frozenset()
    newest_old_year: int | None = None


@dataclass(frozen=True)
class Profile:
    """Um item do catalogo ja lido: o que afirma, o tipo dele, se e o generico da classe."""

    item: CatalogItem
    claims: Mapping[str, frozenset[Any]]
    kind: str | None
    old_year: int | None
    generic: bool
    minimums: frozenset[str] = frozenset()


def _after_name(item_description: str | None, class_name: str) -> str:
    text = item_description or ""
    return text[len(class_name) :].lstrip(" ,") if plain(text).startswith(plain(class_name)) else text


def profile(item: CatalogItem, rules: Rules) -> Profile:
    text = f"{item.class_name}, {_after_name(item.description, item.class_name)}" if item.class_name else item.description
    return Profile(
        item=item,
        claims=item_claims(item.description, rules.names),
        kind=type_from_text(text, rules.types) or type_from_class(item.class_code, rules.types),
        old_year=fixed_old_year(item.description, rules.newest_old_year) if rules.newest_old_year is not None else None,
        generic=is_generic(item.description, item.class_name),
        minimums=item_minimums(item.description),
    )


@dataclass(frozen=True)
class Reading:
    """Uma descricao ja lida: o texto sem acento, o que afirma e o tipo que afirma."""

    text: str
    claims: Mapping[str, frozenset[Any]]
    kind: str | None


def read(description: str | None, rules: Rules) -> Reading:
    text = plain(description)
    claims = {name: ATTRIBUTES[name].extract(text) for name in rules.names if name in ATTRIBUTES}
    return Reading(text, claims, type_from_text(description, rules.types))


def _also(reading: Reading, offered: str | None, types: Sequence[ComparisonType]) -> bool:
    """A descricao tambem afirma o tipo do codigo ("tipo hatch ou seda")?"""
    flat = reading.text[:TYPE_WINDOW]
    return any(k.name == offered and k.pattern is not None and k.pattern.search(flat) and not (k.unless and k.unless.search(flat)) for k in types)


def clashes(reading: Reading, candidate: Profile, rules: Rules) -> list[str]:
    """Atributos em que o item do catalogo contradiz a descricao, na ordem de
    `rules.names`. Lista vazia = o codigo pode valer."""
    out = []
    for name in rules.names:
        if name == YEAR:
            if candidate.old_year is not None and str(candidate.old_year) not in reading.text:
                out.append(YEAR)
        elif name == TYPE:
            if not types_agree(reading.kind, candidate.kind, rules.types) and not _also(reading, candidate.kind, rules.types):
                out.append(TYPE)
        else:
            mine, theirs = reading.claims.get(name) or frozenset(), candidate.claims.get(name) or frozenset()
            if mine and theirs and not _agree(name, mine, theirs, candidate):
                out.append(name)
    return out


def _agree(name: str, mine: frozenset[Any], theirs: frozenset[Any], candidate: Profile) -> bool:
    if name in candidate.minimums:
        return max(mine) >= min(theirs) * (1 - MINIMUM_SLACK)
    return ATTRIBUTES[name].agree(mine, theirs)


def agreements(reading: Reading, candidate: Profile) -> int:
    """Em quantos atributos os dois lados afirmam e combinam."""
    total = 0
    for name, theirs in candidate.claims.items():
        mine = reading.claims.get(name) or frozenset()
        if mine and theirs and _agree(name, mine, theirs, candidate):
            total += 1
    return total


def check_code(description: str | None, item: CatalogItem, rules: Rules) -> list[str]:
    """A conferencia de um codigo so: o que o item contradiz na descricao."""
    return clashes(read(description, rules), profile(item, rules), rules)


# --- escolha do codigo ----------------------------------------------------------------

KEPT, GENERIC, NONE, UNCHECKED = "mantido", "generico", "sem_codigo", "nao_conferido"


@dataclass(frozen=True)
class CodeChoice:
    """O codigo que vale para uma descricao e como se chegou a ele.

    how: `mantido` (o codigo proposto passou na conferencia), `generico` (o generico da
    classe do tipo), `sem_codigo` (nao ha generico para o tipo) ou `nao_conferido` (o
    codigo proposto nao e da familia: fica como esta, `item` vazio). `dropped`: o que
    derrubou o codigo proposto.

    Nao ha escolha de outro codigo especifico por regra: medido em 2026-12-08, o item
    "sem contradicao e com mais atributos confirmados" dava "veiculo transporte animal"
    a uma ambulancia e carro eletrico a um hibrido. Codigo especifico novo e do modelo
    (`code_prompt`), e passa por esta mesma conferencia."""

    item: CatalogItem | None
    how: str
    kind: str | None
    dropped: tuple[str, ...] = ()
    agreed: int = 0


class Family:
    """Os itens do catalogo da familia de uma categoria, ja lidos, para conferir e
    escolher codigo. Montado uma vez por rodada."""

    def __init__(self, items: Iterable[CatalogItem], rules: Rules) -> None:
        self.rules = rules
        self.profiles = {item.code: profile(item, rules) for item in items}
        self._generic: dict[int, Profile] = {}
        for candidate in sorted(self.profiles.values(), key=lambda p: p.item.code):
            if candidate.generic:
                self._generic.setdefault(candidate.item.class_code, candidate)

    def generic_for(self, kind: str | None, class_code: int | None = None) -> Profile | None:
        """O generico do tipo: o da primeira classe do tipo que tem item generico; sem
        ela, o do tipo generico da familia ("sedan" usa o de "automovel"); sem tipo, o
        da classe do codigo proposto."""
        by_name = {known.name: known for known in self.rules.types}
        known = by_name.get(kind or "")
        for candidate in (known, by_name.get(known.family) if known else None):
            for code in candidate.classes if candidate else ():
                if code in self._generic:
                    return self._generic[code]
        return self._generic.get(class_code) if class_code is not None else None

    def check(self, description: str | None, code: int | None) -> list[str] | None:
        """Contradicoes do codigo com a descricao; None se o codigo nao e da familia."""
        candidate = self.profiles.get(code) if code is not None else None
        return None if candidate is None else clashes(read(description, self.rules), candidate, self.rules)

    def kind_of(self, texts: Sequence[str | None], class_code: int | None = None) -> str | None:
        return comparison_type(texts, class_code, self.rules.types, self.rules.fallback)

    def choose(self, description: str | None, proposed: int | None = None, texts: Sequence[str | None] = ()) -> CodeChoice:
        """O codigo de uma descricao. `proposed`: o que o pacote, o modelo ou a etapa
        automatica apontaram. `texts`: outros textos do mesmo item (o do PNCP) que so
        servem para dizer o tipo quando a descricao nao diz."""
        reading = read(description, self.rules)
        current = self.profiles.get(proposed) if proposed is not None else None
        kind = reading.kind
        for text in texts:
            kind = kind or type_from_text(text, self.rules.types)
        kind = kind or (current.kind if current else None) or self.rules.fallback
        if proposed is not None and current is None:
            # codigo de fora da familia (ou categoria sem familia): nao ha o que conferir
            return CodeChoice(None, UNCHECKED, kind)
        dropped: tuple[str, ...] = ()
        if current is not None:
            dropped = tuple(clashes(reading, current, self.rules))
            if current.item.code in self.rules.blocked:
                dropped = dropped or ("bloqueado",)
            if not dropped:
                return CodeChoice(current.item, KEPT, kind, agreed=agreements(reading, current))
        generic = self.generic_for(kind, current.item.class_code if current else None)
        if generic is not None:
            return CodeChoice(generic.item, GENERIC, kind, dropped)
        return CodeChoice(None, NONE, kind, dropped)


# --- trava da descricao enriquecida ---------------------------------------------------

_NUMBER = re.compile(r"\d{2,3}(?:[.,]\d)?")


def item_fields(description: str | None) -> dict[str, str]:
    """"AUTOMOVEL, TIPO MOTOR: 1.0L , QUANTIDADE PORTAS: 3" -> {"tipo motor": "1.0l", ...}.
    Texto ja sem acento e em minusculas. A chave repetida fica com os valores juntos."""
    text = plain(description)
    marks = list(_KEY.finditer(text))
    fields: dict[str, str] = {}
    for position, mark in enumerate(marks):
        end = marks[position + 1].start() if position + 1 < len(marks) else len(text)
        value = text[mark.end() : end].strip(" ,")
        key = mark.group(1).strip()
        fields[key] = f"{fields[key]} / {value}" if key in fields else value
    return fields


def is_generic(description: str | None, class_name: str | None = None) -> bool:
    """O item generico da classe: "NOME: AUTOMOVEL", ou so o nome dela."""
    fields = item_fields(description)
    if set(fields) == {"nome"}:
        return True
    return not fields and bool(class_name) and plain(description) == plain(class_name)


def item_claims(description: str | None, names: Iterable[str]) -> dict[str, frozenset[Any]]:
    """O que o item do catalogo afirma. Le o texto livre como o da descricao e, alem
    disso, o numero solto dos campos que o catalogo nomeia ("POTENCIA: 85")."""
    text = plain(description)
    fields = item_fields(description)
    claims: dict[str, frozenset[Any]] = {}
    for name in names:
        if name in ATTRIBUTES:
            claims[name] = ATTRIBUTES[name].extract(text)
    if "potencia" in claims and not claims["potencia"]:
        for key, value in fields.items():
            if key.startswith("potencia") and " cc" not in value:
                found = _BARE_NUMBER.search(value)
                if found:
                    claims["potencia"] = frozenset({float(found.group().replace(",", "."))})
    if "portas" in claims and not claims["portas"]:
        value = fields.get("quantidade portas", "")
        found = _FIRST_INT.search(value)
        if found and len(re.findall(r"\d+", value)) == 1 and 2 <= int(found.group(1)) <= 5:
            claims["portas"] = frozenset({"2" if int(found.group(1)) <= 3 else "4"})
    if "lugares" in claims and not claims["lugares"]:
        for key, value in fields.items():
            if "passageiro" in key or key in ("quantidade lugares", "capacidade pessoas", "lotacao"):
                found = _FIRST_INT.search(value)
                if found and 1 < int(found.group(1)) <= 130:
                    claims["lugares"] = frozenset({float(found.group(1))})
    if "cambio" in claims and not claims["cambio"]:
        for key, value in fields.items():
            if "cambio" in key or key == "transmissao":
                kinds = _GEAR_KIND.findall(value)
                claims["cambio"] = frozenset("manual" if k in ("manual", "mecanic") else "automatico" for k in kinds)
    if "cilindrada" in claims and not claims["cilindrada"]:
        motor = re.search(r"\b(\d[.,]\d)\b", fields.get("tipo motor", ""))
        if motor:
            claims["cilindrada"] = frozenset({float(motor.group(1).replace(",", ".")) * 1000})
    return claims


MINIMUM_SLACK = 0.05
_MINIMUM_KEYS = {"potencia": "potencia", "cilindrada": "cilindrada"}


def item_minimums(description: str | None) -> frozenset[str]:
    """Atributos que o item do catalogo da como MINIMO ("POTENCIA: MINIMA 65 CV"): ai a
    descricao so contradiz se ficar abaixo dele. Um carro de 75 cv atende "minimo 65"."""
    found = set()
    for key, value in item_fields(description).items():
        for name, start in _MINIMUM_KEYS.items():
            if key.startswith(start) and ("minim" in key or "minim" in value or "superior" in value):
                found.add(name)
    return frozenset(found)


def fixed_old_year(description: str | None, newest_old: int) -> int | None:
    """Ano de fabricacao que o item do catalogo fixa, se for `newest_old` ou anterior
    ("ANO/MODELO: 2005"). O codigo serve para um carro daquele ano, nao para o zero km."""
    for key, value in item_fields(description).items():
        if key.startswith("ano") or key == "fabricacao":
            years = [int(y) for y in _YEAR.findall(value)]
            if years and max(years) <= newest_old:
                return max(years)
    return None


# --- tipo de comparacao ---------------------------------------------------------------


@dataclass(frozen=True)
class ComparisonType:
    """Um tipo de `[[comparison_types]]`. Vale o primeiro, na ordem do arquivo, em que
    `pattern` bate na descricao (sem acento) e `unless` nao bate; `classes` sao as
    classes do catalogo que, sozinhas, ja dizem o tipo (quando o texto nao diz)."""

    name: str
    pattern: re.Pattern[str] | None = None
    unless: re.Pattern[str] | None = None
    classes: tuple[int, ...] = ()  # a primeira e a do codigo generico do tipo
    below_cc: float | None = None  # so vale se a cilindrada lida for ate este valor
    above_cc: float | None = None  # ou acima deste
    #: familia do tipo ("picape" para as picapes). O tipo de nome igual ao da familia e o
    #: generico dela e combina com qualquer outro da familia
    group: str | None = None

    @property
    def family(self) -> str:
        return self.group or self.name

    @property
    def first_class(self) -> int | None:
        return self.classes[0] if self.classes else None


def compile_types(rows: Sequence[Mapping[str, Any]]) -> tuple[ComparisonType, ...]:
    out = []
    for row in rows:
        out.append(
            ComparisonType(
                name=row["name"],
                pattern=_compile(row.get("pattern")),
                unless=_compile(row.get("unless")),
                classes=tuple(row.get("classes") or ()),
                below_cc=row.get("below_cc"),
                above_cc=row.get("above_cc"),
                group=row.get("group"),
            )
        )
    return tuple(out)


def _compile(pattern: str | None) -> re.Pattern[str] | None:
    # os arquivos de categoria usam a sintaxe do Postgres: `\y` e fronteira de palavra
    return re.compile(pattern.replace(r"\y", r"\b")) if pattern else None


def types_agree(a: str | None, b: str | None, types: Sequence[ComparisonType]) -> bool:
    """Dois tipos combinam se sao o mesmo, ou da mesma familia sendo um deles o generico
    dela ("picape" com "picape_cabine_dupla"). Tipo ausente combina com tudo."""
    if not a or not b or a == b:
        return True
    family = {kind.name: kind.family for kind in types}
    if family.get(a, a) != family.get(b, b):
        return False
    return a == family.get(a, a) or b == family.get(b, b)


def _cc_fits(kind: ComparisonType, text: str) -> bool:
    if kind.below_cc is None and kind.above_cc is None:
        return True
    values = _displacement(text)
    if not values:
        return False
    value = min(values)
    if kind.below_cc is not None and value > kind.below_cc:
        return False
    return kind.above_cc is None or value > kind.above_cc


def type_from_text(text: str | None, types: Sequence[ComparisonType]) -> str | None:
    """O tipo que o TEXTO afirma (so o comeco dele: o resto lista acessorios)."""
    flat = plain(text)[:TYPE_WINDOW]
    for kind in types:
        if kind.pattern is not None and kind.pattern.search(flat) and not (kind.unless and kind.unless.search(flat)) and _cc_fits(kind, plain(text)):
            return kind.name
    return None


def type_from_class(class_code: int | None, types: Sequence[ComparisonType]) -> str | None:
    if class_code is None:
        return None
    for kind in types:
        if class_code in kind.classes:
            return kind.name
    return None


TYPE_WINDOW = 400


def comparison_type(texts: Sequence[str | None], class_code: int | None, types: Sequence[ComparisonType], fallback: str | None = None) -> str | None:
    """Tipo de comparacao de uma descricao: o primeiro texto que afirma um tipo (a
    especifica antes do PNCP), senao o da classe do codigo, senao `fallback`."""
    for text in texts:
        found = type_from_text(text, types)
        if found:
            return found
    return type_from_class(class_code, types) or fallback


# --- a conferencia --------------------------------------------------------------------

OLD_AFTER_YEARS = 3


def old_year_limit(this_year: int) -> int:
    """O ano mais novo que ainda conta como "antigo" quando o catalogo o fixa."""
    return this_year - OLD_AFTER_YEARS


@dataclass(frozen=True)
class CatalogItem:
    code: int
    class_code: int
    class_name: str
    description: str
    tipo: str = "material"
    context: str = ""  # o contexto da classe (grupo do catalogo), para a linha publicada


@dataclass(frozen=True)
class Rules:
    """O que a categoria manda conferir: `[catalog]` e `[[comparison_types]]` do arquivo
    dela, mais o ano a partir do qual o catalogo "fixa ano antigo"."""

    names: tuple[str, ...] = ()
    types: tuple[ComparisonType, ...] = ()
    fallback: str | None = None
    blocked: frozenset[int] = frozenset()
    newest_old_year: int | None = None


@dataclass(frozen=True)
class Profile:
    """Um item do catalogo ja lido: o que afirma, o tipo dele, se e o generico da classe."""

    item: CatalogItem
    claims: Mapping[str, frozenset[Any]]
    kind: str | None
    old_year: int | None
    generic: bool
    minimums: frozenset[str] = frozenset()


def _after_name(item_description: str | None, class_name: str) -> str:
    text = item_description or ""
    return text[len(class_name) :].lstrip(" ,") if plain(text).startswith(plain(class_name)) else text


def profile(item: CatalogItem, rules: Rules) -> Profile:
    text = f"{item.class_name}, {_after_name(item.description, item.class_name)}" if item.class_name else item.description
    return Profile(
        item=item,
        claims=item_claims(item.description, rules.names),
        kind=type_from_text(text, rules.types) or type_from_class(item.class_code, rules.types),
        old_year=fixed_old_year(item.description, rules.newest_old_year) if rules.newest_old_year is not None else None,
        generic=is_generic(item.description, item.class_name),
        minimums=item_minimums(item.description),
    )


@dataclass(frozen=True)
class Reading:
    """Uma descricao ja lida: o texto sem acento, o que afirma e o tipo que afirma."""

    text: str
    claims: Mapping[str, frozenset[Any]]
    kind: str | None


def read(description: str | None, rules: Rules) -> Reading:
    text = plain(description)
    claims = {name: ATTRIBUTES[name].extract(text) for name in rules.names if name in ATTRIBUTES}
    return Reading(text, claims, type_from_text(description, rules.types))


def _also(reading: Reading, offered: str | None, types: Sequence[ComparisonType]) -> bool:
    """A descricao tambem afirma o tipo do codigo ("tipo hatch ou seda")?"""
    flat = reading.text[:TYPE_WINDOW]
    return any(k.name == offered and k.pattern is not None and k.pattern.search(flat) and not (k.unless and k.unless.search(flat)) for k in types)


def clashes(reading: Reading, candidate: Profile, rules: Rules) -> list[str]:
    """Atributos em que o item do catalogo contradiz a descricao, na ordem de
    `rules.names`. Lista vazia = o codigo pode valer."""
    out = []
    for name in rules.names:
        if name == YEAR:
            if candidate.old_year is not None and str(candidate.old_year) not in reading.text:
                out.append(YEAR)
        elif name == TYPE:
            if not types_agree(reading.kind, candidate.kind, rules.types) and not _also(reading, candidate.kind, rules.types):
                out.append(TYPE)
        else:
            mine, theirs = reading.claims.get(name) or frozenset(), candidate.claims.get(name) or frozenset()
            if mine and theirs and not _agree(name, mine, theirs, candidate):
                out.append(name)
    return out


def _agree(name: str, mine: frozenset[Any], theirs: frozenset[Any], candidate: Profile) -> bool:
    if name in candidate.minimums:
        return max(mine) >= min(theirs) * (1 - MINIMUM_SLACK)
    return ATTRIBUTES[name].agree(mine, theirs)


def agreements(reading: Reading, candidate: Profile) -> int:
    """Em quantos atributos os dois lados afirmam e combinam."""
    total = 0
    for name, theirs in candidate.claims.items():
        mine = reading.claims.get(name) or frozenset()
        if mine and theirs and _agree(name, mine, theirs, candidate):
            total += 1
    return total


def check_code(description: str | None, item: CatalogItem, rules: Rules) -> list[str]:
    """A conferencia de um codigo so: o que o item contradiz na descricao."""
    return clashes(read(description, rules), profile(item, rules), rules)


# --- escolha do codigo ----------------------------------------------------------------

KEPT, GENERIC, NONE, UNCHECKED = "mantido", "generico", "sem_codigo", "nao_conferido"


@dataclass(frozen=True)
class CodeChoice:
    """O codigo que vale para uma descricao e como se chegou a ele.

    how: `mantido` (o codigo proposto passou na conferencia), `generico` (o generico da
    classe do tipo), `sem_codigo` (nao ha generico para o tipo) ou `nao_conferido` (o
    codigo proposto nao e da familia: fica como esta, `item` vazio). `dropped`: o que
    derrubou o codigo proposto.

    Nao ha escolha de outro codigo especifico por regra: medido em 2026-12-08, o item
    "sem contradicao e com mais atributos confirmados" dava "veiculo transporte animal"
    a uma ambulancia e carro eletrico a um hibrido. Codigo especifico novo e do modelo
    (`code_prompt`), e passa por esta mesma conferencia."""

    item: CatalogItem | None
    how: str
    kind: str | None
    dropped: tuple[str, ...] = ()
    agreed: int = 0


class Family:
    """Os itens do catalogo da familia de uma categoria, ja lidos, para conferir e
    escolher codigo. Montado uma vez por rodada."""

    def __init__(self, items: Iterable[CatalogItem], rules: Rules) -> None:
        self.rules = rules
        self.profiles = {item.code: profile(item, rules) for item in items}
        self._generic: dict[int, Profile] = {}
        for candidate in sorted(self.profiles.values(), key=lambda p: p.item.code):
            if candidate.generic:
                self._generic.setdefault(candidate.item.class_code, candidate)

    def generic_for(self, kind: str | None, class_code: int | None = None) -> Profile | None:
        """O generico do tipo: o da primeira classe do tipo que tem item generico; sem
        ela, o do tipo generico da familia ("sedan" usa o de "automovel"); sem tipo, o
        da classe do codigo proposto."""
        by_name = {known.name: known for known in self.rules.types}
        known = by_name.get(kind or "")
        for candidate in (known, by_name.get(known.family) if known else None):
            for code in candidate.classes if candidate else ():
                if code in self._generic:
                    return self._generic[code]
        return self._generic.get(class_code) if class_code is not None else None

    def check(self, description: str | None, code: int | None) -> list[str] | None:
        """Contradicoes do codigo com a descricao; None se o codigo nao e da familia."""
        candidate = self.profiles.get(code) if code is not None else None
        return None if candidate is None else clashes(read(description, self.rules), candidate, self.rules)

    def kind_of(self, texts: Sequence[str | None], class_code: int | None = None) -> str | None:
        return comparison_type(texts, class_code, self.rules.types, self.rules.fallback)

    def choose(self, description: str | None, proposed: int | None = None, texts: Sequence[str | None] = ()) -> CodeChoice:
        """O codigo de uma descricao. `proposed`: o que o pacote, o modelo ou a etapa
        automatica apontaram. `texts`: outros textos do mesmo item (o do PNCP) que so
        servem para dizer o tipo quando a descricao nao diz."""
        reading = read(description, self.rules)
        current = self.profiles.get(proposed) if proposed is not None else None
        kind = reading.kind
        for text in texts:
            kind = kind or type_from_text(text, self.rules.types)
        kind = kind or (current.kind if current else None) or self.rules.fallback
        if proposed is not None and current is None:
            # codigo de fora da familia (ou categoria sem familia): nao ha o que conferir
            return CodeChoice(None, UNCHECKED, kind)
        dropped: tuple[str, ...] = ()
        if current is not None:
            dropped = tuple(clashes(reading, current, self.rules))
            if current.item.code in self.rules.blocked:
                dropped = dropped or ("bloqueado",)
            if not dropped:
                return CodeChoice(current.item, KEPT, kind, agreed=agreements(reading, current))
        generic = self.generic_for(kind, current.item.class_code if current else None)
        if generic is not None:
            return CodeChoice(generic.item, GENERIC, kind, dropped)
        return CodeChoice(None, NONE, kind, dropped)


# --- trava da descricao enriquecida ---------------------------------------------------

_CUT = re.compile(r"(\.\.\.|…|[,;:(\-/]|\b(?:de|da|do|com|e|para|em|a|o|ou|no|na|por)|\"\s*,?)\s*$")


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
#: atributos de palavra (nao de numero) que a enriquecida nao pode afirmar sozinha
_WORD_ATTRIBUTES = ("cambio", "combustivel", "propulsao", "cabine", "tracao", "agente", "forma", "ativo_inerte")


def _numbers(text: str) -> set[str]:
    """Os numeros de um texto numa forma so: "3.000" e "3000", "1,3" e "1.3", "05" e "5"."""
    found = set()
    for token in _NUMBER.findall(text):
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
            token = token.replace(".", "")
        token = token.replace(",", ".")
        found.add(token.lstrip("0") or "0")
        if "." in token:
            found.add(token.rstrip("0").rstrip(".").lstrip("0") or "0")
    return found


def invented(sources: Sequence[str | None], enriched: str | None, rules: Rules) -> list[str]:
    """O que a descricao enriquecida afirma sem apoio nos textos de origem (a especifica e
    a do PNCP): numero que nenhum deles traz, atributo de palavra (cambio, combustivel,
    cabine...) que eles nao dizem ou dizem diferente, e tipo que eles nao dizem (tipo
    deduzido do nome comercial). Lista vazia = nada inventado."""
    text = plain((enriched or "").replace("×", "x"))
    source = " | ".join(plain(s.replace("×", "x")) for s in sources if s)
    known_numbers = _numbers(source) | {str(n) for word, n in _NUMBER_WORDS.items() if re.search(rf"\b{word}\b", source)}
    out = [f"numero:{n}" for n in sorted(_numbers(text) - known_numbers)]
    for name in rules.names:
        if name not in _WORD_ATTRIBUTES:
            continue
        said, known = ATTRIBUTES[name].extract(text), ATTRIBUTES[name].extract(source)
        if said and not (said & known):
            out.append(name)
    if rules.types:
        said_kind = type_from_text(enriched, rules.types)
        known_kinds = {type_from_text(s, rules.types) for s in sources if s} - {None}
        if said_kind and not any(types_agree(said_kind, k, rules.types) for k in known_kinds):
            out.append(TYPE)
    return out
