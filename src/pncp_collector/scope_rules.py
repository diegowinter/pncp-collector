"""Escopo de um item: a natureza do que esta sendo contratado (plano do pipeline, fase 3).

Regras puras, sem rede e sem banco. A etapa `classificar` responde duas perguntas por
item: de que categoria e (`predicted_category`) e qual a natureza (`predicted_scope`):

    aquisicao   compra do bem
    locacao     aluguel do bem (com ou sem motorista, mensal, por diaria, por km)
    servico     servico feito com o bem ou sobre ele (manutencao, transporte, frete)
    seguro      seguro do bem
    peca        peca, acessorio ou insumo avulso
    usado       venda de bem usado (leilao, alienacao, inservivel)
    outro       nao e a compra do bem, e o tipo nao foi identificado (abaixo do piso de
                preco da categoria, bem ja identificado por placa)
    indefinido  nao deu para dizer: segue adiante, e a duvida se resolve com o PDF

A natureza e do ITEM, nao da categoria: o item de locacao nao e descartado, fica marcado
`locacao`. Quem decide o que entra e a categoria, pelo campo `scope.nature` do arquivo
dela (`accepts`): `aquisicao` so quer compra, `locacao` so quer aluguel, `ambos` quer os
dois e `servico` (categoria que e servico por natureza) aceita tudo. Assim uma categoria
nova "locacao de veiculo" e so um arquivo com `nature = "locacao"`.

Ordem da decisao (`ScopeRules.decide`): regra de texto geral e da categoria (comeco da
descricao, depois qualquer lugar), unidade de medida, piso de preco estimado; se nenhuma
regra bate, o modelo de escopo (so nas categorias que ele cobre); senao `indefinido`.

As regras gerais moram em `categories/_scope.toml` e as de cada categoria no `[scope]`
do arquivo dela (formato em docs/plano_pipeline/CONTRATOS.md, secao 7).
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

AQUISICAO, LOCACAO, SERVICO, SEGURO = "aquisicao", "locacao", "servico", "seguro"
PECA, USADO, OUTRO, INDEFINIDO = "peca", "usado", "outro", "indefinido"
SCOPES = (AQUISICAO, LOCACAO, SERVICO, SEGURO, PECA, USADO, OUTRO, INDEFINIDO)
#: o que uma regra de texto, de unidade ou de preco pode afirmar
RULE_SCOPES = (LOCACAO, SERVICO, SEGURO, PECA, USADO, OUTRO)
#: `scope.nature` de uma categoria
NATURES = (AQUISICAO, LOCACAO, SERVICO, "ambos")
AMBOS = "ambos"

# `itens.scope_source`
RULE_PREFIX = "regra:"
MODEL_PREFIX = "modelo:"
BY_START = RULE_PREFIX + "inicio"
BY_TEXT = RULE_PREFIX + "texto"
BY_UNIT = RULE_PREFIX + "unidade"
BY_OBJECT = RULE_PREFIX + "objeto"
BY_FLOOR = RULE_PREFIX + "piso_preco"
BY_CONTEXT = RULE_PREFIX + "contexto"
BY_NATURE = RULE_PREFIX + "natureza"
NO_SIGNAL = "sem_sinal"
#: nas regras do objeto da compra, onde entram os nomes do bem da categoria
BEM = "{bem}"

#: quanto do comeco da descricao a regra de "comeco" olha
START_CHARS = 60
PRICE_BUCKETS = ((1_000, "lt1k"), (5_000, "1k_5k"), (20_000, "5k_20k"), (60_000, "20k_60k"), (200_000, "60k_200k"))


def plain(text: str | None) -> str:
    """Minusculas, sem acento, espacos colapsados: o texto em que as regras batem."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).lower().split())


#: o que vem antes do nome do item: numero, marcador e "item 3 -", "lote 01:"
_LEADING = re.compile(r"^[^a-z]*(?:(?:item|lote|grupo)\s*(?:n\W{0,2})?\d+\W+)*")


def start_of(plain_text: str) -> str:
    """O comeco da descricao (ja em `plain`) em que as regras de "comeco" batem."""
    return _LEADING.sub("", plain_text)[:START_CHARS]


#: o que vem antes do assunto no objeto da compra: "registro de precos para futura e
#: eventual contratacao de empresa especializada na prestacao de servicos de ..."
_OBJECT_LEADING = re.compile(
    r"^\W*(?:"
    r"o objeto (?:da|do|desta|deste) (?:presente )?\w+ (?:e|consiste n?a) (?:a )?|"
    r"constitui objeto \w+ \w+ (?:a )?|"
    r"registro de precos? (?:para |visando |objetivando )?(?:a |o )?(?:(?:futuras?|eventua(?:l|is)|e|ou|possivel|possiveis)(?:\(s\))? )*|"
    r"pregao \w+ (?:para )?|"
    r"portal de compras publicas\W+|srp\W+sistema de registro de precos\W+|"
    r"contratac(?:ao|oes) (?:emergencial )?(?:de |da )?(?:empresas?|pessoa juridica|juridica|servicos?)?"
    r"(?: especializadas?)?(?: (?:para|em|na|no|de|do|visando)(?: a| o)?)? ?|"
    r"prestac(?:ao|oes) (?:de |dos? )?servicos? (?:continuos? |continuados? |comuns? )?(?:de |para )?|"
    r"servicos? (?:continuos? |continuados? |comuns? )?(?:de |para )?|"
    r"fornecimento de |execucao d[eo]s? |(?:futuras?|eventua(?:l|is))(?: e| ou)? |a "
    r")*"
)
OBJECT_CHARS = 80


def object_start(plain_text: str) -> str:
    """O comeco do objeto da compra (ja em `plain`), sem a formula de abertura: e onde as
    regras de `object_starts` batem. So o comeco conta: "aquisicao de veiculos ...
    vedada a locacao" nao e locacao."""
    return _OBJECT_LEADING.sub("", plain_text)[:OBJECT_CHARS]


@functools.lru_cache(maxsize=8192)
def _object_text(objeto: str) -> tuple[str, str]:
    """(objeto em `plain`, comeco dele). O mesmo objeto se repete em todos os itens da
    compra: por isso o cache."""
    whole = plain(objeto)
    return whole, object_start(whole)


def compile_rule(pattern: str) -> re.Pattern[str]:
    """Regex do arquivo de categoria (sintaxe do Postgres: `\\y` = fronteira de palavra),
    escrita para o texto ja sem acento e em minusculas."""
    return re.compile(pattern.replace(r"\y", r"\b"))


def unit_tokens(unit: str | None) -> list[str]:
    return re.findall(r"[a-z]+", plain(unit))


@dataclass(frozen=True)
class CategoryScope:
    """O `[scope]` de uma categoria, ja compilado."""

    nature: str = AQUISICAO
    min_estimated_price: float | None = None
    #: (escopo, regex) que vale no comeco da descricao / em qualquer lugar dela
    starts: tuple[tuple[str, re.Pattern[str]], ...] = ()
    contains: tuple[tuple[str, re.Pattern[str]], ...] = ()
    #: regras gerais do objeto da compra ja com o bem desta categoria no lugar de
    #: `{bem}` (`scope.object_nouns`); sem `object_nouns`, so as que nao citam o bem
    object_starts: tuple[tuple[str, re.Pattern[str]], ...] = ()
    #: a categoria informou `object_nouns`: o bem dela pode ser alugado. So nela a
    #: unidade de tempo ou distancia marca locacao (balaclava com unidade "KM" e erro de
    #: preenchimento, nao aluguel)
    rentable: bool = False
    #: objeto que diz "aquisicao de <bem>": o modelo nao tira o item, deixa `indefinido`
    object_keeps: re.Pattern[str] | None = None
    #: contexto exigido (`[scope.context]`): o bem so e da categoria quando a descricao
    #: do item ou o objeto da compra trazem `context_requires` (bicicleta so com sinal de
    #: uso em seguranca publica). `context_when`, se houver, limita a exigencia as
    #: descricoes em que ele bate (em comunicacao, so o celular; o radio nao precisa)
    context_requires: re.Pattern[str] | None = None
    context_when: re.Pattern[str] | None = None


@dataclass(frozen=True)
class ScopeModel:
    """O modelo de escopo carregado: `predict_proba(linhas)`, as classes na ordem das
    colunas e, por categoria coberta, os dois limiares de P(aquisicao): a partir de
    `accept_at` o item e compra; abaixo de `drop_below` nao e."""

    model_id: str
    classes: tuple[str, ...]
    #: categoria coberta -> (accept_at, drop_below)
    thresholds: Mapping[str, tuple[float, float]] = field(default_factory=dict)
    predict_proba: Any = None

    def covers(self, category: str | None) -> bool:
        return category in self.thresholds


def model_scope(proba: Sequence[float], classes: Sequence[str], accept_at: float, drop_below: float) -> str:
    """Do vetor de probabilidades ao escopo. Entre os dois limiares o item fica
    `indefinido` (segue para o PDF); abaixo de `drop_below` vale a classe mais provavel
    que nao e compra."""
    by_class = dict(zip(classes, (float(p) for p in proba)))
    inside = by_class.get(AQUISICAO, 0.0)
    if inside >= accept_at:
        return AQUISICAO
    if inside >= drop_below:
        return INDEFINIDO
    others = {name: p for name, p in by_class.items() if name != AQUISICAO}
    return max(others, key=others.get) if others else INDEFINIDO


def meta_tokens(category: str | None, unit: str | None, estimated: float | None, material_ou_servico: str | None) -> str:
    """Os campos que nao sao texto, como palavras, para o modelo de escopo: categoria,
    unidade, faixa do preco estimado e o campo material/servico do PNCP."""
    tokens = [f"cat_{category or 'nenhuma'}"]
    tokens += [f"un_{token}" for token in unit_tokens(unit)[:3]] or ["un_vazia"]
    tokens.append(f"ms_{(material_ou_servico or 'x').strip().lower()[:1] or 'x'}")
    price = float(estimated) if estimated else 0.0
    if price <= 0:
        tokens.append("preco_sem")
    else:
        tokens.append("preco_" + next((name for limit, name in PRICE_BUCKETS if price < limit), "ge200k"))
    return " ".join(tokens)


@dataclass(frozen=True)
class ScopeRules:
    """As regras gerais (`_scope.toml`) e as de cada categoria, prontas para aplicar."""

    #: palavra da unidade de medida -> escopo
    units: Mapping[str, str] = field(default_factory=dict)
    starts: tuple[tuple[str, re.Pattern[str]], ...] = ()
    contains: tuple[tuple[str, re.Pattern[str]], ...] = ()
    by_category: Mapping[str, CategoryScope] = field(default_factory=dict)
    #: se bate no objeto, `object_keeps` nao vale
    object_keeps_unless: re.Pattern[str] | None = None
    #: a categoria sem arquivo ou sem `[scope]` (`outros`): so as regras gerais
    default: CategoryScope = field(default_factory=CategoryScope)
    #: se bate no objeto ou na descricao do item, a regra do objeto nao vale (compra mista)
    object_unless: re.Pattern[str] | None = None
    #: muda quando qualquer regra muda: entra no identificador da previsao
    signature: str = ""

    def category(self, name: str | None) -> CategoryScope:
        return self.by_category.get(name or "", self.default)

    def nature(self, name: str | None) -> str:
        return self.category(name).nature

    def rule(
        self, category: str | None, descricao: str | None, unit: str | None, estimated: float | None, objeto: str | None = None
    ) -> tuple[str, str] | None:
        """(escopo, fonte) pela primeira regra que bate, ou None. As regras da categoria
        valem antes das gerais; o tipo mais especifico (seguro, locacao) antes do piso.
        O objeto da compra so e olhado depois que o proprio item nao disse nada, e nunca
        quando o objeto ou o item falam em aquisicao (`object_unless`)."""
        own = self.category(category)
        text = plain(descricao)
        head = start_of(text)
        for scope, pattern in (*own.starts, *self.starts):
            if pattern.match(head):
                return scope, BY_START
        for scope, pattern in (*own.contains, *self.contains):
            if pattern.search(text):
                return scope, BY_TEXT
        for token in unit_tokens(unit):
            scope = self.units.get(token) or self.units.get(token.rstrip("s"))
            if scope and (scope != LOCACAO or own.rentable):
                return scope, BY_UNIT
        if objeto and own.object_starts:
            whole, head = _object_text(objeto)
            unless = self.object_unless
            if unless is None or not (unless.search(whole) or unless.search(text)):
                for scope, pattern in own.object_starts:
                    if pattern.match(head):
                        return scope, BY_OBJECT
        floor = own.min_estimated_price
        if floor is not None and estimated is not None and 0 < float(estimated) < float(floor):
            return OUTRO, BY_FLOOR
        requires = own.context_requires
        if requires is not None and (own.context_when is None or own.context_when.search(text)):
            if not requires.search(text) and not (objeto and requires.search(_object_text(objeto)[0])):
                return OUTRO, BY_CONTEXT
        return None

    def decide(
        self,
        category: str | None,
        descricao: str | None,
        unit: str | None,
        estimated: float | None,
        proba: Sequence[float] | None = None,
        model: ScopeModel | None = None,
        objeto: str | None = None,
    ) -> tuple[str, str]:
        """(escopo, fonte) de um item. `proba` e a resposta do modelo de escopo para o
        item, quando a categoria e coberta por ele e nenhuma regra bateu."""
        ruled = self.rule(category, descricao, unit, estimated, objeto)
        if ruled is not None:
            return ruled
        if self.nature(category) == SERVICO:
            return SERVICO, BY_NATURE
        if model is not None and proba is not None and model.covers(category):
            accept_at, drop_below = model.thresholds[category]
            scope = model_scope(proba, model.classes, accept_at, drop_below)
            if scope not in (AQUISICAO, INDEFINIDO) and self._object_buys(category, objeto):
                scope = INDEFINIDO
            return scope, MODEL_PREFIX + model.model_id
        return INDEFINIDO, NO_SIGNAL

    def _object_buys(self, category: str | None, objeto: str | None) -> bool:
        """O objeto da compra comeca por "aquisicao de <bem da categoria>" e nao fala de
        seguro, locacao, peca ou manutencao? Entao o modelo nao tira o item."""
        keeps = self.category(category).object_keeps
        if not objeto or keeps is None:
            return False
        whole, head = _object_text(objeto)
        if self.object_keeps_unless is not None and self.object_keeps_unless.search(whole):
            return False
        return keeps.match(head) is not None

    def below_floor(self, category: str | None, price: float | None) -> bool:
        """O preco (homologado) esta abaixo do piso da categoria?"""
        floor = self.category(category).min_estimated_price
        return floor is not None and price is not None and 0 < float(price) < float(floor)


def accepts(nature: str, scope: str | None) -> bool:
    """A categoria de natureza `nature` quer o item de escopo `scope`? Item sem escopo
    (previsao anterior a fase 3) e item `indefinido` passam: nada e descartado na duvida."""
    if scope is None or scope == INDEFINIDO or nature == SERVICO:
        return True
    if nature == AMBOS:
        return scope in (AQUISICAO, LOCACAO)
    return scope == nature


def accepted_sql(alias: str, natures: Mapping[str, str]) -> str:
    """O mesmo que `accepts`, em SQL, sobre `<alias>.predicted_scope` e
    `<alias>.predicted_category`. `natures`: categoria -> natureza (quem nao esta nele,
    como `outros`, vale como `aquisicao`)."""
    scope, category = f"{alias}.predicted_scope", f"{alias}.predicted_category"

    def names(wanted: Iterable[str]) -> str:
        found = sorted(name for name, nature in natures.items() if nature in wanted)
        return ", ".join("'" + name.replace("'", "''") + "'" for name in found)

    service, rental, both = names((SERVICO,)), names((LOCACAO,)), names((LOCACAO, AMBOS))
    parts = [f"{scope} is null", f"{scope} = '{INDEFINIDO}'"]
    if service:
        parts.append(f"{category} in ({service})")
    buy = f"{scope} = '{AQUISICAO}'"
    parts.append(f"({buy} and {category} not in ({rental}))" if rental else buy)
    if both:
        parts.append(f"({scope} = '{LOCACAO}' and {category} in ({both}))")
    return "(" + " or ".join(parts) + ")"


# --- montagem a partir dos arquivos de categoria ---------------------------------------


def _patterns(table: Mapping[str, Any] | None, where: str) -> tuple[tuple[str, re.Pattern[str]], ...]:
    found = []
    for scope, pattern in (table or {}).items():
        if scope not in RULE_SCOPES:
            raise ValueError(f"{where}: escopo desconhecido {scope!r}; use um de {RULE_SCOPES}")
        try:
            found.append((scope, compile_rule(pattern)))
        except re.error as exc:
            raise ValueError(f"{where}: regex invalida {pattern!r}: {exc}") from exc
    return tuple(found)


def _object_patterns(general: Mapping[str, Any] | None, nouns: str | None, where: str) -> tuple[tuple[str, re.Pattern[str]], ...]:
    """As regras gerais do objeto para uma categoria: `{bem}` vira os nomes do bem dela;
    a regra que cita `{bem}` nao vale para a categoria que nao os informou."""
    table = {}
    for scope, pattern in (general or {}).items():
        if BEM in pattern:
            if not nouns:
                continue
            pattern = pattern.replace(BEM, f"(?:{nouns})")
        table[scope] = pattern
    return _patterns(table, where)


def _keeps(pattern: str | None, nouns: str | None, where: str) -> re.Pattern[str] | None:
    if not pattern or (BEM in pattern and not nouns):
        return None
    try:
        return compile_rule(pattern.replace(BEM, f"(?:{nouns})"))
    except re.error as exc:
        raise ValueError(f"{where}: regex invalida em object_keeps: {exc}") from exc


def category_scope(
    scope: Mapping[str, Any] | None, where: str = "[scope]", object_starts: Mapping[str, Any] | None = None, object_keeps: str | None = None
) -> CategoryScope:
    """O `[scope]` de um arquivo de categoria, conferido e compilado. `object_starts` sao
    as regras gerais do objeto da compra (`_scope.toml`)."""
    scope = scope or {}
    unknown = set(scope) - {"nature", "min_estimated_price", "starts", "contains", "object_nouns", "context"}
    if unknown:
        raise ValueError(f"{where}: campos desconhecidos: {sorted(unknown)}")
    nature = scope.get("nature", AQUISICAO)
    if nature not in NATURES:
        raise ValueError(f"{where}: nature tem de ser um de {NATURES}")
    floor = scope.get("min_estimated_price")
    if floor is not None and (isinstance(floor, bool) or not isinstance(floor, (int, float)) or floor <= 0):
        raise ValueError(f"{where}: min_estimated_price tem de ser um numero positivo")
    nouns = scope.get("object_nouns")
    if nouns is not None and (not isinstance(nouns, str) or not nouns.strip()):
        raise ValueError(f"{where}: object_nouns tem de ser uma regex")
    context = scope.get("context") or {}
    if set(context) - {"when", "requires"} or (context and not context.get("requires")):
        raise ValueError(f"{where}.context: use `requires` e, se quiser, `when`")
    try:
        context_requires = compile_rule(context["requires"]) if context else None
        context_when = compile_rule(context["when"]) if context.get("when") else None
    except re.error as exc:
        raise ValueError(f"{where}.context: regex invalida: {exc}") from exc
    return CategoryScope(
        context_requires=context_requires,
        context_when=context_when,
        nature=nature,
        min_estimated_price=float(floor) if floor is not None else None,
        starts=_patterns(scope.get("starts"), f"{where}.starts"),
        contains=_patterns(scope.get("contains"), f"{where}.contains"),
        object_starts=_object_patterns(object_starts, nouns, f"{where}.object_nouns"),
        rentable=bool(nouns),
        object_keeps=_keeps(object_keeps, nouns, f"{where}.object_nouns"),
    )


def build_rules(general: Mapping[str, Any], category_scopes: Mapping[str, Mapping[str, Any]]) -> ScopeRules:
    """`general` e o conteudo de `_scope.toml` (`units`, `starts`, `contains`,
    `object_starts`, `object_unless`);
    `category_scopes` e categoria -> `[scope]` cru do arquivo dela."""
    unknown = set(general) - {"units", "starts", "contains", "object_starts", "object_unless", "object_keeps", "object_keeps_unless"}
    if unknown:
        raise ValueError(f"_scope.toml: campos desconhecidos: {sorted(unknown)}")
    units: dict[str, str] = {}
    for scope, words in (general.get("units") or {}).items():
        if scope not in RULE_SCOPES:
            raise ValueError(f"_scope.toml [units]: escopo desconhecido {scope!r}")
        for word in words:
            units[plain(word)] = scope
    unless = general.get("object_unless")
    if unless is not None and not isinstance(unless, str):
        raise ValueError("_scope.toml: object_unless tem de ser uma regex")
    try:
        object_unless = compile_rule(unless) if unless else None
    except re.error as exc:
        raise ValueError(f"_scope.toml: regex invalida em object_unless: {exc}") from exc
    object_starts = general.get("object_starts") or {}
    _object_patterns(object_starts, "bem", "_scope.toml [object_starts]")  # confere as regex
    keeps = general.get("object_keeps")
    _keeps(keeps, "bem", "_scope.toml")
    canonical = json.dumps({"general": general, "categories": category_scopes}, sort_keys=True, ensure_ascii=False, default=str)
    return ScopeRules(
        units=units,
        starts=_patterns(general.get("starts"), "_scope.toml [starts]"),
        contains=_patterns(general.get("contains"), "_scope.toml [contains]"),
        object_unless=object_unless,
        object_keeps_unless=compile_rule(general["object_keeps_unless"]) if general.get("object_keeps_unless") else None,
        by_category={name: category_scope(raw, f"{name}.toml [scope]", object_starts, keeps) for name, raw in category_scopes.items()},
        default=category_scope({}, "_scope.toml", object_starts, keeps),
        signature=hashlib.md5(canonical.encode()).hexdigest()[:8],
    )


__all__ = [
    "AMBOS",
    "AQUISICAO",
    "BY_CONTEXT",
    "BY_FLOOR",
    "BY_NATURE",
    "BY_OBJECT",
    "BY_START",
    "BY_TEXT",
    "BY_UNIT",
    "CategoryScope",
    "INDEFINIDO",
    "LOCACAO",
    "MODEL_PREFIX",
    "NATURES",
    "NO_SIGNAL",
    "OUTRO",
    "PECA",
    "RULE_PREFIX",
    "RULE_SCOPES",
    "SCOPES",
    "SEGURO",
    "SERVICO",
    "ScopeModel",
    "ScopeRules",
    "USADO",
    "accepted_sql",
    "accepts",
    "build_rules",
    "category_scope",
    "compile_rule",
    "meta_tokens",
    "model_scope",
    "object_start",
    "plain",
    "start_of",
    "unit_tokens",
]
