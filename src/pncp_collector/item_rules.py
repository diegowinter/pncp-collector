"""Fase 4: regras da rotulagem de itens. Puro: nada de rede nem banco.

A fase 3 olha o objeto da capa; esta olha a DESCRICAO DO ITEM, que e onde o
produto aparece de verdade. O rotulo e por descricao distinta (normalizada), e
o destino dele e o conjunto de treino do classificador local de itens, nao a
classificacao de producao: o modelo de decisoes e o rotulador, o modelo
treinado e quem vai classificar os milhoes de itens.

Perguntas feitas ao modelo (endpoint de decisoes do OpenRouter):

    categoria  choice  uma das 15 categorias de interesse ou `outros`
    interesse  noul    e um produto/servico completo de uma das 15 categorias?

14 categorias e seus criterios seguem o classificador de itens do
pesquisa-de-precos-pncp (core/classification/categories.py), condensados; a 15a,
`camera_corporal`, e nossa (2026-12-05). Cada categoria e definida num arquivo so,
`categories/<nome>.toml` (criterio, termos da peneira, grupo da capa, regra de texto);
este modulo le de la. Para acrescentar outra: criar o arquivo dela e
`triar-itens --padrao` para rotular so a vizinhanca antes de retreinar
(README, "Acrescentar uma categoria").
Grafia de servicos: `servico_*` (convencao deste repositorio).

A PENEIRA (SIEVE_PATTERN) e a regex que escolhe as descricoes candidatas para
a amostra de treino. E proposital que erre para mais: pistola de cola e calibre
de cateter entram, e e bom que entrem, porque viram negativos dificeis.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import categories, scope_rules
from .categories import OUTROS
from .models import LabelStatus

__all__ = [
    "CATEGORIAS",
    "CATEGORY_RULES",
    "OUTROS",
    "RULED_CATEGORIES",
    "SIEVE_PATTERN",
    "ItemLabelDecision",
    "ItemLabelStats",
    "build_item_questions",
    "build_item_state",
    "decide_item",
    "excluded",
    "forces_interest",
    "normalize_descricao",
    "rule_category",
    "sieve_regex",
]

# As categorias moram em `categories/<nome>.toml` (modulo `categories`); os tres
# dicionarios abaixo sao montados de la e nao se editam aqui.

# categoria -> criterio (o que ENTRA e o que NAO ENTRA), na ordem do campo `order` do
# arquivo: a do classificador de itens, com "outros" por ultimo (e o fallback).
CATEGORIAS: dict[str, str] = categories.criteria()

# Regex da peneira, em sintaxe do Postgres (ARE): `\y` e fronteira de palavra. Usada em
# `descricao ~* :pattern`. Para Python, ver sieve_regex(). E a uniao dos termos
# (`sieve.patterns`) de todas as categorias.
SIEVE_PATTERN = categories.sieve_pattern()

# Regras por texto: categoria -> (nome inequivoco do item, comeco de descricao que e
# acessorio, comeco de descricao generica); a tabela `[rule]` do arquivo da categoria.
# Valem na PREVISAO (item_classifier) e sao as UNICAS que decidem a categoria: o modelo
# nao opina nela. Existem para categoria com poucos exemplos (medicao de 2026-12-05 no
# arquivo de camera_corporal). O nome e raro e sem homonimo; o acessorio se reconhece pelo
# substantivo que abre a descricao ("estacao base para cameras corporais"); a descricao
# generica ("Camera Video", nome de classe do catalogo) vale quando o OBJETO da compra
# traz o nome.
CATEGORY_RULES: dict[str, tuple[str, str, str]] = categories.category_rules()
RULED_CATEGORIES = frozenset(CATEGORY_RULES)


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern.replace(r"\y", r"\b"), re.IGNORECASE)


_CATEGORY_RULES = {c: tuple(_compile(p) for p in ps) for c, ps in CATEGORY_RULES.items()}


def rule_category(descricao: str, objeto: str | None = None) -> str | None:
    """A categoria que a regra por texto da a este item, ou None. A exclusao por texto
    da categoria (`[exclusion]`) vale aqui tambem: sem isso, "Camera Video tipo: cftv"
    em compra cujo objeto citava camera corporal entrava pela descricao generica (fase 8)."""
    for category, (include, exclude, generic) in _CATEGORY_RULES.items():
        if exclude.search(descricao) or excluded(category, descricao):
            continue
        if include.search(descricao):
            return category
        if objeto and generic.search(descricao) and include.search(objeto):
            return category
    return None


# Exclusao por texto (`[exclusion]` do arquivo da categoria): descricao que NAO e da
# categoria mesmo quando o modelo a escolhe (trator e reboque em `viatura`, simulacro e
# spray de silicone em `arma_nao_letal`). Regex escrita para o texto sem acento e em
# minusculas (`scope_rules.plain`): `starts` vale no comeco da descricao, depois de
# numero, marcador e "item 3 -"; `contains`, em qualquer lugar dela. O item excluido vai
# para `outros`, sem interesse. So a descricao decide: excluir pelo objeto da compra
# tirava bastao de verdade de compra que tambem tinha airsoft (medido em 2026-12-06).
_EXCLUSION_KEYS = ("starts", "contains")


def _exclusions() -> dict[str, tuple[re.Pattern[str] | None, ...]]:
    found = {}
    for name, category in categories.load().items():
        patterns = tuple(category.exclusion.get(key) for key in _EXCLUSION_KEYS)
        if any(patterns):
            found[name] = tuple(scope_rules.compile_rule(p) if p else None for p in patterns)
    return found


_EXCLUSIONS = _exclusions()


def excluded(category: str, descricao: str) -> bool:
    """A descricao esta na exclusao por texto desta categoria?"""
    rule = _EXCLUSIONS.get(category)
    if rule is None:
        return False
    starts, contains = rule
    text = scope_rules.plain(descricao)
    if starts is not None and starts.match(scope_rules.start_of(text)):
        return True
    return contains is not None and contains.search(text) is not None


# Interesse por texto (`target.interest_pattern`): descricao que o classificador costuma
# deixar em `outros` ou abaixo do limiar e que e alvo de uma categoria ("projetil nao
# letal de borracha", "lancador 40 mm"). Ganha interesse 1 na previsao, para ter o
# resultado buscado; quem a poe na categoria e o `[target]` (`publish_rules`).
_INTEREST = tuple(
    _compile(category.target["interest_pattern"])
    for category in categories.load().values()
    if category.target.get("interest_pattern")
)


def forces_interest(descricao: str) -> bool:
    return any(pattern.search(descricao) for pattern in _INTEREST)


def sieve_regex() -> re.Pattern[str]:
    """A mesma peneira para Python (fronteira de palavra `\\b`)."""
    return _compile(SIEVE_PATTERN)


_SPACES = re.compile(r"\s+")


def normalize_descricao(descricao: str) -> str:
    """Chave de `item_labels`. Tem de bater com o SQL em db.py:
    lower(regexp_replace(btrim(descricao), '\\s+', ' ', 'g'))."""
    return _SPACES.sub(" ", descricao.strip()).lower()


_DOMINIO = (
    "pesquisa de precos de itens de seguranca publica: armamento, municao, protecao "
    "balistica, fardamento operacional, viaturas, radios e equipamentos de TI, cameras "
    "corporais, drones, bicicletas de patrulha, concursos/TAF, monitoramento eletronico e "
    "controle de acesso"
)


def build_item_questions() -> dict[str, dict[str, Any]]:
    """As perguntas tipadas do endpoint de decisoes. Deterministico (vai para o log)."""
    return {
        "categoria": {
            "type": "choice",
            "instructions": (
                "Classifique o ITEM descrito (nao a compra) numa unica categoria. Considere o "
                "produto-fim completo: peca, acessorio, suprimento, servico ou locacao do "
                f"produto vao para '{OUTROS}', salvo quando o criterio da categoria diz que "
                "a locacao ou o servico entram. O objeto da compra e so contexto; a descricao "
                "do item decide."
            ),
            "criteria": dict(CATEGORIAS),
        },
        "interesse": {
            "type": "noul",
            "instructions": (
                f"O item e um produto ou servico completo de interesse para {_DOMINIO}, isto "
                f"e, cabe numa das categorias que nao sao '{OUTROS}'?"
            ),
            "criteria": {
                "true": "Produto-fim ou servico completo de uma das 15 categorias.",
                "false": (
                    "Peca, acessorio, suprimento, consumivel, locacao ou manutencao que o "
                    "criterio da categoria nao aceita, ou item de outra area (saude, alimentos, construcao, expediente, limpeza...)."
                ),
            },
        },
    }


def build_item_state(
    descricao: str,
    *,
    objeto: str | None = None,
    unidade_medida: str | None = None,
    valor_unitario_estimado: Decimal | float | None = None,
    material_ou_servico_nome: str | None = None,
) -> dict[str, str]:
    """O estado enviado ao modelo. So o que ajuda a decidir; a descricao manda."""
    state = {"descricao_do_item": descricao.strip()}
    if material_ou_servico_nome:
        state["material_ou_servico"] = material_ou_servico_nome
    if unidade_medida:
        state["unidade"] = unidade_medida.strip()
    if valor_unitario_estimado is not None:
        state["valor_unitario_estimado_reais"] = f"{Decimal(str(valor_unitario_estimado)):.2f}"
    if objeto:
        state["objeto_da_compra"] = objeto.strip()[:600]
    return state


@dataclass
class ItemLabelDecision:
    """O que vai para a linha de `item_labels`."""

    status: str
    category: str | None = None
    confidence: float | None = None
    interest: float | None = None
    probabilities: dict[str, float] = field(default_factory=dict)
    error: str | None = None


def decide_item(answers: dict[str, Any]) -> ItemLabelDecision:
    """Da resposta do modelo ao rotulo. Nao ha limiar aqui: o rotulo e a escolha
    do modelo, e as probabilidades ficam na linha para o treino decidir o que
    fazer com a faixa de duvida."""
    try:
        categoria = answers["categoria"]
        choice = str(categoria["choice"])
        probabilities = {
            str(k): round(float(v), 4) for k, v in (categoria.get("probabilities") or {}).items()
        }
        interest = float(answers["interesse"]["noul"])
    except (KeyError, TypeError, ValueError) as exc:
        return ItemLabelDecision(status=LabelStatus.ERRO, error=f"resposta inesperada: {exc!r}")
    if choice not in CATEGORIAS:
        return ItemLabelDecision(
            status=LabelStatus.ERRO, error=f"categoria desconhecida: {choice!r}"
        )
    confidence = _as_float(categoria.get("confidence"))
    if confidence is None:
        confidence = probabilities.get(choice)
    return ItemLabelDecision(
        status=LabelStatus.OK,
        category=choice,
        confidence=confidence,
        interest=round(interest, 4),
        probabilities=probabilities,
    )


def _as_float(value: Any) -> float | None:
    try:
        return None if value is None else round(float(value), 4)
    except (TypeError, ValueError):
        return None


@dataclass
class ItemLabelStats:
    labels_before: Counter = field(default_factory=Counter)
    labels_after: Counter = field(default_factory=Counter)
    seeded: Counter = field(default_factory=Counter)
    processed: int = 0
    decided: Counter = field(default_factory=Counter)
    categories: Counter = field(default_factory=Counter)
    calls: int = 0
    errors: Counter = field(default_factory=Counter)
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "labels_before": dict(self.labels_before),
            "labels_after": dict(self.labels_after),
            "seeded": dict(self.seeded),
            "processed": self.processed,
            "decided": dict(self.decided),
            "categories": dict(self.categories),
            "calls": self.calls,
            "errors": dict(self.errors),
            "cost_usd": round(self.cost_usd, 6),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "seconds": round(self.seconds, 1),
        }
