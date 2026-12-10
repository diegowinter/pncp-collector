"""Regras puras das etapas `codificar` e `publicar` (plano do pipeline, fase 1).

Sem rede e sem banco. Aqui mora o que o pacote de 2026-11-29 fazia em scripts avulsos
(`avulsos/pacote_2026-11-29/`: `prepara.py`, `passo1_lotes.py`, `retrabalho_prepara.py`,
`monta_pacote.py`), trazido como estava, mais o destino de cada preco-alvo:

  - qual categoria ativa tem o item como alvo (`target_category`);
  - a chave da decisao de uma descricao, igual a do pacote (`package_keys`), para que as
    decisoes gravadas em `package_reviews` continuem valendo;
  - a decisao da etapa automatica para a descricao que o pacote nao cobre
    (`automatic_decision`);
  - o destino do preco: publicado, andando ou retido com motivo (`decide`), e a linha de
    exportacao (`build_row`);
  - o filtro de preco muito longe da mediana da classe (`price_band_removals`).

Os motivos de `retido` sao a lista fechada de docs/plano_pipeline/CONTRATOS.md, secao 5.

Fase 3 do plano: o escopo (a natureza do item) e decidido na etapa `classificar`
(`scope_rules`). Aqui ele so e LIDO: `scope_gate` para o preco cujo item nao e da natureza
que a categoria quer, antes de qualquer gasto com PDF, e grava o motivo. As regras de
unidade de locacao e de piso de preco, que a fase 1 aplicava na publicacao, sairam daqui.

Fase 5 do plano: o casamento grava em cada ligacao a conferencia de preco e a confianca
(`match_rules.grade`). Aqui elas sao LIDAS: o documento de cada preco e escolhido por
criterio escrito (`best_link`); o preco que o PDF mostra ser valor mensal vira locacao; o
total lancado como unitario e publicado com o unitario do PDF e aviso; o preco fora da
faixa da categoria so sai se foi conferido contra o PDF; o resultado de fornecedor que nao
venceu nao e publicado; e a ligacao fraca fica retida com o motivo dela. Regra nova de
codigo e da fase 6.
"""

from __future__ import annotations

import hashlib
import math
import re
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Any

from . import code_rules, price_rules, scope_rules
from .ids import parse_ata_key, parse_compra_key, parse_contrato_key
from .item_rules import excluded, normalize_descricao
from .match_rules import (
    CASADO,
    CONTRARY,
    FORTE,
    FRACO,
    GRUPO,
    MEDIA,
    NO_DOCUMENT,
    PENDENTE,
    WHY_ATTRIBUTE,
    WHY_LINE_TAKEN,
    WHY_NO_SUPPLIER,
    WHY_OBJECT,
    WHY_PRICE,
    similarity,
)
from .models import PriceState
from .plaseg_export import (
    BY_MODEL,
    BY_NEAREST,
    LOW_CONFIDENCE,
    OTHER_LINKS,
    clean_text,
    end_of_term,
    plain_upper,
    specific_description,
)

# --- nomes das etapas e valores gravados --------------------------------------------

CAPAS, ITENS, CLASSIFICAR, PRECOS = "capas", "itens", "classificar", "precos"
PDFS, CASAR, CODIFICAR, PUBLICAR = "pdfs", "casar", "codificar", "publicar"

DENTRO, FORA = "dentro", "fora"
#: comeco da nota da decisao automatica fora por classe que a categoria nao lista
OTHER_FAMILY = "classe do catalogo de outra familia"
#: nota da decisao automatica fora porque a linha do PDF cai na exclusao da categoria
PDF_EXCLUDED = "linha do PDF na exclusao da categoria"
BY_PACKAGE = "package_reviews"
BY_AUTOMATIC = "catalogo_automatico"
SEM_PAR = "sem_par"  # o "nao consta" do modelo (match_prompt.SEM_PAR)

# motivos de `retido` (CONTRATOS.md, secao 5)
FORA_ESCOPO = "fora_escopo"
SEM_ARQUIVO = "sem_arquivo"
DOCUMENTO_CANCELADO = "documento_cancelado"  # fase 2: a ata do preco foi cancelada depois
DOCUMENTO_ILEGIVEL = "documento_ilegivel"
NAO_CASOU = "nao_casou"
CASAMENTO_FRACO = "casamento_fraco"
SEM_CODIGO = "sem_codigo"
PRECO_FORA_DA_FAIXA = "preco_fora_da_faixa"
NAO_VENCEDOR = "nao_vencedor"  # fase 5
DOCUMENTO_NAO_DESCREVE_ITEM = "documento_nao_descreve_item"  # fase 5
PRECO_DIVERGE = "preco_diverge"  # fase 5

# avisos na linha publicada (CONTRATOS.md, secao 6); `codigo_generico` e da fase 6
WARN_SEM_UF = "sem_uf"
WARN_DERIVADO = "contrato_derivado_de_ata"
WARN_UNIT_FIXED = "unitario_corrigido_pelo_pdf"
WARN_NO_PDF_PRICE = "sem_preco_no_pdf"
WARN_QUANTITY = "quantidade_diferente_do_pdf"
WARN_EXPIRED = "vigencia_encerrada"
WARN_UNIT = "unidade_incomum"
WARN_IDENTIFIED = "bem_identificado"
WARN_DISCOUNT = "desconto_percentual"
WARN_GENERIC = "codigo_generico"  # fase 6: o codigo publicado e o generico da classe
WARN_UNCHECKED = "codigo_nao_conferido"  # fase 6: codigo com contradicao e sem generico para o tipo
WARN_COMMA = "pdf_com_virgula_deslocada"  # fase 8: o PDF lido traz o preco / 100 ou / 1.000

BY_CHECKER = "conferidor"  # `codigo_atribuido_por` do generico que entrou no lugar do codigo contraditorio
GENERIC_CONFIDENCE = "generico"

#: unidade de medida que e "uma unidade do bem" (texto sem acento, minusculo, sem pontuacao)
_PLAIN_UNIT = re.compile(r"(1 )?(un|und|unid|unidade|unidades|uni|ud|pc|pca|peca|pecas|veiculo|veiculos|cada)")
#: placa, chassi ou renavam na descricao: e um bem ja identificado (entregue ou usado)
_IDENTIFIED = re.compile(r"\bplaca\b|\bchassi\b|\brenavam\b")

# posicoes de uma ligacao em `Context.matches` (as 12 primeiras sao as da fase 1)
M_DESC, M_URL, M_INDEX, M_METHOD, M_VU, M_QTD = 6, 7, 8, 9, 10, 11
M_CONFIDENCE, M_PRICE_CHECK, M_QUANTITY_CHECK, M_PDF_UNIT = 12, 13, 14, 15
M_BRAND = 16  # fase 6: a marca que a linha do PDF traz

#: nome do grupo na chave do pacote de 2026-11-29 (prepara.py), quando difere da categoria
LEGACY_GROUP = {"arma_nao_letal": "nao_letal"}
#: `package_reviews.decision` -> coluna Grupo PLASEG (monta_pacote.GROUPS)
PACKAGE_GROUPS = {"viatura": "Viatura", "arma_nao_letal": "Arma não letal", "municao_nao_letal": "Munição não letal"}

PRICE_FACTOR = 20  # sai o preco 20 vezes acima ou abaixo da mediana da classe
MIN_CLASS = 5  # so em classe com ao menos 5 precos
UNIT_OF_MEASURE_NOTE = "unidade de medida"  # observacao do revisor: preco por grama, ml


def compile_pg(pattern: str) -> re.Pattern[str]:
    """Regex escrita na sintaxe do Postgres (`\\y` = fronteira de palavra), para o Python."""
    return re.compile(pattern.replace(r"\y", r"\b"), re.IGNORECASE)


# --- item-alvo de categoria ativa ---------------------------------------------------


@dataclass(frozen=True)
class TargetRule:
    category: str
    #: descricao que bate entra na categoria, qualquer que seja a prevista
    extra: re.Pattern[str] | None = None
    #: categoria prevista -> regex: so itens dessa categoria que batem
    from_categories: Mapping[str, re.Pattern[str]] = field(default_factory=dict)


def target_rules(categories: Mapping[str, Any], active: Iterable[str]) -> list[TargetRule]:
    """Uma regra por categoria ativa, na ordem do arquivo de categoria (`order`).
    `categories` e o que `categories.load()` devolve; le o campo `[target]`."""
    wanted = set(active)
    rules = []
    for name, category in categories.items():
        if name not in wanted:
            continue
        target = getattr(category, "target", None) or {}
        extra = target.get("extra_pattern")
        rules.append(
            TargetRule(
                name,
                compile_pg(extra) if extra else None,
                {k: compile_pg(v) for k, v in (target.get("from_categories") or {}).items()},
            )
        )
    return rules


def target_category(predicted: str | None, descricao: str | None, rules: Sequence[TargetRule]) -> str | None:
    """Categoria ativa que tem o item como alvo, ou None. A categoria prevista vale antes
    das regras de texto: viatura que cita "spark" continua viatura."""
    for rule in rules:
        if predicted == rule.category:
            return rule.category
    text = descricao or ""
    for rule in rules:
        if rule.extra is not None and rule.extra.search(text):
            return rule.category
        pattern = rule.from_categories.get(predicted or "")
        if pattern is not None and pattern.search(text):
            return rule.category
    return None


# --- chave da decisao (a do pacote de 2026-11-29) -----------------------------------


@dataclass(frozen=True)
class PackageKeys:
    #: descricao do PNCP + descricao especifica (prepara.py)
    base: str
    #: descricao do PNCP + linha do PDF + objeto do documento (retrabalho_prepara.py)
    rework: str
    api: str
    specific: str
    #: "pdf" quando a especifica e a linha do PDF, senao "pncp"
    source_text: str


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def package_keys(category: str, descricao: str | None, pdf_desc: str | None, document_object: str | None) -> PackageKeys:
    """As duas chaves que o pacote usou para uma descricao. A do retrabalho vale antes: a
    decisao dele substituiu a da descricao antiga nos precos que cobria."""
    group = LEGACY_GROUP.get(category, category)
    api = clean_text(descricao)
    specific, _ = specific_description(descricao, pdf_desc)
    pdf = clean_text(pdf_desc) if pdf_desc else ""
    obj = clean_text(document_object)
    norm = normalize_descricao
    return PackageKeys(
        base=_md5(f"{group}|{norm(api)}|{norm(specific)}")[:12],
        rework="r" + _md5(f"{group}|{norm(api)}|{norm(pdf)}|{norm(obj)}")[:11],
        api=api,
        specific=specific,
        source_text="pdf" if specific != api else "pncp",
    )


def enrichment_key(specific: str | None) -> str:
    """Chave da descricao enriquecida do passo 3 do pacote (`p3_lotes.key`): um texto por
    descricao especifica distinta."""
    return "e" + _md5(normalize_descricao(" ".join((specific or "").split())))[:11]


# --- escopo ---------------------------------------------------------------------------

_SCOPE_KINDS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, re.compile(pattern))
    for kind, pattern in (
        ("seguro", r"\bseguros?\b|apolice|sinistro"),
        ("locacao", r"locac|alugu|\bunidade\b|\bmensal|\bdiaria"),
        ("usado", r"leil|\busad|\bvenda\b|alienac|inservi|sucata"),
        ("maquina", r"trator|retroescav|escavadeira|carregadeira|motonivel|maquina|compactador|empilhadeira|implemento"),
        ("peca", r"\bpecas?\b|acessorio|\bpneu|\bbateria|componente"),
        ("servico", r"servico|manutenc|transporte|\bfrete|conserto|reparo|instalac"),
    )
)


def _plain(text: str | None) -> str:
    return plain_upper(text).lower()


def scope_reason(kind: str | None, note: str | None) -> str:
    """`fora_escopo:<tipo>` a partir do texto livre que o revisor ou a regra do pacote
    escreveu ("locação ou serviço", "unidade MÊS", "retroescavadeira"). O texto original
    vai em `price_status.detail`; aqui so a gaveta da lista fechada."""
    text = _plain(f"{kind or ''} {note or ''}")
    for name, pattern in _SCOPE_KINDS:
        if pattern.search(text):
            return f"{FORA_ESCOPO}:{name}"
    return f"{FORA_ESCOPO}:outro"


# --- decisao de uma descricao ---------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    """Uma linha de `description_decisions`."""

    description_key: str
    category: str
    scope_final: str
    decided_by: str
    descricao: str | None = None
    descricao_especifica: str | None = None
    source_text: str | None = None
    note: str | None = None
    grupo_plaseg: str | None = None
    catalog_tipo: str | None = None
    item_code: int | None = None
    class_code: int | None = None
    code_confidence: str | None = None
    code_source: str | None = None
    item_kind: str | None = None
    enriched_description: str | None = None

    def as_row(self) -> dict[str, Any]:
        return dict(vars(self))


def family_categories(category: Any) -> set[str]:
    """Categorias cujas classes do catalogo contam como "da familia": a propria e as que
    alimentam o alvo dela (`target.from_categories`: municao em arma_nao_letal)."""
    return {category.name, *((category.target or {}).get("from_categories") or {})}


def automatic_decision(
    category: Any,
    keys: PackageKeys,
    found: Sequence[Any] | None,
    class_category: Mapping[tuple[str, int], str],
    nearest: Any | None = None,
    item_scope: str | None = None,
) -> Decision | None:
    """Decisao da etapa automatica para a descricao que o pacote nao cobre, ou None se a
    descricao ainda nao passou pelo catalogo (falta a etapa paga).

    `found` = (catalog_tipo, class_code, class_name, item_code, confidence) de
    `item_catalog_matches`. `class_category` = classes do catalogo que os arquivos de
    categoria listam. O que valia no export automatico de 2026-11-29, mais o descarte
    por classe de servico do `prepara.py`, agora com motivo gravado:

      - sem classe, ou classe com confianca baixa: dentro, sem codigo (vira `sem_codigo`);
      - classe de servico em categoria de aquisicao: fora, salvo quando a etapa
        `classificar` ja disse que o item e compra (`item_scope` = aquisicao): ai o
        errado e o codigo ("Comercializacao - Automovel" para um veiculo), e a decisao
        fica dentro, sem codigo;
      - classe de outra familia (quando a categoria lista classes): fora;
      - senao, dentro, com o item que o modelo apontou ou o mais proximo da classe, e
        confianca `baixa` ate a fase 6.

    Antes de tudo (fase 8): a linha do PDF que cai na exclusao por texto da categoria
    (`[exclusion]`) e fora. O texto do PNCP ja passou pela exclusao na previsao, mas e
    muitas vezes so o nome da classe ("Camisa Uniforme"); quem diz "PADRAO SAMU" ou
    "(ADMINISTRATIVO)" e a linha do PDF.
    """
    if found is None:
        return None
    tipo, class_code, class_name, item_code, confidence = found
    base = dict(
        description_key=keys.base,
        category=category.name,
        decided_by=BY_AUTOMATIC,
        descricao=keys.api,
        descricao_especifica=keys.specific,
        source_text=keys.source_text,
    )
    if keys.source_text == "pdf" and excluded(category.name, keys.specific):
        return Decision(scope_final=FORA, note=PDF_EXCLUDED, catalog_tipo=tipo, class_code=class_code, **base)
    if class_code is None or confidence == LOW_CONFIDENCE:
        note = "sem classe no catalogo" if class_code is None else "classe do catalogo com confianca baixa"
        return Decision(scope_final=DENTRO, note=note, **base)
    name = clean_text(class_name)
    if tipo == "servico" and category.nature == "aquisicao":
        if item_scope == scope_rules.AQUISICAO:
            return Decision(scope_final=DENTRO, note=f"classe de servico do catalogo em item de compra: {name}", **base)
        return Decision(scope_final=FORA, note=f"classe de servico do catalogo: {name}", catalog_tipo=tipo, class_code=class_code, **base)
    listed = {key for key, owner in class_category.items() if owner == category.name}
    if listed and class_category.get((tipo, class_code)) not in family_categories(category):
        return Decision(scope_final=FORA, note=f"{OTHER_FAMILY}: {name}", catalog_tipo=tipo, class_code=class_code, **base)
    source = BY_MODEL if item_code else None
    if not item_code and nearest is not None:
        picked = nearest.pick(tipo, class_code, keys.specific)
        if picked is not None:
            item_code, source = picked[0], BY_NEAREST
    return Decision(
        scope_final=DENTRO,
        grupo_plaseg=category.export_group or category.name,
        catalog_tipo=tipo,
        item_code=item_code,
        class_code=class_code,
        code_confidence=LOW_CONFIDENCE if item_code else None,
        code_source=source,
        note=None if item_code else f"classe sem item no catalogo: {name}",
        **base,
    )


# --- destino de um preco ----------------------------------------------------------------


@dataclass(frozen=True)
class Price:
    """Preco-alvo: resultado valido de item de categoria ativa, com a situacao do casamento."""

    compra_key: str
    numero_item: int
    sequencial_resultado: int
    category: str
    descricao: str | None = None
    unidade: str | None = None
    estimado: Decimal | None = None
    quantidade: Decimal | None = None
    valor: Decimal | None = None
    fornecedor: str | None = None
    data_resultado: date | None = None
    match_status: str | None = None
    match_reason: str | None = None
    #: campo do PNCP no item: M ou S
    material_ou_servico: str | None = None
    #: a natureza do item e quem a decidiu (`itens.predicted_scope`, `scope_source`);
    #: None = item sem escopo gravado (previsao anterior a fase 3): passa
    scope: str | None = None
    scope_source: str | None = None
    #: fase 5: o resultado e o vencedor do item? (`itens_resultados.is_winner`)
    is_winner: bool = True
    #: criterio de julgamento do item no PNCP ("Maior desconto" pede aviso)
    criterio: str | None = None

    @property
    def key(self) -> tuple[str, int, int]:
        return (self.compra_key, self.numero_item, self.sequencial_resultado)


@dataclass
class Context:
    """Tudo o que `decide` consulta, ja lido do banco (`publish.load_context`).

    Ligacao (`matches`): tupla (compra_key, numero_item, sequencial_resultado,
    documento_tipo, documento_id, sequencial_documento, descricao da linha do PDF, url do
    arquivo, extracted_index, method, vu da linha, qtd da linha, e desde a fase 5:
    confidence, price_check, quantity_check, pdf_unit_price; desde a fase 6: marca da
    linha do PDF), na ordem de gravacao.
    Documento: (tipo, id, orgao, cnpj, uf, fim da vigencia, assinatura, derivado de ata,
    objeto). As sete primeiras posicoes das duas sao as de `plaseg_export`."""

    categories: Mapping[str, Any]
    matches: Mapping[tuple[str, int, int], list[Sequence[Any]]] = field(default_factory=dict)
    documents: Mapping[tuple[str, str], Sequence[Any]] = field(default_factory=dict)
    uf_by_cnpj: Mapping[str, str] = field(default_factory=dict)
    #: documento -> link do arquivo principal (contrato casado so pela capa)
    cover_link: Mapping[str, str] = field(default_factory=dict)
    decisions: Mapping[str, Decision] = field(default_factory=dict)
    #: (tipo, codigo) -> (descricao do item, nome da classe, contexto da classe)
    catalog_items: Mapping[tuple[str, int], Sequence[Any]] = field(default_factory=dict)
    #: compra -> (arquivos ainda por ler, quantos deles ja enviados em lote)
    waiting_files: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    #: compras com algum arquivo listado em ata ou contrato
    listed_files: frozenset[str] = frozenset()
    #: precos que a etapa com modelo ainda vai olhar
    open_for_model: frozenset[tuple[str, int, int]] = frozenset()
    #: `scope_rules.ScopeRules` (a natureza que cada categoria quer e o piso de preco);
    #: None desliga a porta de escopo
    scope_rules: Any | None = None
    #: fase 5: preco -> motivos (`weak_reason`) das ligacoes que ficaram fracas
    weak: Mapping[tuple[str, int, int], Sequence[str]] = field(default_factory=dict)
    #: fase 5: categoria -> (abaixo de, acima de): fora da faixa o preco so sai conferido
    #: contra a linha do PDF (`categories.price_bands`)
    price_bands: Mapping[str, tuple[float | None, float | None]] = field(default_factory=dict)
    #: o dia da publicacao, para o aviso de vigencia encerrada (None = sem o aviso)
    today: date | None = None
    #: fase 5: (categoria, descricao do PNCP normalizada) -> decisoes ja tomadas para essa
    #: descricao (`decisions_by_description`); serve a `inherited_decision`
    by_description: Mapping[tuple[str, str], Sequence[Decision]] = field(default_factory=dict)
    #: fase 6: categoria -> `code_rules.Family` (o conferidor de codigo e os tipos de
    #: comparacao); categoria ausente = linha publicada como a decisao a deixou
    families: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class Outcome:
    price: Price
    stage: str
    status: str
    reason: str | None = None
    detail: str | None = None
    description_key: str | None = None
    #: so com `publicado` (ou tirado depois pelo filtro de preco): a linha de exportacao
    row: dict[str, Any] | None = None
    #: observacao da decisao, para o filtro de preco
    note: str | None = None

    def status_row(self) -> dict[str, Any]:
        return {
            "compra_key": self.price.compra_key,
            "numero_item": self.price.numero_item,
            "sequencial_resultado": self.price.sequencial_resultado,
            "category": self.price.category,
            "stage": self.stage,
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail[:500] if self.detail else None,
            "description_key": self.description_key,
        }


@dataclass(frozen=True)
class Resolved:
    """O documento que vai na linha de um preco casado e a decisao que vale para ele."""

    best: Sequence[Any] | None
    keys: PackageKeys | None = None
    decision: Decision | None = None
    #: sem `best` porque todo documento ligado ao preco e ata cancelada
    cancelled: bool = False


def _cancelled(document: Sequence[Any] | None) -> bool:
    """Ata que o PNCP passou a dar como cancelada (a coleta incremental grava; fase 2)."""
    return bool(document is not None and len(document) > 9 and document[9])


def _at(match: Sequence[Any], position: int) -> Any:
    """Campo de uma ligacao; None na ligacao montada sem os campos da fase 5."""
    return match[position] if len(match) > position else None


_CONFIDENCE_RANK = {FORTE: 2, MEDIA: 1}
_PRICE_RANK = {price_rules.IGUAL: 2, price_rules.TOTAL_COMO_UNITARIO: 1, price_rules.MENSAL_X_N: 1}


def best_link(matches: Sequence[Any], documents: Mapping[tuple[str, str], Any]) -> Any | None:
    """Das ligacoes unicas de um preco, a do documento que vai na linha. Criterio (fase 5
    do plano), nesta ordem: confianca (forte antes de media); documento do proprio
    fornecedor antes do de outro (`fornecedor_outro`, fase 8); preco conferido contra a
    linha do PDF (igual antes de explicado, e este antes de sem preco); ata antes de
    contrato; com linha do PDF antes de so a capa; assinatura mais recente; e, no fim, o
    numero do documento, so para a escolha ser sempre a mesma. As quatro ultimas sao a
    ordem da entrega de 2026-11-29, mantida como desempate para as decisoes gravadas por
    descricao continuarem valendo."""
    ranked = ranked_links(matches, documents)
    return ranked[0] if ranked else None


def ranked_links(matches: Sequence[Any], documents: Mapping[tuple[str, str], Any]) -> list[Any]:
    """As ligacoes de documento conhecido, da melhor para a pior (criterio de `best_link`)."""

    def order(m: Any) -> tuple[Any, ...]:
        return (
            _CONFIDENCE_RANK.get(_at(m, M_CONFIDENCE), 1),
            # fase 8: o documento do proprio fornecedor antes do de outro (`fornecedor_outro`)
            not str(m[M_METHOD] or "").startswith(CONTRARY),
            _PRICE_RANK.get(_at(m, M_PRICE_CHECK), 0),
            m[3] == "ata",
            m[M_DESC] is not None,
            documents[(m[3], m[4])][6] or date.min,
            m[4],
        )

    return sorted((m for m in matches if (m[3], m[4]) in documents), key=order, reverse=True)


def _valid_links(price: Price, ctx: Context) -> list[Any]:
    linked = ctx.matches.get(price.key, [])
    return [match for match in linked if not _cancelled(ctx.documents.get((match[3], match[4])))]


def resolve(price: Price, ctx: Context) -> Resolved:
    """Melhor documento (`best_link`) e a decisao da descricao: a do retrabalho, senao a
    da descricao. A chave da decisao depende da linha do PDF; quando o criterio de escolha
    passa a apontar outro documento do MESMO preco e a descricao nova ainda nao tem
    decisao, vale a que ja foi tomada olhando outro documento dele (o item e o mesmo): a
    troca de documento nao joga fora o codigo e o escopo ja decididos."""
    linked = ctx.matches.get(price.key, [])
    ranked = ranked_links(_valid_links(price, ctx), ctx.documents)
    if not ranked:
        return Resolved(None, cancelled=bool(linked))

    def keys_of(link: Sequence[Any]) -> PackageKeys:
        document = ctx.documents[(link[3], link[4])]
        return package_keys(price.category, price.descricao, link[6], document[8] if len(document) > 8 else None)

    best = ranked[0]
    keys = keys_of(best)
    decision = ctx.decisions.get(keys.rework) or ctx.decisions.get(keys.base)
    for other in ranked[1:]:
        if decision is not None:
            break
        sibling = keys_of(other)
        decision = ctx.decisions.get(sibling.rework) or ctx.decisions.get(sibling.base)
    if decision is None:
        decision = inherited_decision(price.category, keys, ctx.by_description)
    return Resolved(best, keys, decision)


INHERIT_SIMILARITY = 0.8  # a especifica nova tem de ser quase a mesma da decisao herdada


def description_index(category: str, descricao: str | None) -> tuple[str, str]:
    return (category, normalize_descricao(clean_text(descricao)))


def decisions_by_description(decisions: Iterable[Decision]) -> dict[tuple[str, str], list[Decision]]:
    out: dict[tuple[str, str], list[Decision]] = {}
    for decision in decisions:
        out.setdefault(description_index(decision.category, decision.descricao), []).append(decision)
    return out


def inherited_decision(category: str, keys: PackageKeys, index: Mapping[tuple[str, str], Sequence[Decision]]) -> Decision | None:
    """Decisao ja tomada para a MESMA descricao do PNCP, na mesma categoria, sobre uma
    descricao especifica quase igual a de agora. A chave da decisao leva o texto da linha
    do PDF; quando o documento e relido, o texto muda um pouco ("Veiculo, tipo..." vira
    "Veiculo tipo...") e a chave nova nao acha a decisao. O item e o mesmo: vale a decisao
    de texto mais parecido (do pacote antes da automatica), se a semelhanca for alta."""
    best: tuple[float, bool, str] | None = None
    chosen = None
    for decision in index.get(description_index(category, keys.api), ()):
        alike = similarity(decision.descricao_especifica, keys.specific)
        rank = (alike, decision.decided_by != BY_AUTOMATIC, decision.description_key)
        if alike >= INHERIT_SIMILARITY and (best is None or rank > best):
            best, chosen = rank, decision
    return chosen


def _retido(price: Price, stage: str, reason: str, detail: str | None = None, key: str | None = None) -> Outcome:
    return Outcome(price, stage, PriceState.RETIDO, reason, detail, key)


def _unmatched(price: Price, ctx: Context) -> Outcome:
    """Preco que o casamento nao fechou: esta esperando arquivo, esperando o modelo, ou
    parou com motivo."""
    waiting, sent = ctx.waiting_files.get(price.compra_key, (0, 0))
    status, reason = price.match_status, price.match_reason
    if waiting:
        state = PriceState.ESPERANDO if sent >= waiting else PriceState.ANDANDO
        return Outcome(price, PDFS, state, detail=f"{waiting} arquivo(s) da compra por ler")
    if status is None:
        return Outcome(price, CASAR, PriceState.ANDANDO, detail="aguarda o casamento")
    if status == PENDENTE and reason == NO_DOCUMENT:
        if price.compra_key in ctx.listed_files:
            return _retido(price, PDFS, DOCUMENTO_ILEGIVEL, "ha arquivo listado, mas nenhum com itens extraidos")
        return _retido(price, PRECOS, SEM_ARQUIVO, "nenhum documento da compra com arquivo para ler")
    if price.key in ctx.open_for_model:
        return Outcome(price, CASAR, PriceState.ANDANDO, detail=f"regras: {reason or status}; aguarda o casamento com modelo")
    if status == FRACO:
        return _weak(price, ctx)
    if status == GRUPO:
        return _retido(price, CASAR, CASAMENTO_FRACO, "empate entre linhas de mesmo preco")
    if status == SEM_PAR:
        return _retido(price, CASAR, NAO_CASOU, "o modelo nao achou o preco nos documentos")
    return _retido(price, CASAR, NAO_CASOU, f"regras: {reason or status}")


_WEAK_DETAIL = {
    WHY_ATTRIBUTE: "a linha do PDF afirma outro atributo do produto (calibre, agente, lugares)",
    WHY_NO_SUPPLIER: "documento sem fornecedor e linha com descricao diferente: numero e preco nao bastam",
    WHY_LINE_TAKEN: "a linha do PDF ja e de outro item da compra",
}


def _weak(price: Price, ctx: Context) -> Outcome:
    """Preco so com ligacao fraca: o motivo sai de por que cada ligacao ficou fraca
    (`item_matches.weak_reason`). Linha achada com outro preco vale antes de contrato que
    nao descreve o item; os demais sao `casamento_fraco`, com o detalhe."""
    reasons = set(ctx.weak.get(price.key, ()))
    if WHY_PRICE in reasons:
        return _retido(price, CASAR, PRECO_DIVERGE, "a linha do PDF traz outro preco unitario, sem explicacao")
    if WHY_OBJECT in reasons:
        return _retido(
            price, CASAR, DOCUMENTO_NAO_DESCREVE_ITEM, "contrato casado so pela capa: nem o objeto nem a lista descrevem o item"
        )
    for reason, detail in _WEAK_DETAIL.items():
        if reason in reasons:
            return _retido(price, CASAR, CASAMENTO_FRACO, detail)
    return _retido(price, CASAR, CASAMENTO_FRACO, "so ligacao fraca (capa do contrato ou sem sinal do item)")


def _fora_reason(decision: Decision) -> str:
    """Motivo de uma decisao `fora`. A do pacote traz texto livre do revisor; a da etapa
    automatica so sabe a classe do catalogo: classe de servico e seguro, locacao ou
    servico (o nome da classe pode citar maquina ou peca sem que o item o seja), e classe
    de outra familia e `outro`."""
    if decision.decided_by != BY_AUTOMATIC:
        return scope_reason(decision.item_kind, decision.note)
    if decision.catalog_tipo != "servico" or decision.note == PDF_EXCLUDED:
        return f"{FORA_ESCOPO}:outro"
    reason = scope_reason(None, decision.note)
    if reason in (f"{FORA_ESCOPO}:seguro", f"{FORA_ESCOPO}:locacao"):
        return reason
    # fase 8: classe de servico de outra familia numa categoria de servico nao e "servico"
    # fora do escopo (o servico e o que a categoria quer): e classe de outra familia
    if (decision.note or "").startswith(OTHER_FAMILY):
        return f"{FORA_ESCOPO}:outro"
    return f"{FORA_ESCOPO}:servico"


def scope_gate(price: Price, rules: Any | None) -> tuple[str, str, str] | None:
    """(etapa, motivo, detalhe) quando o preco para pelo escopo, ou None se segue.

    Duas portas, as duas antes de qualquer gasto com PDF ou casamento:
      - etapa `classificar`: a natureza do item (`itens.predicted_scope`) nao e a que a
        categoria quer (`scope.nature`): locacao, seguro, servico, peca, usado ou outro
        numa categoria de compra;
      - etapa `precos`: o preco homologado esta abaixo do piso da categoria
        (`scope.min_estimated_price`): o piso ja vale na `classificar` pelo preco
        estimado, e aqui pega o item de orcamento sigiloso ou de estimativa errada.
    Item `indefinido` ou sem escopo gravado segue: a duvida se resolve com o PDF."""
    if rules is None:
        return None
    if not scope_rules.accepts(rules.nature(price.category), price.scope):
        return CLASSIFICAR, f"{FORA_ESCOPO}:{price.scope}", f"natureza do item: {price.scope} ({price.scope_source or 'sem fonte'})"
    if rules.below_floor(price.category, float(price.valor) if price.valor is not None else None):
        floor = rules.category(price.category).min_estimated_price
        return PRECOS, f"{FORA_ESCOPO}:{scope_rules.OUTRO}", f"preco homologado abaixo do piso da categoria ({floor:g})"
    return None


def in_scope(price: Price, rules: Any | None) -> bool:
    """O preco continua no caminho (PDF, casamento, codigo)?"""
    return scope_gate(price, rules) is None


def _service_code_on_purchase(decision: Decision, price: Price) -> bool:
    """Decisao `fora` da etapa automatica so por classe de servico, num item que a etapa
    `classificar` marcou como compra por regra ou modelo."""
    return decision.decided_by == BY_AUTOMATIC and decision.catalog_tipo == "servico" and price.scope == scope_rules.AQUISICAO


def decide(price: Price, ctx: Context) -> Outcome:
    """Destino de um preco-alvo, sem o filtro de preco (que olha o conjunto: ver
    `price_band_removals`)."""
    gate = scope_gate(price, ctx.scope_rules)
    if gate is not None:
        return _retido(price, *gate)
    if not price.is_winner:
        return _retido(price, PRECOS, NAO_VENCEDOR, "resultado valido de fornecedor que nao venceu o item")
    if price.match_status != CASADO:
        return _unmatched(price, ctx)
    found = resolve(price, ctx)
    best, keys, decision = found.best, found.keys, found.decision
    if best is None and found.cancelled:
        return _retido(price, CAPAS, DOCUMENTO_CANCELADO, "a ata ligada ao preco foi cancelada no PNCP")
    if best is None:
        return _retido(price, CASAR, NAO_CASOU, "casado sem ligacao unica com documento")
    if _monthly(price, ctx):
        # o PDF mostra que o preco e um valor mensal vezes N meses: e locacao, nao compra
        return _retido(price, CASAR, f"{FORA_ESCOPO}:{scope_rules.LOCACAO}", "a linha do PDF traz valor mensal: o preco do PNCP e o de N meses")
    if _pdf_line_excluded(price, best, decision):
        # fase 8: a decisao vale por descricao e pode vir de outra linha (herdada, de outro
        # documento, ou de chave com o texto do PNCP: "Fardamento, acessorio" cobre farda e
        # cordao de apito); a linha do PDF deste preco e que diz o que ele e
        return _retido(price, CODIFICAR, f"{FORA_ESCOPO}:outro", f"{PDF_EXCLUDED}: {clean_text(best[6])[:80]}", decision.description_key if decision else None)
    if decision is None:
        return Outcome(
            price, CODIFICAR, PriceState.ANDANDO, detail="descricao nova: aguarda o codigo da etapa automatica", description_key=keys.base
        )
    key = decision.description_key
    if decision.scope_final == FORA and _service_code_on_purchase(decision, price):
        # o catalogo deu classe de servico ("Comercializacao - Automovel") a um item que
        # a etapa `classificar` diz ser compra: o errado e o codigo, nao o escopo
        return _retido(price, CODIFICAR, SEM_CODIGO, f"{decision.note}; o item e compra ({price.scope_source})", key)
    if decision.scope_final == FORA:
        detail = " | ".join(part for part in (decision.item_kind, decision.note) if part) or None
        return _retido(price, CODIFICAR, _fora_reason(decision), detail, key)
    item = ctx.catalog_items.get((decision.catalog_tipo or "material", decision.item_code)) if decision.item_code else None
    if decision.decided_by == BY_AUTOMATIC and item is None:
        return _retido(price, CODIFICAR, SEM_CODIGO, decision.note, key)
    link = best[7] or ctx.cover_link.get(best[4])
    if not link:  # regra de Diego (2026-11-29): sem arquivo da ata ou do contrato, nao entra
        return _retido(price, PRECOS, SEM_ARQUIVO, "documento sem arquivo publicado no PNCP", key)
    row = build_row(price, ctx, best, link, decision, item, keys)
    outside = _outside_band(row, ctx)
    if outside:
        return _retido(price, PUBLICAR, PRECO_FORA_DA_FAIXA, outside, key)
    return Outcome(price, PUBLICAR, PriceState.PUBLICADO, description_key=key, row=row, note=decision.note)


def _pdf_line_excluded(price: Price, best: Sequence[Any], decision: Decision | None) -> bool:
    """A linha do PDF do documento escolhido cai na exclusao por texto da categoria
    (`[exclusion]`)? Vale sobre a decisao automatica e sobre a falta de decisao; a do pacote
    foi revista item a item e manda."""
    if decision is not None and decision.decided_by != BY_AUTOMATIC:
        return False
    return bool(best[6]) and excluded(price.category, best[6])


def _monthly(price: Price, ctx: Context) -> bool:
    """Alguma ligacao do preco diz que ele e valor mensal (`mensal_x_n`), numa categoria
    que nao quer locacao?"""
    rules = ctx.scope_rules
    if rules is not None and scope_rules.accepts(rules.nature(price.category), scope_rules.LOCACAO):
        return False
    return any(_at(match, M_PRICE_CHECK) == price_rules.MENSAL_X_N for match in _valid_links(price, ctx))


def _outside_band(row: Mapping[str, Any], ctx: Context) -> str | None:
    """O porque, quando o preco esta fora da faixa da categoria e NAO foi conferido contra
    a linha do PDF. Abaixo da faixa costuma ser valor mensal de locacao; acima, o total de
    varias unidades. Conferido (igual, ou corrigido pelo unitario do PDF), sai."""
    low, high = ctx.price_bands.get(row["category"], (None, None))
    value = row["valor_homologado"]
    if value is None or row["price_check"] in (price_rules.IGUAL, price_rules.TOTAL_COMO_UNITARIO):
        return None
    if low is not None and value < low:
        return f"abaixo de {low:g} e sem preco na linha do PDF para conferir"
    if high is not None and value > high:
        return f"acima de {high:g} e sem preco na linha do PDF para conferir"
    return None


def comma_pdf_wins(price: Price, best: Sequence[Any]) -> bool:
    """Virgula deslocada (um preco e o outro x 100 ou x 1.000, fase 8): o do PDF vale
    quando esta mais perto do preco estimado do item do que o do PNCP (o PNCP lancou
    "421.971.650" por "421.971,65"); senao vale o do PNCP (a leitura leu "161.200,00"
    como 1.612). Sem estimado ou sem unitario do PDF, fica o do PNCP."""
    if _at(best, M_PRICE_CHECK) != price_rules.VIRGULA_DESLOCADA:
        return False
    pdf, pncp, estimated = _at(best, M_PDF_UNIT), price.valor, price.estimado
    if not pdf or not pncp or not estimated:
        return False
    target = math.log(float(estimated))
    return abs(math.log(float(pdf)) - target) < abs(math.log(float(pncp)) - target)


def _warnings(price: Price, ctx: Context, best: Sequence[Any], specific: str | None, uf: Any, derived: bool, term_end: date | None) -> list[str]:
    """Avisos da linha publicada (CONTRATOS.md, secao 6), em ordem fixa."""
    check = _at(best, M_PRICE_CHECK)
    unit = re.sub(r"[^a-z0-9 ]", "", _plain(price.unidade)).strip()
    return [
        name
        for name, on in (
            (WARN_SEM_UF, not uf),
            (WARN_DERIVADO, derived),
            (
                WARN_UNIT_FIXED,
                (check == price_rules.TOTAL_COMO_UNITARIO and _at(best, M_PDF_UNIT) is not None) or comma_pdf_wins(price, best),
            ),
            (WARN_NO_PDF_PRICE, check == price_rules.SEM_PRECO_NO_PDF),
            (WARN_COMMA, check == price_rules.VIRGULA_DESLOCADA and not comma_pdf_wins(price, best)),
            (WARN_QUANTITY, _at(best, M_QUANTITY_CHECK) == price_rules.Q_DIFERENTE),
            (WARN_EXPIRED, bool(ctx.today and term_end and term_end < ctx.today)),
            (WARN_UNIT, bool(unit) and not _PLAIN_UNIT.fullmatch(unit)),
            (WARN_IDENTIFIED, bool(_IDENTIFIED.search(_plain(f"{price.descricao or ''} {specific or ''}")))),
            (WARN_DISCOUNT, "desconto" in _plain(f"{price.criterio or ''} {price.unidade or ''}")),
        )
        if on
    ]


def build_row(
    price: Price,
    ctx: Context,
    best: Sequence[Any],
    link: str,
    decision: Decision,
    item: Sequence[Any] | None,
    keys: PackageKeys,
) -> dict[str, Any]:
    """A linha de `export_rows`, com os valores em tipo proprio (numero, data); o texto no
    formato do arquivo e montado em `export_file_row`."""
    tipo, documento_id = best[3], best[4]
    document = ctx.documents[(tipo, documento_id)]
    _, _, orgao, cnpj, uf, term_end, signed = document[:7]
    derived = bool(document[7]) if len(document) > 7 else False
    compra = parse_compra_key(price.compra_key)
    ata = parse_ata_key(documento_id) if tipo == "ata" else None
    contrato = parse_contrato_key(documento_id) if tipo == "contrato" else None
    linked = [m for m in ctx.matches.get(price.key, []) if not _cancelled(ctx.documents.get((m[3], m[4])))]
    others = list(dict.fromkeys(m[7] for m in linked if m[7] and m[7] != link))
    uf = uf or ctx.uf_by_cnpj.get(cnpj) or None
    automatic = decision.decided_by == BY_AUTOMATIC
    service = (decision.catalog_tipo or "material") == "servico"
    specific = keys.specific if automatic else (decision.descricao_especifica or keys.specific)
    vigencia = end_of_term(tipo, term_end, signed)
    warnings = _warnings(price, ctx, best, specific, uf, derived, vigencia)
    extra = list(best[8:12]) + [None] * (4 - len(best[8:12]))
    code = _checked_code(price, ctx, decision, item, specific)
    warnings.extend(code.warnings)
    # Total lancado como unitario no PNCP: vai o unitario e a quantidade da linha do PDF
    valor, quantidade = price.valor, price.quantidade
    if WARN_UNIT_FIXED in warnings:
        valor = _decimal(_at(best, M_PDF_UNIT))
        if not comma_pdf_wins(price, best):  # virgula: so o preco muda, a quantidade e a do PNCP
            quantidade = _decimal(extra[3]) or quantidade
    return {
        "compra_key": price.compra_key,
        "numero_item": price.numero_item,
        "sequencial_resultado": price.sequencial_resultado,
        "category": price.category,
        "codigo_catalogo": code.code,
        "material_ou_servico": "Serviço" if service else "Material",
        "tipo": clean_text(str(code.item[2] or "").split(";")[0]) if code.item else "",
        "nome": clean_text(code.item[1]) if code.item else "",
        "descricao_base": clean_text(code.item[0]) if code.item else "",
        # pacote: a descricao sobre a qual o revisor decidiu; automatica: PDF, senao PNCP
        "descricao_especifica": specific,
        "orgao": clean_text(orgao),
        "cnpj_orgao": cnpj or "",
        "uf": uf,
        "numero_controle_pncp": documento_id,
        "sequencial_compra": compra.sequencial if compra else None,
        "sequencial_ata": ata.sequencial_ata if ata else None,
        "ano": contrato.ano if contrato else compra.ano if compra else None,
        "item": price.numero_item,
        "unidade": clean_text(price.unidade),
        "quantidade": quantidade,
        "valor_homologado": valor,
        "valor_estimado": price.estimado,
        "fornecedor": clean_text(price.fornecedor),
        "data_resultado": price.data_resultado,
        "origem": "Ata" if tipo == "ata" else "Contrato",
        "fim_vigencia": vigencia,
        "link_pdf": link,
        "outros_pdfs": " | ".join(others[:OTHER_LINKS]),
        "codigo_atribuido_por": code.source or ((decision.code_source or "") if automatic else BY_PACKAGE),
        "grupo_plaseg": decision.grupo_plaseg,
        "tipo_item": decision.item_kind or "",
        "confianca_codigo": code.confidence or ((decision.code_confidence or "") if code.item else "sem codigo"),
        "descricao_enriquecida": _locked_enriched(price, ctx, decision, specific),
        "tipo_comparacao": code.kind,
        "marca": clean_text(str(_at(best, M_BRAND) or "")) or None,
        "match_method": extra[1],
        "match_confidence": _at(best, M_CONFIDENCE),
        "price_check": _at(best, M_PRICE_CHECK),
        "valor_unitario_pdf": _decimal(extra[2]),
        "quantidade_pdf": _decimal(extra[3]),
        "warnings": warnings,
        "documento_tipo": tipo,
        "documento_id": documento_id,
        "sequencial_documento": best[5],
        "extracted_index": extra[0],
        "description_key": decision.description_key,
    }


@dataclass(frozen=True)
class _Code:
    """O codigo que vai na linha, depois do conferidor de atributos (fase 6)."""

    code: int | None
    item: Sequence[Any] | None  # (descricao do item, nome da classe, contexto da classe)
    kind: str | None = None
    source: str | None = None  # so quando o conferidor trocou o codigo
    confidence: str | None = None
    warnings: tuple[str, ...] = ()
    check: str | None = None


def _checked_code(price: Price, ctx: Context, decision: Decision, item: Sequence[Any] | None, specific: str | None) -> _Code:
    """Confere o codigo da decisao contra a descricao especifica (`code_rules`). O codigo
    que a contradiz cai para o generico da classe do tipo, com o aviso `codigo_generico`;
    sem generico para o tipo, fica o codigo, com o aviso `codigo_nao_conferido`. Toda
    linha de categoria com tipos ganha o tipo de comparacao."""
    code = decision.item_code if item else None
    family = ctx.families.get(price.category)
    if family is None:
        return _Code(code, item)
    choice = family.choose(specific, code, (price.descricao,))
    # a subdivisao do tipo (diesel ou flex, ate 16 lugares ou mais) so vale para comparar
    # preco: a conferencia do codigo, acima, olhou o tipo sem ela
    choice = replace(choice, kind=code_rules.refined(choice.kind, (specific, price.descricao), family.rules.types))
    if choice.how == code_rules.GENERIC:
        generic = choice.item
        return _Code(
            generic.code,
            (generic.description, generic.class_name, generic.context),
            choice.kind,
            BY_CHECKER if code is not None else None,
            GENERIC_CONFIDENCE,
            (WARN_GENERIC,),
            "contradiz:" + ",".join(choice.dropped) if choice.dropped else None,
        )
    if choice.how == code_rules.NONE and code is not None:
        return _Code(code, item, choice.kind, warnings=(WARN_UNCHECKED,), check="contradiz:" + ",".join(choice.dropped))
    if choice.how == code_rules.UNCHECKED and family.rules.names:
        # a categoria tem conferidor, mas o codigo nao e da familia dela: sai avisado
        return _Code(code, item, choice.kind, warnings=(WARN_UNCHECKED,))
    profile = family.profiles.get(code) if code is not None else None
    if profile is not None and profile.generic:
        return _Code(code, item, choice.kind, confidence=GENERIC_CONFIDENCE, warnings=(WARN_GENERIC,))
    return _Code(code, item, choice.kind)


def _locked_enriched(price: Price, ctx: Context, decision: Decision, specific: str | None) -> str:
    """A descricao enriquecida da decisao, se passar na trava (fase 6): a que afirma
    numero, atributo ou tipo que nem a especifica nem o texto do PNCP trazem nao sai."""
    enriched = decision.enriched_description or ""
    family = ctx.families.get(price.category)
    if not enriched or family is None:
        return enriched
    return "" if code_rules.invented((specific, price.descricao), enriched, family.rules) else enriched


_CONFIDENCE_ORDER = {"alta": 0, "media": 1, "baixa": 2, GENERIC_CONFIDENCE: 3}
_CODE_FIELDS = ("codigo_catalogo", "material_ou_servico", "tipo", "nome", "descricao_base", "codigo_atribuido_por", "confianca_codigo", "tipo_comparacao")


def one_code_per_description(outcomes: Sequence[Outcome]) -> int:
    """Descricao especifica identica, na mesma categoria, sai com UM codigo (fase 6): o
    de maior confianca; no empate, o que aparece em mais linhas; depois o menor. Devolve
    quantas linhas mudaram. A conferencia de atributos ja passou em todas: o texto e o
    mesmo, entao o codigo que vale para uma vale para as outras."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for outcome in outcomes:
        if outcome.row is not None and outcome.row.get("codigo_catalogo") is not None:
            text = normalize_descricao(outcome.row.get("descricao_especifica") or "")
            if text:
                groups.setdefault((outcome.row["category"], text), []).append(outcome.row)
    changed = 0
    for rows in groups.values():
        codes = {row["codigo_catalogo"] for row in rows}
        if len(codes) < 2:
            continue
        count = {code: sum(1 for row in rows if row["codigo_catalogo"] == code) for code in codes}
        best = min(rows, key=lambda row: (_CONFIDENCE_ORDER.get(row["confianca_codigo"], 2), -count[row["codigo_catalogo"]], row["codigo_catalogo"]))
        for row in rows:
            if row["codigo_catalogo"] != best["codigo_catalogo"]:
                generic_now, generic_before = WARN_GENERIC in best["warnings"], WARN_GENERIC in row["warnings"]
                for name in _CODE_FIELDS:
                    row[name] = best[name]
                if generic_now != generic_before:
                    row["warnings"] = [w for w in row["warnings"] if w != WARN_GENERIC] + ([WARN_GENERIC] if generic_now else [])
                changed += 1
    return changed


def _decimal(value: Any) -> Decimal | None:
    """Numero vindo do JSON da extracao -> as 4 casas da coluna (None se nao for numero)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    if not number.is_finite() or abs(number) >= Decimal(10) ** 14:
        return None
    return number.quantize(Decimal("0.0001"))


# --- filtro de preco (monta_pacote.py) --------------------------------------------------


def price_band_removals(outcomes: Sequence[Outcome]) -> dict[tuple[str, int, int], str]:
    """Precos publicaveis que saem por estar muito longe da mediana da propria classe
    (grupo + nome da classe, ou tipo do item quando nao ha codigo): chave -> o porque.
    Regra do pacote, como estava: preco por unidade de medida (observacao do revisor),
    preco zerado e, em classe com `MIN_CLASS` precos ou mais, `PRICE_FACTOR` vezes acima
    ou abaixo da mediana. A fase 5 troca por conferencia contra o PDF."""
    by_class: dict[tuple[Any, Any], list[float]] = {}
    rows = [o for o in outcomes if o.row is not None]

    def group(row: Mapping[str, Any]) -> tuple[Any, Any]:
        return (row["grupo_plaseg"], row["nome"] or row["tipo_item"])

    for outcome in rows:
        by_class.setdefault(group(outcome.row), []).append(float(outcome.row["valor_homologado"] or 0))
    removed: dict[tuple[str, int, int], str] = {}
    for outcome in rows:
        prices = by_class[group(outcome.row)]
        price = float(outcome.row["valor_homologado"] or 0)
        median = statistics.median(prices)
        reason = None
        if UNIT_OF_MEASURE_NOTE in (outcome.note or ""):
            reason = "preco por unidade de medida (grama, ml), nao por peca"
        elif price <= 0:
            reason = "preco zerado"
        elif len(prices) >= MIN_CLASS and price > median * PRICE_FACTOR:
            reason = f"mais de {PRICE_FACTOR} vezes a mediana da classe ({median:.2f})"
        elif len(prices) >= MIN_CLASS and price < median / PRICE_FACTOR:
            reason = f"menos de 1/{PRICE_FACTOR} da mediana da classe ({median:.2f})"
        if reason:
            removed[outcome.price.key] = reason
    return removed


def decide_all(prices: Iterable[Price], ctx: Context) -> list[Outcome]:
    """O destino de todos os precos-alvo, ja com o filtro de preco aplicado."""
    outcomes = [decide(price, ctx) for price in prices]
    if ctx.families:
        one_code_per_description(outcomes)
    removed = price_band_removals(outcomes)
    for outcome in outcomes:
        why = removed.get(outcome.price.key)
        if why is not None:
            outcome.status, outcome.reason, outcome.detail, outcome.row = PriceState.RETIDO, PRECO_FORA_DA_FAIXA, why, None
    return outcomes
