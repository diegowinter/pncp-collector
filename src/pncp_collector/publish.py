"""Le do banco o que `publish_rules` precisa: os precos-alvo das categorias ativas e o
contexto para decidir o destino de cada um. Usado pelas etapas `pdfs`, `casar`,
`codificar` e `publicar` e pelo `medir`. As regras estao em `publish_rules`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any

from . import categories as category_files
from . import code_rules
from .publish_rules import Context, Decision, Price, decisions_by_description, in_scope, target_category, target_rules

_DECISION_FIELDS = tuple(Decision.__dataclass_fields__)


def load_targets(
    repo: Any,
    categories: Mapping[str, Any],
    active: Iterable[str],
    min_interest: float,
    compra_keys: Sequence[str] | None = None,
) -> list[Price]:
    """Precos-alvo: resultado valido de item de interesse que e alvo de categoria ativa
    (por ITEM, nao por compra). `compra_keys` restringe a um piloto."""
    rules = target_rules(categories, active)
    wanted = set(compra_keys) if compra_keys is not None else None
    prices: list[Price] = []
    for row in repo.valid_interest_prices(min_interest):
        if wanted is not None and row[0] not in wanted:
            continue
        category = target_category(row[3], row[4], rules)
        if category is None:
            continue
        prices.append(
            Price(
                compra_key=row[0],
                numero_item=row[1],
                sequencial_resultado=row[2],
                category=category,
                descricao=row[4],
                unidade=row[5],
                estimado=row[6],
                quantidade=row[7],
                valor=row[8],
                fornecedor=row[9],
                data_resultado=row[10],
                match_status=row[11],
                match_reason=row[12],
                material_ou_servico=row[13],
                scope=row[14] if len(row) > 14 else None,
                scope_source=row[15] if len(row) > 15 else None,
                is_winner=bool(row[16]) if len(row) > 16 and row[16] is not None else True,
                criterio=row[17] if len(row) > 17 else None,
            )
        )
    return prices


def decision_from_row(row: Any) -> Decision:
    return Decision(**{name: getattr(row, name) for name in _DECISION_FIELDS})


def load_families(repo: Any, categories: Mapping[str, Any], names: Iterable[str], this_year: int) -> dict[str, code_rules.Family]:
    """Categoria -> a familia dela no catalogo, lida para o conferidor de codigo (fase 6).
    So as categorias pedidas que dizem o que conferir ou tem tipos de comparacao."""
    families: dict[str, code_rules.Family] = {}
    for name in sorted(set(names)):
        category = categories.get(name)
        if category is None:
            continue
        rules = category_files.code_rules_for(category, this_year)
        if not rules.names and not rules.types:
            continue
        items = [
            code_rules.CatalogItem(code=code, class_code=class_code, class_name=class_name or "", description=descricao or "", tipo=tipo, context=context or "")
            for tipo, code, descricao, class_code, class_name, context in repo.catalog_family_items(category_files.family_classes(category))
        ]
        families[name] = code_rules.Family(items, rules)
    return families


def load_context(repo: Any, categories: Mapping[str, Any], prices: Sequence[Price], config: Any, min_interest: float) -> Context:
    """O contexto de `publish_rules.decide` para estes precos."""
    inputs = repo.publish_inputs()
    matches: dict[tuple[str, int, int], list[Any]] = {}
    for match in inputs["matches"]:
        matches.setdefault(tuple(match[:3]), []).append(match)
    cover_link: dict[str, str] = {}
    for doc_id, url in inputs["cover_links"]:
        cover_link.setdefault(doc_id, url)
    weak: dict[tuple[str, int, int], list[str]] = {}
    for *key, reason in inputs.get("weak", ()):
        weak.setdefault(tuple(key), []).append(reason)
    decisions = {row.description_key: decision_from_row(row) for row in repo.description_decisions()}
    codes = {(d.catalog_tipo or "material", d.item_code) for d in decisions.values() if d.item_code}
    compra_keys = sorted({p.compra_key for p in prices})
    rules = category_files.scope()
    # O contrato de fornecedor que nao venceu nenhum item ativo nao e lido (fase 4 do
    # plano): nao pode contar como arquivo por ler nem como arquivo listado.
    winners = repo.winners_by_compra({p.key for p in prices if in_scope(p, rules)})
    waiting, listed = repo.file_wait_state(
        min_interest, compra_keys, config.download_max_attempts, config.extraction_max_attempts, winners
    )
    open_offers = repo.open_match_offers(compra_keys, config.extraction_max_attempts)
    return Context(
        categories=categories,
        matches=matches,
        documents={(d[0], d[1]): d for d in inputs["documents"]},
        uf_by_cnpj=dict(inputs["uf_by_cnpj"]),
        cover_link=cover_link,
        decisions=decisions,
        catalog_items=repo.catalog_items_by_code(codes),
        waiting_files=waiting,
        listed_files=frozenset(listed),
        open_for_model=frozenset(key for offers in open_offers.values() for key in offers),
        scope_rules=rules,
        weak=weak,
        price_bands=category_files.price_bands(),
        today=date.today(),
        by_description=decisions_by_description(decisions.values()),
        families=load_families(repo, categories, {p.category for p in prices}, date.today().year),
    )
