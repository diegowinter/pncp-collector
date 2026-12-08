"""Regras puras do comando `categoria` (plano do pipeline, fase 7): a ordem dos seis
passos e o que cada um exige, o arquivo-modelo de uma categoria nova, a escolha entre
modelo e regra de texto, a trava do treino, a proposta de catalogo (classes, atributos e
tipos de comparacao) e o texto dela no TOML, o sorteio do piloto e a leitura da
conferencia das linhas. Sem rede e sem banco; quem executa e `category_flow`.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

STEPS = ("criar", "rotular", "treinar", "catalogo", "piloto", "ativar")

RASCUNHO, ROTULADA, TREINADA, PILOTO, ATIVA, PAUSADA = "rascunho", "rotulada", "treinada", "piloto", "ativa", "pausada"
_RANK = {RASCUNHO: 0, ROTULADA: 1, TREINADA: 2, PILOTO: 3, ATIVA: 4, PAUSADA: 4}

#: o estado que o passo anterior tem de ter deixado para este rodar
_NEEDS = {"criar": None, "rotular": RASCUNHO, "treinar": ROTULADA, "catalogo": TREINADA, "piloto": TREINADA, "ativar": PILOTO}
_PREVIOUS = {"treinar": "rotular", "catalogo": "treinar", "piloto": "treinar", "ativar": "piloto"}
#: o estado em que a categoria fica quando o passo fecha (`catalogo` nao muda o estado:
#: fica em `progress`)
_LEAVES = {"rotular": ROTULADA, "treinar": TREINADA, "piloto": PILOTO, "ativar": ATIVA}

PLACEHOLDER = "PREENCHER"
#: com menos descricoes rotuladas que isto o classificador erra para os dois lados (na
#: camera corporal, 20 descricoes: reconhecia 9 de 19 e marcava 47 itens a toa); as
#: categorias que o modelo decide tem de 46 (`testes_proficiencia`) para cima
MIN_MODEL_EXAMPLES = 40
#: uma categoria ativa nao pode perder mais que isto dos itens dela num retreino
MAX_ACTIVE_LOSS = 0.01
PILOT_COMPRAS = 200
PILOT_LINES = 100
#: das linhas conferidas do piloto, quantas tem de estar certas em escopo, casamento e
#: preco para a categoria poder ser ativada
PILOT_GOAL = 0.90
QUESITOS = ("escopo", "casamento", "preco", "codigo", "enriquecida", "linha")
ESSENTIAL = ("escopo", "casamento", "preco")
OK = "ok"


def rank(status: str | None) -> int:
    return _RANK.get(status or RASCUNHO, 0)


def advanced(status: str | None, step: str) -> str:
    """O estado depois que `step` fecha: nunca volta atras (rodar `rotular` de novo numa
    categoria ativa nao a desativa)."""
    target = _LEAVES.get(step)
    current = status or RASCUNHO
    if target is None or rank(current) >= rank(target):
        return current
    return target


def blocked(step: str, status: str | None, progress: Mapping[str, Any] | None, has_file: bool = True) -> str | None:
    """Por que `step` nao pode rodar agora, ou None. Um passo nao roda se o anterior
    nao fechou."""
    if step not in STEPS:
        return f"passo desconhecido: {step}. Use um de: {', '.join(STEPS)}"
    progress = progress or {}
    if step == "criar":
        return None
    if not has_file:
        return "a categoria ainda nao tem arquivo: rode o passo `criar`"
    if step == "rotular":
        if rank(status) == 0 and not (progress.get("criar") or {}).get("closed_at"):
            return "o passo `criar` nao fechou: preencha o arquivo da categoria e rode `criar` de novo"
        return None
    needed = _NEEDS[step]
    if rank(status) < rank(needed):
        return f"a categoria esta em `{status or RASCUNHO}`: o passo `{_PREVIOUS[step]}` nao fechou"
    if step == "piloto" and not (progress.get("catalogo") or {}).get("confirmed_at"):
        return "o passo `catalogo` nao foi confirmado: rode `catalogo` e depois `catalogo --confirmar`"
    return None


def next_step(status: str | None, progress: Mapping[str, Any] | None) -> str | None:
    """O proximo passo de uma categoria (para o `status`), ou None se ja esta ativa."""
    progress = progress or {}
    level = rank(status)
    if level >= rank(ATIVA):
        return None
    if level >= rank(PILOTO):
        return "ativar"
    if level >= rank(TREINADA):
        return "piloto" if (progress.get("catalogo") or {}).get("confirmed_at") else "catalogo"
    if level >= rank(ROTULADA):
        return "treinar"
    return "rotular" if (progress.get("criar") or {}).get("closed_at") else "criar"


# --- criar -------------------------------------------------------------------------

_NAME = re.compile(r"^[a-z][a-z0-9_]{2,38}$")


def valid_name(name: str) -> bool:
    return bool(_NAME.match(name))


def template(name: str, order: int, cover_group: str) -> str:
    """O arquivo de uma categoria nova, para preencher. Passa na conferencia de
    `categories` como esta (assim o resto do sistema continua carregando), mas o passo
    `criar` so fecha quando o criterio e a peneira estiverem preenchidos."""
    return f'''# Categoria `{name}`: tudo o que a define mora aqui (formato em docs/plano_pipeline/CONTRATOS.md, secao 7).
# Criada pelo comando `categoria {name} criar`. Preencha o criterio e a peneira e rode o
# comando de novo: ele mostra quantos itens a peneira pega e 50 exemplos.
name = "{name}"
order = {order}                # posicao na lista que o rotulador le; `outros` por ultimo
cover_group = "{cover_group}"

[criterion]
# O texto que o rotulador le. Diga o que ENTRA e o que NAO ENTRA, com os nomes que
# aparecem nas compras. Categorias vizinhas (as que confundem) vao em `neighbors`.
includes = "{PLACEHOLDER}: o que entra na categoria"
excludes = ""
neighbors = []

[sieve]
# Os nomes do item, com plural e apelidos, e a vizinhanca que confunde (vira exemplo do
# que NAO e). Regex em sintaxe do Postgres (ARE): `\\y` e fronteira de palavra.
patterns = [
]

# [rule]
# So para categoria PEQUENA (menos de {MIN_MODEL_EXAMPLES} descricoes rotuladas): a regra de texto decide
# sozinha, o modelo nao opina. O passo `treinar` avisa se for o caso e mede a regra.
# name = 'nome inequivoco do item'
# accessory = '^\\W*(comeco de descricao que denuncia acessorio|...)'
# generic = '^\\W*comeco generico que so vale se o OBJETO da compra traz o nome'

[scope]
# A natureza que a categoria quer: "aquisicao" (so compra), "locacao", "ambos" ou
# "servico". Locacao, seguro e peca nunca sao descartados: ficam marcados no item.
nature = "aquisicao"
# Nomes do bem no objeto da compra, para a regra geral de locacao: so vale "locacao de
# <bem>". Texto sem acento e em minusculas. So para bem que pode ser alugado.
# object_nouns = 'nome do bem'

# [scope.starts]
# peca = '(comecos de descricao de peca ou acessorio avulso)\\y'
'''


def unfilled(includes: str, sieve: Sequence[str]) -> list[str]:
    """O que ainda falta preencher no arquivo para o passo `criar` fechar."""
    missing = []
    if not includes.strip() or includes.strip().upper().startswith(PLACEHOLDER):
        missing.append("o criterio (`[criterion] includes`)")
    if not sieve:
        missing.append("a peneira (`[sieve] patterns`)")
    return missing


def next_order(orders: Mapping[str, int], outros: str = "outros") -> int:
    """A primeira posicao livre antes de `outros` (que tem de ser o ultimo)."""
    used = {order for name, order in orders.items() if name != outros}
    order = 1
    while order in used:
        order += 1
    return order


# --- treinar -----------------------------------------------------------------------


@dataclass(frozen=True)
class Decider:
    """Quem decide a categoria na previsao: o modelo ou a regra de texto do arquivo."""

    by: str  # "modelo" | "regra" | "falta_regra"
    examples: int
    note: str = ""


def decider(examples: int, has_rule: bool) -> Decider:
    """Categoria com poucas descricoes rotuladas e decidida so pela regra de texto. A
    regra e escrita por gente (`[rule]` do arquivo); sem ela, a categoria pequena nao
    pode seguir."""
    if examples < MIN_MODEL_EXAMPLES:
        if has_rule:
            return Decider("regra", examples, f"{examples} descricoes rotuladas: categoria pequena, decide a regra de texto")
        return Decider(
            "falta_regra",
            examples,
            f"so {examples} descricoes rotuladas (minimo para o modelo: {MIN_MODEL_EXAMPLES}): preencha `[rule]` no arquivo da categoria",
        )
    if has_rule:
        return Decider("regra", examples, f"{examples} descricoes rotuladas: ja da para o modelo aprender; para isso, tire `[rule]` do arquivo")
    return Decider("modelo", examples, f"{examples} descricoes rotuladas: decide o modelo")


@dataclass
class TrainGate:
    """O que o retreino mudaria, e se o modelo novo pode entrar no lugar do atual."""

    ok: bool = True
    reasons: list[str] = field(default_factory=list)
    #: categoria -> (itens antes, sairam, entraram)
    moves: dict[str, tuple[int, int, int]] = field(default_factory=dict)


def train_gate(
    before: Sequence[str],
    after: Sequence[str],
    active: Iterable[str],
    validation_before: float | None,
    validation_after: float | None,
    max_loss: float = MAX_ACTIVE_LOSS,
) -> TrainGate:
    """`before` e `after`: a categoria de cada item comparado (o item sem interesse conta
    como `outros`), na mesma ordem. O modelo novo so entra se o acerto na lista de
    conferencia humana nao cair e nenhuma categoria ativa perder mais de `max_loss` dos
    itens que tinha."""
    gate = TrainGate()
    had = Counter(before)
    left = Counter(b for b, a in zip(before, after) if a != b)
    entered = Counter(a for b, a in zip(before, after) if a != b)
    for name in sorted(set(had) | set(entered)):
        gate.moves[name] = (had[name], left[name], entered[name])
    if validation_before is not None and validation_after is not None and validation_after < validation_before - 1e-9:
        gate.ok = False
        gate.reasons.append(f"o acerto na lista de conferencia humana caiu de {validation_before:.4f} para {validation_after:.4f}")
    for name in sorted(set(active)):
        if had[name] and left[name] / had[name] > max_loss:
            gate.ok = False
            gate.reasons.append(f"a categoria ativa `{name}` perderia {left[name]} de {had[name]} itens ({100 * left[name] / had[name]:.1f}%; limite {100 * max_loss:g}%)")
    return gate


# --- catalogo ----------------------------------------------------------------------


@dataclass(frozen=True)
class ClassVote:
    tipo: str
    class_code: int
    name: str
    #: de cada 100 descricoes da categoria, quantas tem esta classe como a mais parecida
    share: float
    examples: tuple[str, ...] = ()


def rank_classes(
    votes: Sequence[tuple[str, int] | None],
    names: Mapping[tuple[str, int], str],
    examples: Mapping[tuple[str, int], Sequence[str]] | None = None,
    min_share: float = 0.05,
    limit: int = 8,
) -> list[ClassVote]:
    """`votes`: para cada descricao da categoria, a classe do catalogo do item mais
    parecido (None = nada parecido). Ficam as classes com ao menos `min_share` dos votos."""
    total = len(votes)
    if not total:
        return []
    counts = Counter(v for v in votes if v is not None)
    out = [
        ClassVote(key[0], key[1], names.get(key, ""), n / total, tuple((examples or {}).get(key, ())[:3]))
        for key, n in counts.most_common()
        if n / total >= min_share
    ]
    return out[:limit]


def propose_attributes(description_share: Mapping[str, float], item_share: Mapping[str, float], minimum: float = 0.30) -> list[str]:
    """Atributos que vale conferir entre a descricao e o item do catalogo: os que as
    descricoes da categoria E os itens da familia afirmam com frequencia. O corte e alto
    de proposito: os leitores de atributo foram escritos para viatura e nao letal, e em
    outra categoria leem outra coisa (`capacidade`, de espargidor, le o peso do drone em
    25% das descricoes). Atributo errado derruba codigo certo; na duvida, nenhum."""
    return [name for name in description_share if description_share[name] >= minimum and item_share.get(name, 0.0) >= minimum]


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def propose_types(category: str, classes: Sequence[tuple[int, str]]) -> tuple[list[dict[str, Any]], str]:
    """Um tipo de comparacao por classe da familia e um tipo para o que sobra. Com uma
    classe so (ou nenhuma), um tipo unico com o nome da categoria. Devolve (tipos, nome
    do tipo de quem nao cai em nenhum)."""
    if len(classes) <= 1:
        return [{"name": category, "label": category.replace("_", " ").capitalize()}], category
    types: list[dict[str, Any]] = []
    seen: set[str] = set()
    for code, name in classes:
        kind = slug(name) or f"classe_{code}"
        if kind in seen:
            kind = f"{kind}_{code}"
        seen.add(kind)
        types.append({"name": kind, "label": name.capitalize(), "classes": [code]})
    fallback = f"{category}_outro"
    types.append({"name": fallback, "label": "Outro"})
    return types, fallback


def _toml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def catalog_toml(
    text: str,
    classes: Sequence[Mapping[str, Any]],
    attributes: Sequence[str],
    types: Sequence[Mapping[str, Any]],
    fallback: str | None,
    today: str,
) -> str:
    """O arquivo da categoria com a proposta de catalogo escrita nele: so o que falta
    (classes, se nao houver nenhuma; atributos; tipo de quem sobra; tipos). Nao mexe no
    que ja esta escrito. Levanta ValueError se o resultado nao for TOML valido."""
    data = tomllib.loads(text)
    catalog = data.get("catalog") or {}
    lines: list[str] = []
    if classes and not catalog.get("classes"):
        lines.append("classes = [")
        for row in classes:
            lines.append(f'    {{ tipo = "{row["tipo"]}", class_code = {int(row["class_code"])}, confidence = "proposta" }},  # {row.get("name", "")}')
        lines.append("]")
    if attributes and not catalog.get("attributes"):
        lines.append("attributes = [" + ", ".join(_toml_string(a) for a in attributes) + "]")
    if fallback and not catalog.get("comparison_fallback"):
        lines.append(f"comparison_fallback = {_toml_string(fallback)}")
    note = f"# PROPOSTA do comando `categoria ... catalogo` em {today}: confira e depois rode `catalogo --confirmar`."
    out = text.rstrip("\n") + "\n"
    if lines:
        block = [note, *lines]
        header = re.search(r"(?m)^\[catalog\][ \t]*(#.*)?$", out)
        if header:
            end = header.end()
            out = out[:end] + "\n" + "\n".join(block) + out[end:]
        else:
            out += "\n[catalog]\n" + "\n".join(block) + "\n"
    if types and not data.get("comparison_types"):
        out += "\n" + note + "\n"
        for row in types:
            out += "\n[[comparison_types]]\n"
            out += f"name = {_toml_string(row['name'])}\n"
            if row.get("label"):
                out += f"label = {_toml_string(row['label'])}\n"
            if row.get("classes"):
                out += "classes = [" + ", ".join(str(int(c)) for c in row["classes"]) + "]\n"
    try:
        tomllib.loads(out)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"a proposta nao coube no arquivo: {exc}") from exc
    return out


# --- piloto ------------------------------------------------------------------------


def _order(key: Any) -> str:
    return hashlib.md5(repr(key).encode()).hexdigest()


def pick(keys: Iterable[Any], count: int) -> list[Any]:
    """Sorteio estavel (pelo md5 da chave): rodar de novo escolhe as mesmas."""
    return sorted(sorted(set(keys), key=_order)[:count])


def funnel(outcomes: Iterable[Any]) -> list[tuple[str, str, str, int]]:
    """(etapa, situacao, motivo, precos) do piloto, do maior para o menor."""
    counts = Counter((o.stage, o.status, o.reason or "") for o in outcomes)
    return [(stage, status, reason, n) for (stage, status, reason), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


#: colunas do arquivo de conferencia: a identificacao, o que o revisor le e, vazias, as
#: da resposta (as mesmas da auditoria B, `GABARITO.md`)
PILOT_ID = ("id", "compra_key", "numero_item", "sequencial_resultado")
PILOT_READ = (
    ("descricao_pncp", "descricao_pncp"),
    ("descricao_especifica", "descricao_especifica"),
    ("descricao_enriquecida", "descricao_enriquecida"),
    ("fornecedor", "fornecedor"),
    ("valor_homologado", "valor_homologado"),
    ("quantidade", "quantidade"),
    ("unidade", "unidade"),
    ("codigo_catalogo", "codigo_catalogo"),
    ("nome_catalogo", "nome"),
    ("tipo_comparacao", "tipo_comparacao"),
    ("avisos", "warnings"),
    ("link_pdf", "link_pdf"),
)
PILOT_COLUMNS = (*PILOT_ID, *(title for title, _ in PILOT_READ), *QUESITOS, "obs")


def pilot_lines(rows: Sequence[Mapping[str, Any]], count: int = PILOT_LINES) -> list[dict[str, str]]:
    """As linhas publicadas do piloto que vao para a conferencia: ate `count`, por
    sorteio estavel, com as colunas da resposta vazias."""
    by_key = {(row["compra_key"], row["numero_item"], row["sequencial_resultado"]): row for row in rows}
    out = []
    for number, key in enumerate(pick(by_key, count), start=1):
        row = by_key[key]
        line = {"id": f"P{number:03d}", "compra_key": key[0], "numero_item": str(key[1]), "sequencial_resultado": str(key[2])}
        for title, name in PILOT_READ:
            value = row.get(name)
            line[title] = ", ".join(value) if isinstance(value, (list, tuple)) else ("" if value is None else str(value))
        line.update({q: "" for q in QUESITOS})
        line["obs"] = ""
        out.append(line)
    return out


def write_csv(rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), delimiter=";", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def read_csv(text: str) -> list[dict[str, str]]:
    """CSV com `;` (o que o Excel em portugues grava); aceita o BOM."""
    return [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";")]


def read_verdicts(text: str, category: str) -> tuple[list[dict[str, Any]], list[str]]:
    """As linhas conferidas do piloto, prontas para `audit_verdicts` (auditoria
    `piloto:<categoria>`), e os problemas encontrados. So entra a linha com os tres
    quesitos essenciais respondidos; valor em minusculas, como na auditoria B."""
    rows, problems = [], []
    seen: set[str] = set()
    for number, line in enumerate(read_csv(text), start=2):
        row_id = line.get("id") or ""
        answers = {q: (line.get(q) or "").lower() for q in QUESITOS}
        if not any(answers.values()):
            continue
        if not row_id or not line.get("compra_key"):
            problems.append(f"linha {number}: sem `id` ou sem `compra_key`")
            continue
        if row_id in seen:
            problems.append(f"linha {number}: `id` repetido ({row_id})")
            continue
        missing = [q for q in ESSENTIAL if not answers[q]]
        if missing:
            problems.append(f"linha {number} ({row_id}): falta responder {', '.join(missing)}")
            continue
        try:
            numero, sequencial = int(line["numero_item"]), int(line["sequencial_resultado"])
        except (KeyError, ValueError):
            problems.append(f"linha {number} ({row_id}): `numero_item` ou `sequencial_resultado` invalido")
            continue
        seen.add(row_id)
        rows.append(
            {
                "audit": f"piloto:{category}",
                "row_id": row_id,
                "compra_key": line["compra_key"],
                "numero_item": numero,
                "sequencial_resultado": sequencial,
                "stratum": "piloto",
                "weight": 1,
                **{q: answers[q] or None for q in QUESITOS},
                "obs": line.get("obs") or None,
                "details": {"codigo_catalogo": line.get("codigo_catalogo") or None},
            }
        )
    return rows, problems


def pilot_rates(verdicts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Das linhas conferidas do piloto: quantas estao certas no essencial (escopo,
    casamento e preco) e em cada quesito."""
    total = len(verdicts)
    if not total:
        return {"total": 0, "essential": None, "by": {}}
    right = sum(1 for v in verdicts if all((v.get(q) or "") == OK for q in ESSENTIAL))
    by = {q: sum(1 for v in verdicts if (v.get(q) or "") == OK) / total for q in QUESITOS if any(v.get(q) for v in verdicts)}
    return {"total": total, "essential": right / total, "by": by}


def activation_block(status: str | None, progress: Mapping[str, Any] | None, rates: Mapping[str, Any], unchecked: bool = False) -> str | None:
    """Por que a categoria nao pode ser ativada, ou None. Sem as linhas do piloto
    conferidas (ou abaixo da meta), so com `unchecked` (decisao de quem roda)."""
    if rank(status) >= rank(ATIVA):
        return None
    if unchecked:
        return None
    if not rates.get("total"):
        return "as linhas do piloto ainda nao foram conferidas: preencha o arquivo e rode `piloto --ler <arquivo>` (ou `ativar --sem-conferencia`)"
    if rates["essential"] < PILOT_GOAL:
        return f"so {100 * rates['essential']:.0f}% das {rates['total']} linhas conferidas estao certas em escopo, casamento e preco (meta {100 * PILOT_GOAL:.0f}%)"
    return None
