"""Fase 7: casamento do item da compra com o documento (ata/contrato) em que ele esta.

O PNCP nao liga o item homologado ao documento que o formaliza. Aqui ficam so as
regras, sem banco e sem modelo: recebem as ofertas de uma compra (item de interesse +
fornecedor + preco homologado) e os documentos lidos dela (itens extraidos do PDF na
fase 6, mais o que a capa do contrato informa) e devolvem os casamentos.

Ordem das regras, do sinal mais forte ao mais fraco. O nome da que decidiu vai em
`Match.method`, para auditoria:

  documento com lista de itens (um casamento por item do documento)
    fornecedor+preco+SINAL      mesmo fornecedor, mesmo preco unitario e um sinal de que a
                                linha e deste item: +numero, +descricao, +item_unico (a
                                compra so tem um item) ou +quantidade (maior que 1)
    ...:sem_sinal         so fornecedor e preco batem: ligacao `fraca`. O documento
                                lista tambem os itens que nao sao de interesse, e um deles
                                pode ter o mesmo preco (corrigido em 2026-11-29)
    ...+numero | +quantidade | +descricao   tambem desempatam quando ha mais de um candidato
    ...+grupo                   empate real: fica ligado a todos (is_group)
    fornecedor+numero           preco diferente, mas mesmo fornecedor, mesmo numero de
                                item e descricao parecida
    preco+...                   documento nao diz o fornecedor: so vale com numero igual
                                ou descricao parecida

    fornecedor+lote             itens do documento agrupados num lote cujo total e o
                                preco homologado do item de mesmo numero

  contrato em que nenhum item da lista casou, ou sem lista (PDF so com valor global,
  ilegivel, nao lido, sem arquivo): vale a capa do PNCP, fornecedor e valor global
    contrato:soma               valor global = soma dos itens do fornecedor (todos casam)
    contrato:total_item         valor global = total de exatamente um item
    contrato:parcial            valor global = preco unitario x quantidade inteira de um item
    contrato:fornecedor         so o fornecedor bate (ligacao `fraca`): o resultado do
                                PNCP so foi buscado para itens de interesse, entao nao da
                                para saber se o contrato e deste item ou de outro que o
                                mesmo fornecedor ganhou

Cada oferta sai `casado` (ao menos uma ligacao unica), `grupo` (so empates), `fraco`
(so pela capa do contrato) ou `pendente` com o motivo. Grupo, fraco e pendente seguem
para a etapa com modelo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

CASADO = "casado"
GRUPO = "grupo"
FRACO = "fraco"
PENDENTE = "pendente"

# Tipo de cada ligacao (`Match.kind`).
UNIQUE = "unico"
GROUP = "grupo"
WEAK = "fraco"

#: sufixo do metodo da ligacao fraca em que so fornecedor e preco batem (`_confirmation`)
UNCONFIRMED = ":sem_sinal"

NO_FILE = 0  # `sequencial_documento` de contrato casado so pela capa, sem arquivo lido

STAGE_RULES = "regra"

# Motivos de `pendente` (o que a etapa com modelo precisa saber).
NO_DOCUMENT = "sem_documento_lido"  # a compra nao tem ata/contrato com extracao
SUPPLIER_ABSENT = "fornecedor_ausente"  # nenhum documento lido cita o fornecedor
NO_PRICE = "sem_preco_igual"  # o fornecedor aparece, mas nenhum item bate

PRICE_TOLERANCE = 0.005  # 0,5%: arredondamento de 4 para 2 casas e afins
MIN_PARTIAL_PRICE = 100.0  # abaixo disso, "valor do contrato = preco x quantidade inteira" e acaso
MIN_SIMILARITY = 0.34 # descricoes "parecidas": um terco dos termos do lado menor
SIMILARITY_MARGIN = 0.2  # desempate por descricao so vale com folga para o segundo

_STOPWORDS = frozenset(
    "com para por sem que das dos nas nos uma uns tipo marca modelo item lote conforme "
    "termo referencia edital anexo unidade und especificacoes especificacao minima minimo".split()
)


@dataclass(frozen=True)
class Offer:
    """Um preco homologado de item de interesse: o lado da compra."""

    compra_key: str
    numero_item: int
    sequencial_resultado: int
    supplier: str | None
    quantity: float | None
    unit_price: float | None
    total: float | None
    description: str | None = None
    category: str | None = None  # so para o resumo

    @property
    def key(self) -> tuple[str, int, int]:
        return (self.compra_key, self.numero_item, self.sequencial_resultado)


@dataclass(frozen=True)
class Document:
    """Um arquivo lido de ata/contrato da compra: o lado do documento."""

    documento_tipo: str
    documento_id: str
    sequencial_documento: int
    supplier: str | None = None  # fornecedor que o PDF declara
    items: Sequence[dict[str, Any]] = ()  # itens extraidos (chaves curtas da fase 6)
    pncp_supplier: str | None = None  # contrato: fornecedor da capa
    pncp_value: float | None = None  # contrato: valor global da capa
    global_value: float | None = None  # valor global lido do PDF
    subject: str | None = None  # objeto, da capa (so a etapa com modelo usa)
    #: posicoes de `items` que o conferidor da leitura marcou como "nao e item" ou linha
    #: repetida (`extraction_rules.ignored_indexes`): nenhuma regra casa com elas
    ignored: frozenset[int] = frozenset()

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.documento_tipo, self.documento_id, self.sequencial_documento)


@dataclass(frozen=True)
class Match:
    offer: tuple[str, int, int]
    document: tuple[str, str, int]
    extracted_index: int | None  # posicao do item em `Document.items`; None = documento inteiro
    method: str
    kind: str = UNIQUE


@dataclass(frozen=True)
class OfferStatus:
    offer: tuple[str, int, int]
    status: str
    reason: str | None = None
    matches: int = 0


@dataclass
class CompraResult:
    matches: list[Match] = field(default_factory=list)
    statuses: list[OfferStatus] = field(default_factory=list)


# --- comparacoes ----------------------------------------------------------------


def digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def same_supplier(a: Any, b: Any) -> bool:
    """Mesmo CNPJ/CPF, ou mesma raiz de CNPJ (matriz e filial)."""
    da, db = digits(a), digits(b)
    if not da or not db:
        return False
    if da == db:
        return True
    return len(da) == 14 and len(db) == 14 and da[:8] == db[:8]


def close(a: float | None, b: float | None, tolerance: float = PRICE_TOLERANCE) -> bool:
    if a is None or b is None or a <= 0 or b <= 0:
        return False
    return abs(a - b) <= max(0.011, tolerance * max(a, b))


def item_number(value: Any) -> int | None:
    """"1", "01", "Item 3" -> numero. "1.2" e afins nao sao numero de item."""
    text = str(value or "").strip()
    found = re.fullmatch(r"(?:item\s*)?0*(\d{1,5})\.?", text, flags=re.IGNORECASE)
    return int(found.group(1)) if found else None


def tokens(text: str | None) -> frozenset[str]:
    plain = unicodedata.normalize("NFKD", (text or "").lower()).encode("ascii", "ignore").decode()
    return frozenset(t for t in re.findall(r"[a-z0-9]{3,}", plain) if t not in _STOPWORDS)


def similarity(a: str | None, b: str | None) -> float:
    """Quanto do lado com menos termos aparece no outro (0 a 1)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def _unit_price(item: dict[str, Any]) -> float | None:
    vu, vt, qtd = item.get("vu"), item.get("vt"), item.get("qtd")
    if vu:
        return float(vu)
    if vt and qtd:
        return float(vt) / float(qtd)
    return None


# --- documento com lista de itens -----------------------------------------------


def _break_tie(item: dict[str, Any], candidates: list[Offer]) -> tuple[list[Offer], str]:
    """Desempata candidatos de mesmo preco. Devolve os que sobraram e o sufixo do metodo."""
    number = item_number(item.get("n"))
    if number is not None:
        same = [o for o in candidates if o.numero_item == number]
        if len(same) == 1:
            return same, "+numero"
    qtd = item.get("qtd")
    same = [o for o in candidates if close(float(qtd), o.quantity)] if qtd else []
    if len(same) == 1:
        return same, "+quantidade"
    # So contam os termos que diferenciam os candidatos entre si (placa, chassi, modelo):
    # numa frota segurada, o resto da descricao e igual em todos.
    wanted = tokens(item.get("desc"))
    own = [tokens(o.description) for o in candidates]
    shared = frozenset.intersection(*own)
    scored = sorted(
        ((len((t - shared) & wanted) / max(1, len(t - shared)), o) for t, o in zip(own, candidates)),
        key=lambda p: -p[0],
    )
    if scored[0][0] >= MIN_SIMILARITY and scored[0][0] - scored[1][0] >= SIMILARITY_MARGIN:
        return [scored[0][1]], "+descricao"
    return candidates, "+grupo"


def _confirmation(item: dict[str, Any], offer: Offer, single_item: bool) -> str | None:
    """Sinal, alem de fornecedor e preco, de que a linha do documento e ESTE item.

    As ofertas sao so os itens de interesse da compra, e o documento lista tudo o que o
    fornecedor ganhou: uma linha de outro item (argolas de acrilico a R$ 40) pode ter o
    mesmo preco do unico item de interesse dele (espargidor a R$ 40). Preco igual sozinho
    nao diz que a linha e do item, nem que o documento e o dele. Devolve o sufixo do
    metodo, ou None quando nada confirma."""
    if item_number(item.get("n")) == offer.numero_item:
        return "+numero"
    if similarity(item.get("desc"), offer.description) >= MIN_SIMILARITY:
        return "+descricao"
    if single_item:  # a compra so tem este item: a linha nao tem de quem mais ser
        return "+item_unico"
    qtd = item.get("qtd")
    if qtd and float(qtd) > 1 and close(float(qtd), offer.quantity):  # 1 = 1 nao distingue nada
        return "+quantidade"
    return None


def _match_listed(doc: Document, offers: Sequence[Offer], single_item: bool = False) -> list[Match]:
    out: list[Match] = []
    for index, item in enumerate(doc.items):
        if index in doc.ignored:
            continue
        supplier = item.get("forn") or doc.supplier or doc.pncp_supplier
        if supplier:
            pool = [o for o in offers if same_supplier(o.supplier, supplier)]
            base = "fornecedor"
        else:
            pool, base = list(offers), ""
        if not pool:
            continue
        price = _unit_price(item)
        number = item_number(item.get("n"))
        by_price = [o for o in pool if close(price, o.unit_price)]
        if not supplier:  # sem fornecedor, preco igual sozinho pode ser coincidencia
            by_price = [
                o
                for o in by_price
                if o.numero_item == number or similarity(item.get("desc"), o.description) >= MIN_SIMILARITY
            ]
        if by_price:
            method = f"{base}+preco" if base else "preco"
            suffix = ""
            if len(by_price) > 1:
                by_price, suffix = _break_tie(item, by_price)
                method += suffix
            if len(by_price) > 1:
                out.extend(Match(o.key, doc.key, index, method, GROUP) for o in by_price)
                continue
            # Candidato unico (so ele tem o preco, ou so ele sobrou do desempate entre os
            # itens de interesse): ainda falta saber se a linha nao e de outro item.
            chosen = by_price[0]
            if suffix not in ("+numero", "+descricao"):
                confirmation = _confirmation(item, chosen, single_item)
                if confirmation is None:
                    out.append(Match(chosen.key, doc.key, index, method + UNCONFIRMED, WEAK))
                    continue
                if confirmation != suffix:
                    method += confirmation
            out.append(Match(chosen.key, doc.key, index, method))
            continue
        if supplier and number is not None:  # preco mudou (reajuste, lance final): numero + descricao
            same = [o for o in pool if o.numero_item == number]
            if len(same) == 1 and similarity(item.get("desc"), same[0].description) >= MIN_SIMILARITY:
                out.append(Match(same[0].key, doc.key, index, "fornecedor+numero"))
    matched = {m.offer for m in out if m.kind != WEAK}
    out.extend(m for m in _match_lots(doc, offers) if m.offer not in matched)
    return out


def _match_lots(doc: Document, offers: Sequence[Offer]) -> list[Match]:
    """Compra julgada por lote: o item homologado e o lote inteiro, e o documento abre
    o lote em varias linhas. Casa quando a soma das linhas e o valor do item."""
    lots: dict[int, float] = {}
    for index, item in enumerate(doc.items):
        if index in doc.ignored:
            continue
        number = item_number(item.get("lote"))
        if number is not None and item.get("vt"):
            lots[number] = lots.get(number, 0.0) + float(item["vt"])
    supplier = doc.supplier or doc.pncp_supplier
    out: list[Match] = []
    for number, total in lots.items():
        same = [
            o
            for o in offers
            if o.numero_item == number
            and (not supplier or same_supplier(o.supplier, supplier))
            and (close(total, o.total) or close(total, o.unit_price))
        ]
        if len(same) == 1:
            out.append(Match(same[0].key, doc.key, None, "fornecedor+lote" if supplier else "lote"))
    return out


# --- contrato sem lista de itens ------------------------------------------------


def _match_by_cover(doc: Document, offers: Sequence[Offer]) -> list[Match]:
    """Contrato sem item casado pela lista: fornecedor e valor global da capa."""
    supplier = doc.pncp_supplier or doc.supplier
    if not supplier:
        return []
    pool = [o for o in offers if same_supplier(o.supplier, supplier)]
    if not pool:
        return []
    value = doc.pncp_value if doc.pncp_value else doc.global_value

    def whole(chosen: Sequence[Offer], method: str, kind: str = UNIQUE) -> list[Match]:
        return [Match(o.key, doc.key, None, method, kind) for o in chosen]

    if close(value, sum(o.total or 0.0 for o in pool)):
        return whole(pool, "contrato:soma")
    same_total = [o for o in pool if close(value, o.total)]
    if len(same_total) == 1:
        return whole(same_total, "contrato:total_item")
    partial = [o for o in pool if _is_partial(value, o)]
    if len(partial) == 1:
        return whole(partial, "contrato:parcial")
    return whole(pool, "contrato:fornecedor", WEAK)


def _is_partial(value: float | None, offer: Offer) -> bool:
    """`value` = preco unitario x quantidade inteira, sem passar da homologada."""
    if not value or not offer.unit_price or not offer.quantity:
        return False
    if offer.unit_price < MIN_PARTIAL_PRICE:  # preco baixo divide qualquer valor: nao e evidencia
        return False
    units = value / offer.unit_price
    return abs(units - round(units)) < 1e-6 and 0 < round(units) <= offer.quantity


# --- a compra inteira -----------------------------------------------------------


def match_compra(
    offers: Sequence[Offer], documents: Sequence[Document], total_items: int | None = None
) -> CompraResult:
    """Casa as ofertas de UMA compra com os documentos dela. `total_items` e quantos
    itens a compra tem ao todo (de interesse ou nao); com um so, preco e fornecedor bastam."""
    result = CompraResult()
    for doc in documents:
        found = _match_listed(doc, offers, single_item=total_items == 1) if doc.items else []
        if doc.documento_tipo == "contrato" and all(m.kind == WEAK for m in found):
            # nada firme pela lista: vale a capa. Ligacao firme da capa substitui a fraca
            # da lista; a fraca da capa so entra para quem a lista nao citou.
            cover = _match_by_cover(doc, offers)
            sure = {m.offer for m in cover if m.kind != WEAK}
            listed = {m.offer for m in found}
            found = [m for m in found if m.offer not in sure] + [
                m for m in cover if m.kind != WEAK or m.offer not in listed
            ]
        result.matches.extend(found)
    by_offer: dict[tuple[str, int, int], set[str]] = {}
    count: dict[tuple[str, int, int], int] = {}
    for match in result.matches:
        by_offer.setdefault(match.offer, set()).add(match.kind)
        count[match.offer] = count.get(match.offer, 0) + 1
    for offer in offers:
        kinds = by_offer.get(offer.key, set())
        reason = None
        if UNIQUE in kinds:
            status = CASADO
        elif GROUP in kinds:
            status = GRUPO
        elif WEAK in kinds:
            status = FRACO
        else:
            status, reason = PENDENTE, _pending_reason(offer, documents)
        result.statuses.append(OfferStatus(offer.key, status, reason, count.get(offer.key, 0)))
    return result


def _pending_reason(offer: Offer, documents: Sequence[Document]) -> str:
    read = [doc for doc in documents if doc.sequencial_documento != NO_FILE]
    for doc in read:
        named = [doc.supplier, doc.pncp_supplier, *(item.get("forn") for item in doc.items)]
        if any(same_supplier(offer.supplier, s) for s in named):
            return NO_PRICE
    return SUPPLIER_ABSENT if read else NO_DOCUMENT
