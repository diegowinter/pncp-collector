"""Categorias de item: carga de `categories/<nome>.toml`. Sem rede e sem banco.

Cada categoria e definida num arquivo so (formato em docs/plano_pipeline/CONTRATOS.md,
secao 7): criterio que o rotulador le, termos da peneira, regra de texto (categoria
pequena), escopo, alvo, classes do catalogo e nome do grupo na exportacao. Os dicionarios de
`item_rules` (CATEGORIAS, SIEVE_PATTERN, CATEGORY_RULES) e de `triage_rules` (GRUPOS) sao
montados daqui; nenhum outro lugar do codigo lista categoria.

`_cover_groups.toml` guarda o texto dos grupos da capa; quais categorias cada grupo cobre
vem do campo `cover_group` de cada categoria.

O estado da categoria (`rascunho` ... `ativa`) NAO mora aqui: fica na tabela `categories`.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import attribute_rules, code_rules, scope_rules

__all__ = [
    "Category",
    "CategoryError",
    "OUTROS",
    "catalog_class_rows",
    "category_rules",
    "cover_groups",
    "criteria",
    "default_dir",
    "load",
    "scope",
    "sieve_pattern",
]

OUTROS = "outros"
COVER_GROUPS_FILE = "_cover_groups.toml"
SCOPE_FILE = "_scope.toml"
CRITERION_SEPARATOR = " NAO ENTRA: "

_TOP_KEYS = {
    "name",
    "order",
    "export_group",
    "secondary_groups",
    "cover_group",
    "criterion",
    "sieve",
    "rule",
    "exclusion",
    "scope",
    "target",
    "matching",
    "catalog",
    "comparison_types",
}


class CategoryError(ValueError):
    """Arquivo de categoria invalido. A mensagem diz o arquivo e o campo."""


@dataclass(frozen=True)
class Category:
    name: str
    order: int
    includes: str
    excludes: str = ""
    neighbors: tuple[str, ...] = ()
    cover_group: str | None = None
    export_group: str | None = None
    secondary_groups: tuple[str, ...] = ()
    #: alternativas da peneira, em regex do Postgres (`\y` = fronteira de palavra)
    sieve: tuple[str, ...] = ()
    #: (nome inequivoco, comeco de acessorio, comeco generico) ou None
    rule: tuple[str, str, str] | None = None
    #: descricao que NAO e da categoria mesmo quando o modelo a escolhe: regex para o
    #: comeco da descricao (`starts`) e para qualquer lugar dela (`contains`)
    exclusion: dict[str, str] = field(default_factory=dict)
    scope: dict[str, Any] = field(default_factory=dict)
    #: itens que entram como alvo da categoria sem o classificador os ter posto nela:
    #: `extra_pattern` (qualquer categoria prevista) e `from_categories` {categoria: regex};
    #: `interest_pattern`: descricao que ganha interesse 1 na previsao, para chegar a ser alvo
    target: dict[str, Any] = field(default_factory=dict)
    matching: dict[str, Any] = field(default_factory=dict)
    catalog: dict[str, Any] = field(default_factory=dict)
    comparison_types: tuple[dict[str, Any], ...] = ()
    #: md5 do arquivo; vai para `categories.config_hash`
    config_hash: str = ""

    @property
    def criterion(self) -> str:
        """O texto unico que o rotulador le (entra + nao entra)."""
        if not self.excludes:
            return self.includes
        return f"{self.includes}{CRITERION_SEPARATOR}{self.excludes}"

    @property
    def nature(self) -> str:
        return self.scope.get("nature", "aquisicao")


def default_dir() -> Path:
    """`PNCP_CATEGORIES_DIR`, ou a pasta `categories/` na raiz do repositorio."""
    from .config import settings

    if settings.categories_dir:
        return Path(settings.categories_dir)
    return Path(__file__).resolve().parents[2] / "categories"


def load(directory: Path | str | None = None) -> dict[str, Category]:
    """Todas as categorias, na ordem do campo `order` (`outros` por ultimo)."""
    folder = Path(directory) if directory else default_dir()
    # a assinatura (nome, data, tamanho) entra na chave: arquivo editado recarrega
    signature = tuple(
        (p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(folder.glob("*.toml"))
    )
    return dict(_load(str(folder), signature))


@lru_cache(maxsize=8)
def _load(directory: str, signature: tuple) -> tuple[tuple[str, Category], ...]:
    folder = Path(directory)
    paths = sorted(p for p in folder.glob("*.toml") if not p.name.startswith("_"))
    if not paths:
        raise CategoryError(f"nenhum arquivo de categoria em {folder}")
    groups = _read_cover_groups(folder)
    categories = [_parse(path) for path in paths]
    categories.sort(key=lambda c: c.order)

    orders = [c.order for c in categories]
    if len(set(orders)) != len(orders):
        raise CategoryError(f"{folder}: campo `order` repetido: {sorted(orders)}")
    names = {c.name for c in categories}
    if OUTROS not in names or categories[-1].name != OUTROS:
        raise CategoryError(f"{folder}: `{OUTROS}` tem de existir e ter o maior `order`")
    for c in categories:
        if c.name != OUTROS and c.cover_group not in groups:
            raise CategoryError(
                f"{c.name}.toml: cover_group {c.cover_group!r} nao esta em {COVER_GROUPS_FILE}"
            )
        unknown = set(c.neighbors) - names
        if unknown:
            raise CategoryError(f"{c.name}.toml: neighbors desconhecidos: {sorted(unknown)}")
    return tuple((c.name, c) for c in categories)


def _parse(path: Path) -> Category:
    raw = path.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise CategoryError(f"{path.name}: {exc}") from exc

    def fail(message: str) -> CategoryError:
        return CategoryError(f"{path.name}: {message}")

    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise fail(f"campos desconhecidos: {sorted(unknown)}")
    name = data.get("name")
    if name != path.stem:
        raise fail(f"name = {name!r} difere do nome do arquivo")
    if not isinstance(data.get("order"), int):
        raise fail("falta `order` (inteiro)")
    criterion = data.get("criterion") or {}
    if not criterion.get("includes"):
        raise fail("falta criterion.includes")

    sieve = tuple((data.get("sieve") or {}).get("patterns") or ())
    rule_table = data.get("rule") or {}
    rule = None
    if any(rule_table.get(k) for k in ("name", "accessory", "generic")):
        missing = [k for k in ("name", "accessory", "generic") if not rule_table.get(k)]
        if missing:
            raise fail(f"[rule] incompleta, falta: {missing}")
        rule = (rule_table["name"], rule_table["accessory"], rule_table["generic"])
    for pattern in (*sieve, *(rule or ())):
        try:
            re.compile(pattern.replace(r"\y", r"\b"))
        except re.error as exc:
            raise fail(f"regex invalida {pattern!r}: {exc}") from exc

    scope = dict(data.get("scope") or {})
    try:
        scope_rules.category_scope(scope)
    except ValueError as exc:
        raise fail(str(exc)) from exc
    exclusion = dict(data.get("exclusion") or {})
    unknown = set(exclusion) - {"starts", "contains"}
    if unknown:
        raise fail(f"[exclusion]: campos desconhecidos: {sorted(unknown)}")
    for pattern in exclusion.values():
        try:
            scope_rules.compile_rule(pattern)
        except re.error as exc:
            raise fail(f"regex invalida {pattern!r}: {exc}") from exc
    target = dict(data.get("target") or {})
    unknown = set(target) - {"extra_pattern", "from_categories", "interest_pattern"}
    if unknown:
        raise fail(f"[target]: campos desconhecidos: {sorted(unknown)}")
    target_patterns = (target.get("extra_pattern"), target.get("interest_pattern"), *(target.get("from_categories") or {}).values())
    for pattern in target_patterns:
        if pattern:
            try:
                re.compile(pattern.replace(r"\y", r"\b"))
            except re.error as exc:
                raise fail(f"regex invalida {pattern!r}: {exc}") from exc
    matching = dict(data.get("matching") or {})
    unknown = set(matching) - {"must_agree", "confirm_below", "confirm_above"}
    if unknown:
        raise fail(f"[matching]: campos desconhecidos: {sorted(unknown)}")
    unknown = set(matching.get("must_agree") or ()) - set(attribute_rules.EXTRACTORS)
    if unknown:
        raise fail(f"[matching].must_agree: atributos desconhecidos: {sorted(unknown)}")
    for key in ("confirm_below", "confirm_above"):
        if key in matching and (isinstance(matching[key], bool) or not isinstance(matching[key], (int, float))):
            raise fail(f"[matching].{key}: precisa ser numero")
    catalog = dict(data.get("catalog") or {})
    for row in catalog.get("classes") or ():
        if not isinstance(row, dict) or not {"tipo", "class_code"} <= set(row):
            raise fail("catalog.classes: cada classe precisa de `tipo` e `class_code`")
    unknown = set(catalog) - {"classes", "attributes", "blocked_codes", "comparison_fallback", "enrich"}
    if unknown:
        raise fail(f"[catalog]: campos desconhecidos: {sorted(unknown)}")
    unknown = set(catalog.get("attributes") or ()) - code_rules.KNOWN
    if unknown:
        raise fail(f"[catalog].attributes: atributos desconhecidos: {sorted(unknown)}")
    if any(isinstance(code, bool) or not isinstance(code, int) for code in catalog.get("blocked_codes") or ()):
        raise fail("[catalog].blocked_codes: so codigos (numeros inteiros)")
    type_rows = tuple(data.get("comparison_types") or ())
    type_fields = {"name", "pattern", "unless", "classes", "below_cc", "above_cc", "group", "label", "variants"}
    names = [row.get("name") for row in type_rows if isinstance(row, dict)]
    if len(names) != len(type_rows) or not all(names) or len(set(names)) != len(names):
        raise fail("[[comparison_types]]: cada tipo precisa de `name`, sem repetir")
    for row in type_rows:
        if set(row) - type_fields:
            raise fail(f"[[comparison_types]] {row['name']}: campos desconhecidos: {sorted(set(row) - type_fields)}")
        if not row.get("pattern") and not row.get("classes") and row["name"] != catalog.get("comparison_fallback"):
            raise fail(f"[[comparison_types]] {row['name']}: precisa de `pattern` ou de `classes`")
        for variant in row.get("variants") or ():
            if set(variant) - {"suffix", "attribute", "any", "min", "max", "label"} or not variant.get("suffix"):
                raise fail(f"[[comparison_types]] {row['name']}: variante precisa de `suffix` e so aceita attribute, any, min, max, label")
            if variant.get("attribute") not in code_rules.ATTRIBUTES:
                raise fail(f"[[comparison_types]] {row['name']}: variante com atributo desconhecido: {variant.get('attribute')}")
    try:
        code_rules.compile_types(type_rows)
    except re.error as exc:
        raise fail(f"[[comparison_types]]: regex invalida: {exc}") from exc
    fallback = catalog.get("comparison_fallback")
    if fallback and type_rows and fallback not in names:
        raise fail(f"[catalog].comparison_fallback: tipo desconhecido: {fallback}")

    return Category(
        name=name,
        order=data["order"],
        includes=criterion["includes"],
        excludes=criterion.get("excludes") or "",
        neighbors=tuple(criterion.get("neighbors") or ()),
        cover_group=data.get("cover_group"),
        export_group=data.get("export_group"),
        secondary_groups=tuple(data.get("secondary_groups") or ()),
        sieve=sieve,
        rule=rule,
        exclusion=exclusion,
        scope=scope,
        target=target,
        matching=matching,
        catalog=catalog,
        comparison_types=tuple(data.get("comparison_types") or ()),
        config_hash=hashlib.md5(raw).hexdigest(),
    )


def _read_cover_groups(folder: Path) -> dict[str, dict[str, str]]:
    path = folder / COVER_GROUPS_FILE
    if not path.exists():
        raise CategoryError(f"falta {path}")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    for group, meta in data.items():
        if not isinstance(meta, dict) or not meta.get("includes") or "excludes" not in meta:
            raise CategoryError(f"{COVER_GROUPS_FILE}: [{group}] precisa de includes e excludes")
    return data


# --- os dicionarios que o resto do codigo usa -------------------------------------


def criteria(directory: Path | str | None = None) -> dict[str, str]:
    """categoria -> criterio, na ordem do rotulador (`item_rules.CATEGORIAS`)."""
    return {name: c.criterion for name, c in load(directory).items()}


def sieve_pattern(directory: Path | str | None = None) -> str:
    """A regex da peneira (`item_rules.SIEVE_PATTERN`): as alternativas de todas as
    categorias, unidas por `|`."""
    return "|".join(p for c in load(directory).values() for p in c.sieve)


def category_rules(directory: Path | str | None = None) -> dict[str, tuple[str, str, str]]:
    """categoria pequena -> (nome, acessorio, generico) (`item_rules.CATEGORY_RULES`)."""
    return {name: c.rule for name, c in load(directory).items() if c.rule}


def cover_groups(directory: Path | str | None = None) -> dict[str, dict[str, Any]]:
    """grupo da capa -> {entra, nao_entra, categorias} (`triage_rules.GRUPOS`)."""
    folder = Path(directory) if directory else default_dir()
    categories = load(folder)
    return {
        group: {
            "entra": meta["includes"],
            "nao_entra": meta["excludes"],
            "categorias": [c.name for c in categories.values() if c.cover_group == group],
        }
        for group, meta in _read_cover_groups(folder).items()
    }


def catalog_class_rows(directory: Path | str | None = None) -> list[dict[str, Any]]:
    """As classes do catalogo de todas as categorias, uma linha por classe:
    {tipo, class_code, category, confidence}. E o que vai em `catalog_classes.category`."""
    return [
        {
            "tipo": row["tipo"],
            "class_code": int(row["class_code"]),
            "category": c.name,
            "confidence": row.get("confidence"),
        }
        for c in load(directory).values()
        for row in c.catalog.get("classes") or ()
    ]


def code_attributes(category: Category) -> tuple[str, ...]:
    """Atributos que o conferidor de codigo compara nesta categoria (`[catalog].attributes`;
    fase 6 do plano). Nomes de `code_rules.KNOWN`."""
    return tuple(category.catalog.get("attributes") or ())


def blocked_codes(category: Category) -> frozenset[int]:
    """Codigos do catalogo que a categoria nunca aceita (`[catalog].blocked_codes`)."""
    return frozenset(category.catalog.get("blocked_codes") or ())


def comparison_types(category: Category) -> tuple[code_rules.ComparisonType, ...]:
    """Os tipos de comparacao da categoria, na ordem do arquivo (`[[comparison_types]]`)."""
    return _comparison_types(category.name, category.config_hash, category.comparison_types)


def code_rules_for(category: Category, this_year: int) -> code_rules.Rules:
    """Tudo o que o conferidor e a escolha de codigo leem do arquivo da categoria."""
    return code_rules.Rules(
        names=code_attributes(category),
        types=comparison_types(category),
        fallback=comparison_fallback(category),
        blocked=blocked_codes(category),
        newest_old_year=code_rules.old_year_limit(this_year),
    )


def family_classes(category: Category, directory: Path | str | None = None) -> list[tuple[str, int]]:
    """(tipo, classe) do catalogo que contam como da familia: as da categoria e as das
    categorias que alimentam o alvo dela (`target.from_categories`)."""
    names = {category.name, *((category.target or {}).get("from_categories") or {})}
    return sorted({(r["tipo"], r["class_code"]) for r in catalog_class_rows(directory) if r["category"] in names})


def comparison_fallback(category: Category) -> str | None:
    """O tipo de quem nao cai em nenhum (`[catalog].comparison_fallback`)."""
    return category.catalog.get("comparison_fallback")


_TYPES_CACHE: dict[tuple[str, str], tuple[code_rules.ComparisonType, ...]] = {}


def _comparison_types(name: str, config_hash: str, rows: tuple[dict[str, Any], ...]) -> tuple[code_rules.ComparisonType, ...]:
    key = (name, config_hash)
    if key not in _TYPES_CACHE:
        _TYPES_CACHE[key] = code_rules.compile_types(rows)
    return _TYPES_CACHE[key]


def must_agree(directory: Path | str | None = None) -> dict[str, tuple[str, ...]]:
    """Categoria PREVISTA do item -> atributos que tem de bater entre a descricao do PNCP
    e a linha do PDF (`[matching].must_agree`; fase 5 do plano). Vale para a categoria e
    para as categorias de onde ela traz itens-alvo (`target.from_categories`: a municao
    nao letal que o classificador poe em `municao`)."""
    out: dict[str, tuple[str, ...]] = {}
    for name, category in load(directory).items():
        names = tuple(category.matching.get("must_agree") or ())
        if not names:
            continue
        for source in (name, *((category.target or {}).get("from_categories") or {})):
            out[source] = tuple(dict.fromkeys((*out.get(source, ()), *names)))
    return out


def price_bands(directory: Path | str | None = None) -> dict[str, tuple[float | None, float | None]]:
    """Categoria -> (`confirm_below`, `confirm_above`): fora dessa faixa o preco so e
    publicado se foi conferido contra a linha do PDF (`[matching]`; fase 5 do plano)."""
    return {
        name: (category.matching.get("confirm_below"), category.matching.get("confirm_above"))
        for name, category in load(directory).items()
        if "confirm_below" in category.matching or "confirm_above" in category.matching
    }


def scope(directory: Path | str | None = None) -> scope_rules.ScopeRules:
    """As regras de escopo: as gerais de `_scope.toml` mais o `[scope]` de cada categoria
    (`scope_rules.ScopeRules`). Arquivo geral ausente = sem regra geral."""
    folder = Path(directory) if directory else default_dir()
    categories = load(folder)
    path = folder / SCOPE_FILE
    stamp = (path.stat().st_mtime_ns, path.stat().st_size) if path.exists() else None
    return _scope(str(folder), stamp, tuple(c.config_hash for c in categories.values()))


@lru_cache(maxsize=8)
def _scope(directory: str, stamp: tuple | None, hashes: tuple) -> scope_rules.ScopeRules:
    folder = Path(directory)
    path = folder / SCOPE_FILE
    try:
        general = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return scope_rules.build_rules(general, {name: c.scope for name, c in load(folder).items()})
    except (ValueError, tomllib.TOMLDecodeError) as exc:
        raise CategoryError(f"{SCOPE_FILE}: {exc}") from exc
