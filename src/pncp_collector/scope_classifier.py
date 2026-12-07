"""Modelo de escopo (plano do pipeline, fase 3): treino e carga. So banco + disco.

Responde, para o item de uma categoria coberta em que nenhuma regra de texto bateu, qual
a natureza dele (`scope_rules.SCOPES`). Mesmo tipo do classificador de categorias: TF-IDF
da descricao (palavras e caracteres) e do objeto da compra, mais a categoria, a unidade,
a faixa do preco estimado e o campo material/servico do PNCP como palavras
(`scope_rules.meta_tokens`), com regressao logistica. Roda na CPU, sem custo.

Os rotulos vem de `scope_labels` (decisoes tomadas com o documento na frente). O conjunto
de teste esta gravado la (`split = teste`) e nunca treina; a descricao de treino que
tambem aparece no teste sai do treino.

Limiares por categoria, escolhidos em previsoes feitas FORA da amostra de treino
(validacao cruzada agrupada pela descricao): `drop_below` e o maior valor de P(aquisicao)
abaixo do qual o item sai sem que as compras de verdade derrubadas (regras + modelo)
passem de `scope_max_false_drop`. Entre `drop_below` e `accept_at` o item fica
`indefinido` e segue para o PDF. Categoria em que o modelo nao consegue derrubar quase
nada dentro desse limite nao e coberta: fica so com as regras.

O modelo e DERIVADO (rotulos + este codigo + versao do scikit-learn): fica em `models/`,
fora do git.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer

from . import scope_rules
from .scope_rules import AQUISICAO, ScopeModel, ScopeRules

SCOPE_MODEL_FILE = "scope_classifier.joblib"
SCOPE_META_FILE = "scope_classifier.json"
OBJETO_MAX_CHARS = 400
TRAIN, TEST = "treino", "teste"
ACCEPT_AT = 0.5
#: abaixo disto de "nao compras" derrubadas na validacao, a categoria nao e coberta
MIN_CATCH = 0.2
#: exemplos de treino que a categoria precisa ter de cada lado (compra e resto) para o
#: modelo valer nela. Com menos, o limiar escolhido na validacao nao se sustenta (medido
#: em arma_nao_letal, 2026-12-06: 197 exemplos do resto, 9% das compras derrubadas no teste)
MIN_ROWS = 300

#: rotulo de `scope_labels` -> classe do modelo. O modelo responde so a natureza: `vago`
#: (falta dizer qual bem) e `outro_bem` (compra de um bem que nao e da categoria: trator,
#: reboque) sao compra. Quem tira o `outro_bem` e a exclusao por texto da categoria; como
#: classe propria ele derrubava compra de verdade ("carro eletrico", "caminhao pipa").
#: `preco_baixo` e `duvidoso` nao treinam: nao se sabe o que sao.
LABEL_CLASS = {
    "aquisicao": AQUISICAO,
    "vago": AQUISICAO,
    "locacao": scope_rules.LOCACAO,
    "servico": scope_rules.SERVICO,
    "seguro": scope_rules.SEGURO,
    "peca": scope_rules.PECA,
    "usado": scope_rules.USADO,
    "outro_bem": AQUISICAO,
}
#: rotulos que contam como "compra do bem da categoria" na medida
TRUE_LABEL = "aquisicao"
#: rotulos que ficam fora das duas contas da medida
UNSURE_LABELS = frozenset({"duvidoso"})


@dataclass(frozen=True)
class ScopeRow:
    """Um item rotulado, com o que as regras e o modelo leem."""

    category: str
    label: str
    split: str
    descricao: str
    objeto: str = ""
    unidade: str | None = None
    estimado: float | None = None
    material_ou_servico: str | None = None

    @property
    def features(self) -> tuple[str, str, str]:
        return features(self.category, self.descricao, self.objeto, self.unidade, self.estimado, self.material_ou_servico)


def features(category: str | None, descricao: str | None, objeto: str | None, unidade: str | None, estimado: float | None, material_ou_servico: str | None) -> tuple[str, str, str]:
    """A linha que o modelo le: (descricao, objeto, campos como palavras)."""
    return (
        scope_rules.plain(descricao),
        scope_rules.plain(objeto)[:OBJETO_MAX_CHARS],
        scope_rules.meta_tokens(category, unidade, estimado, material_ou_servico),
    )


# Funcoes nomeadas (nao lambdas) para o pipeline ser serializavel com joblib.


def pick_text(rows: Sequence[tuple[str, str, str]]) -> list[str]:
    return [r[0] for r in rows]


def pick_object(rows: Sequence[tuple[str, str, str]]) -> list[str]:
    return [r[1] for r in rows]


def pick_meta(rows: Sequence[tuple[str, str, str]]) -> list[str]:
    return [r[2] for r in rows]


def build_scope_pipeline(c: float = 8.0) -> Pipeline:
    def text(picker: Callable, **kwargs: Any) -> Pipeline:
        return Pipeline([("sel", FunctionTransformer(picker, validate=False)), ("tfidf", TfidfVectorizer(sublinear_tf=True, **kwargs))])

    union = FeatureUnion(
        [
            ("desc_palavras", text(pick_text, analyzer="word", ngram_range=(1, 2), min_df=2)),
            ("desc_caracteres", text(pick_text, analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=200_000)),
            ("objeto_palavras", text(pick_object, analyzer="word", ngram_range=(1, 2), min_df=2, max_features=100_000)),
            ("campos", text(pick_meta, analyzer="word", token_pattern=r"\S+", min_df=1)),
        ]
    )
    return Pipeline([("features", union), ("clf", LogisticRegression(C=c, max_iter=3000, class_weight="balanced"))])


# --- medida ---------------------------------------------------------------------------


def passes(row: ScopeRow, rules: ScopeRules, scope: str, is_excluded: Callable[[str, str], bool]) -> bool:
    """O item continua alvo da categoria: nao caiu na exclusao por texto e a natureza
    dele e a que a categoria quer."""
    return not is_excluded(row.category, row.descricao) and scope_rules.accepts(rules.nature(row.category), scope)


def scope_report(outcomes: Sequence[tuple[str, str, bool]]) -> dict[str, dict[str, Any]]:
    """As duas medidas da fase por categoria. `outcomes`: (categoria, rotulo, passou).

    `purchase_share`: dos itens que passam, quantos sao compra do bem (meta de viatura:
    85%). `false_drop`: das compras do bem, quantas foram derrubadas (meta: ate 2%).
    Os rotulos `duvidoso` ficam fora das duas contas."""
    report: dict[str, dict[str, Any]] = {}
    for category in sorted({o[0] for o in outcomes}):
        rows = [o for o in outcomes if o[0] == category and o[1] not in UNSURE_LABELS]
        kept = [o for o in rows if o[2]]
        true = [o for o in rows if o[1] == TRUE_LABEL]
        true_kept = sum(1 for o in true if o[2])
        report[category] = {
            "n": len(rows),
            "before_share": round(len(true) / len(rows), 4) if rows else None,
            "kept": len(kept),
            "purchase_share": round(true_kept / len(kept), 4) if kept else None,
            "true": len(true),
            "true_dropped": len(true) - true_kept,
            "false_drop": round((len(true) - true_kept) / len(true), 4) if true else None,
            "dropped_by_label": dict(Counter(o[1] for o in rows if not o[2])),
            "kept_by_label": dict(Counter(o[1] for o in kept)),
        }
    return report


def drop_unsafe_train(rows: Sequence[ScopeRow]) -> list[ScopeRow]:
    """As linhas que podem treinar: `split = treino`, rotulo com classe, e descricao que
    nao aparece no teste (senao o teste mediria memoria, nao aprendizado)."""
    test_texts = {scope_rules.plain(r.descricao) for r in rows if r.split == TEST}
    return [
        r
        for r in rows
        if r.split == TRAIN and r.label in LABEL_CLASS and scope_rules.plain(r.descricao) not in test_texts
    ]


def choose_threshold(
    inside: Sequence[float],
    is_true: Sequence[bool],
    in_model: Sequence[bool],
    rule_dropped: Sequence[bool],
    max_false_drop: float,
) -> tuple[float, float]:
    """(`drop_below`, fracao das nao-compras do dominio do modelo que ele derruba).

    `inside`: P(aquisicao) fora da amostra; `is_true`: e compra do bem; `in_model`: a
    linha chega ao modelo (nenhuma regra bateu); `rule_dropped`: a regra ja derrubou.
    Escolhe o maior limiar em que (compras derrubadas por regra + pelo modelo) dividido
    pelas compras nao passa de `max_false_drop`."""
    total_true = sum(is_true)
    if not total_true:
        return 0.0, 0.0
    budget = int(max_false_drop * total_true) - sum(1 for t, d in zip(is_true, rule_dropped) if t and d)
    true_scores = sorted(p for p, t, m in zip(inside, is_true, in_model) if t and m)
    if budget < 0:
        return 0.0, 0.0
    # derruba quem tem P < limiar: com `budget` compras permitidas, o limiar e a nota da
    # compra de numero `budget` (a contar de zero) entre as de menor nota
    threshold = min(ACCEPT_AT, true_scores[budget]) if budget < len(true_scores) else ACCEPT_AT
    others = [p for p, t, m in zip(inside, is_true, in_model) if m and not t]
    caught = sum(1 for p in others if p < threshold) / len(others) if others else 0.0
    return float(threshold), float(caught)


# --- treino ---------------------------------------------------------------------------


@dataclass
class ScopeTrainStats:
    model_id: str = ""
    rows_total: int = 0
    rows_train: int = 0
    rows_test: int = 0
    labels_train: dict[str, int] = field(default_factory=dict)
    thresholds: dict[str, dict[str, float]] = field(default_factory=dict)
    not_covered: dict[str, str] = field(default_factory=dict)
    validation: dict[str, Any] = field(default_factory=dict)
    test: dict[str, Any] = field(default_factory=dict)
    test_rules_only: dict[str, Any] = field(default_factory=dict)
    max_false_drop: float = 0.0
    rules_signature: str = ""
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return dict(vars(self))


def train_scope(
    rows: Sequence[ScopeRow],
    rules: ScopeRules,
    is_excluded: Callable[[str, str], bool],
    max_false_drop: float = 0.015,
    folds: int = 5,
) -> tuple[Pipeline, ScopeTrainStats]:
    """Treina o modelo de escopo e mede a cascata (exclusao, regras, modelo) no teste."""
    started = time.perf_counter()
    stats = ScopeTrainStats(rows_total=len(rows), max_false_drop=max_false_drop, rules_signature=rules.signature)
    train = drop_unsafe_train(rows)
    test = [r for r in rows if r.split == TEST]
    stats.rows_train, stats.rows_test = len(train), len(test)
    stats.labels_train = dict(Counter(LABEL_CLASS[r.label] for r in train))

    X = [r.features for r in train]
    y = [LABEL_CLASS[r.label] for r in train]
    groups = [x[0] for x in X]
    n_groups = len(set(groups))
    pipeline = build_scope_pipeline()
    cv = GroupKFold(n_splits=min(folds, n_groups))
    oof = cross_val_predict(pipeline, X, y, cv=cv, groups=groups, method="predict_proba")
    classes = sorted(set(y))
    inside = oof[:, classes.index(AQUISICAO)]

    ruled = [None if is_excluded(r.category, r.descricao) else rules.rule(r.category, r.descricao, r.unidade, r.estimado, r.objeto) for r in train]
    excluded = [is_excluded(r.category, r.descricao) for r in train]
    for category in sorted({r.category for r in train}):
        idx = [i for i, r in enumerate(train) if r.category == category]
        true = [train[i].label == TRUE_LABEL for i in idx]
        others = len(idx) - sum(true)
        if sum(true) < MIN_ROWS or others < MIN_ROWS:
            stats.not_covered[category] = f"poucos exemplos (compra {sum(true)}, resto {others})"
            continue
        rule_dropped = [excluded[i] or (ruled[i] is not None and not scope_rules.accepts(rules.nature(category), ruled[i][0])) for i in idx]
        in_model = [not excluded[i] and ruled[i] is None for i in idx]
        threshold, caught = choose_threshold([inside[i] for i in idx], true, in_model, rule_dropped, max_false_drop)
        stats.validation[category] = {"drop_below": round(threshold, 4), "caught": round(caught, 4), "rows": len(idx)}
        if caught < MIN_CATCH:
            stats.not_covered[category] = f"o modelo derruba so {caught:.0%} do resto dentro do limite"
            continue
        stats.thresholds[category] = {"accept_at": max(ACCEPT_AT, round(threshold, 4)), "drop_below": round(threshold, 4)}

    model = pipeline.fit(X, y)
    stats.model_id = datetime.now(timezone.utc).strftime("escopo-%Y%m%d-%H%M%S")
    loaded = as_scope_model(model, stats.model_id, stats.thresholds)
    stats.test = scope_report(cascade(test, rules, loaded, is_excluded))
    stats.test_rules_only = scope_report(cascade(test, rules, None, is_excluded))
    stats.seconds = round(time.perf_counter() - started, 1)
    return model, stats


def as_scope_model(model: Pipeline, model_id: str, thresholds: Mapping[str, Mapping[str, float]]) -> ScopeModel:
    return ScopeModel(
        model_id=model_id,
        classes=tuple(model.named_steps["clf"].classes_),
        thresholds={name: (float(t["accept_at"]), float(t["drop_below"])) for name, t in thresholds.items()},
        predict_proba=model.predict_proba,
    )


def scopes_for(
    items: Sequence[tuple[str | None, str | None, str | None, str | None, float | None, str | None]],
    rules: ScopeRules,
    model: ScopeModel | None,
) -> list[tuple[str, str]]:
    """(escopo, fonte) de cada item. `items`: (categoria, descricao, objeto, unidade,
    preco estimado, material/servico). O modelo so e chamado para os itens de categoria
    coberta em que nenhuma regra bateu, de uma vez."""
    out: list[tuple[str, str] | None] = []
    ask: list[int] = []
    for n, (category, descricao, objeto, unidade, estimado, _ms) in enumerate(items):
        ruled = rules.rule(category, descricao, unidade, estimado, objeto)
        if ruled is None and model is not None and model.covers(category) and rules.nature(category) != scope_rules.SERVICO:
            out.append(None)
            ask.append(n)
        else:
            out.append(ruled if ruled is not None else rules.decide(category, descricao, unidade, estimado, objeto=objeto))
    if ask:
        proba = model.predict_proba([features(*items[n]) for n in ask])
        for n, p in zip(ask, proba):
            category, descricao, objeto, unidade, estimado, _ms = items[n]
            out[n] = rules.decide(category, descricao, unidade, estimado, p, model, objeto)
    return out  # type: ignore[return-value]


def cascade(rows: Sequence[ScopeRow], rules: ScopeRules, model: ScopeModel | None, is_excluded: Callable[[str, str], bool]) -> list[tuple[str, str, bool]]:
    """(categoria, rotulo, passou) de cada linha, pela decisao inteira."""
    items = [(r.category, r.descricao, r.objeto, r.unidade, r.estimado, r.material_ou_servico) for r in rows]
    decided = scopes_for(items, rules, model)
    return [(r.category, r.label, passes(r, rules, scope, is_excluded)) for r, (scope, _source) in zip(rows, decided)]


# --- disco ----------------------------------------------------------------------------


def save(models_dir: Path, model: Pipeline, stats: ScopeTrainStats) -> None:
    models_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, models_dir / SCOPE_MODEL_FILE)
    (models_dir / SCOPE_META_FILE).write_text(json.dumps(stats.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def read_meta(models_dir: Path) -> dict[str, Any] | None:
    """Os metadados do modelo de escopo salvo, sem carregar o modelo. None = nao ha."""
    model_path, meta_path = models_dir / SCOPE_MODEL_FILE, models_dir / SCOPE_META_FILE
    if not model_path.exists() or not meta_path.exists():
        return None
    return json.loads(meta_path.read_text(encoding="utf-8"))


def load(models_dir: Path) -> ScopeModel | None:
    meta = read_meta(models_dir)
    if meta is None:
        return None
    return as_scope_model(joblib.load(models_dir / SCOPE_MODEL_FILE), meta["model_id"], meta.get("thresholds") or {})


def prediction_tag(models_dir: Path, rules: ScopeRules) -> str:
    """O que identifica a parte de escopo de uma previsao: o modelo de escopo salvo e as
    regras em vigor. Mudou qualquer um, o item precisa de previsao nova."""
    meta = read_meta(models_dir)
    model_id = meta["model_id"].replace("escopo-", "") if meta else "sem"
    return f"e{model_id}-r{rules.signature}"


__all__ = [
    "LABEL_CLASS",
    "SCOPE_META_FILE",
    "SCOPE_MODEL_FILE",
    "ScopeRow",
    "ScopeTrainStats",
    "as_scope_model",
    "build_scope_pipeline",
    "cascade",
    "choose_threshold",
    "drop_unsafe_train",
    "features",
    "load",
    "passes",
    "pick_meta",
    "pick_object",
    "pick_text",
    "prediction_tag",
    "read_meta",
    "save",
    "scope_report",
    "scopes_for",
    "train_scope",
]
