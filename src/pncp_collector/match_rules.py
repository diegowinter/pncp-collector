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
    fornecedor_outro+preco+numero+descricao | +troca   (fase 8) a linha diz OUTRO
                                fornecedor, com o mesmo numero e o mesmo preco: vale com
                                o mesmo produto, ou com os fornecedores trocados entre as
                                linhas da ata (`_contrary_supplier`); confianca `media`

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

Plano do pipeline, fase 5: toda ligacao passa por `grade`, que confere o preco e a
quantidade do PNCP contra a linha do PDF (`price_rules`) e da a confianca (`forte`,
`media`, `fraca`). A ligacao unica vira fraca, com o motivo em `Match.weak_reason`, quando:

  preco_diverge                 o preco da linha e outro e nada o explica (era o caso de
                                "fornecedor+numero", que aceitava qualquer diferenca)
  atributo_diferente            os dois textos afirmam coisas diferentes sobre um atributo
                                que a categoria manda bater (calibre, agente, 15+1 lugares)
  sem_fornecedor_nem_descricao  o documento nao diz o fornecedor e a linha nao tem nem um
                                termo do produto em comum com o item ("Granada" contra
                                "cartucho calibre 12"): numero e preco sozinhos nao bastam
  objeto_generico               casado pela capa do contrato, e nem o objeto nem a lista do
                                documento descrevem o item
  linha_de_outro_item           (etapa com modelo) a linha ja e de outro item, que nao e
                                gemeo deste (`twins`)
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from . import attribute_rules
from .price_rules import DIVERGE, IGUAL, Q_DIFERENTE, SEM_PRECO_NO_PDF, VIRGULA_DESLOCADA, PriceCheck, check_price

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

# Confianca de uma ligacao (`Match.confidence`). So `forte` e `media` publicam.
FORTE = "forte"
MEDIA = "media"
FRACA = "fraca"

# Por que uma ligacao que seria unica ficou fraca (`Match.weak_reason`).
WHY_PRICE = "preco_diverge"
#: o metodo em que `virgula_deslocada` nao derruba a ligacao (fase 8, correcao 2)
COMMA_TRUSTED = "fornecedor+numero"
WHY_ATTRIBUTE = "atributo_diferente"
WHY_NO_SUPPLIER = "sem_fornecedor_nem_descricao"
WHY_OBJECT = "objeto_generico"
WHY_LINE_TAKEN = "linha_de_outro_item"

#: sufixo do metodo quando a linha e de itens gemeos (`_share_twins`), no lugar de "+grupo"
TWINS = "+gemeos"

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
TWIN_SIMILARITY = 0.6  # itens gemeos: a maior parte dos termos em comum ("bieleta veiculo" e "pivo veiculo" nao sao)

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
    category: str | None = None  # categoria prevista: resumo e atributos que tem de bater
    estimated: float | None = None  # preco unitario estimado (desempata total x unitario)
    unit: str | None = None  # unidade de medida do item no PNCP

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
    #: posicao em `items` -> marcas do conferidor da leitura (`checks.lines`)
    flags: Mapping[int, Sequence[str]] = field(default_factory=dict)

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
    # fase 5 do plano (`grade`): conferencia de preco e de quantidade, confianca e, na
    # ligacao que ficou fraca, o motivo
    price_check: str | None = None
    quantity_check: str | None = None
    confidence: str | None = None
    weak_reason: str | None = None
    #: unitario que a linha do PDF da (o que se publica em `total_como_unitario`)
    pdf_unit: float | None = None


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


# --- conferencia e confianca de uma ligacao (fase 5 do plano) ---------------------

#: palavras do objeto de um contrato que nao dizem que produto e
_GENERIC = frozenset(
    "veiculo viatura automotor automovel aquisicao fornecimento contratacao compra registro preco empresa "
    "novo nova zero quilometro municipio municipal prefeitura secretaria fundo atender atendimento necessidade "
    "demanda ano fabricacao minimo minima capacidade equipamento material produto servico diverso objeto futura "
    "eventual publica publico saude educacao transporte destinado uso especializada presente termo contrato "
    "pregao eletronico processo licitacao recurso convenio "
    # nomes de familia, que o lancador e o projetil (ou a granada) trazem igual
    "nao letal menos menor potencial ofensivo calibre tipo".split()
)


def _stem(token: str) -> str:
    """Plural simples: "caminhoes" e "caminhao", "vans" e "van"."""
    if token.endswith("oes"):
        return token[:-3] + "ao"
    if token.endswith(("res", "ses", "zes")) and len(token) > 5:  # espargidores, motores
        return token[:-2]
    if token.endswith("is") and len(token) > 4:
        return token[:-2] + "l"
    return token[:-1] if token.endswith("s") and len(token) > 3 else token


def specific_tokens(text: str | None) -> frozenset[str]:
    """Termos que dizem QUE produto e: sem numero solto e sem palavra de edital."""
    return frozenset(t for t in (_stem(t) for t in tokens(text)) if not t.isdigit() and t not in _GENERIC)


def describes(doc: Document, offer: Offer) -> bool:
    """O documento descreve o item? Vale o objeto da capa com ao menos um termo do
    produto em comum ("pick-up cabine dupla", nao "aquisicao de veiculo"), ou uma linha
    da lista de itens parecida com a descricao."""
    if specific_tokens(doc.subject) & specific_tokens(offer.description):
        return True
    return any(
        similarity(item.get("desc"), offer.description) >= MIN_SIMILARITY
        for index, item in enumerate(doc.items)
        if index not in doc.ignored
    )


def line_supplier(doc: Document, item: Mapping[str, Any], offers: Sequence[Offer]) -> str | None:
    """O fornecedor que vale para uma linha: o dela, senao o do documento, senao o da capa.
    O fornecedor que so o PDF diz (ata; contrato sem capa) e que nao e fornecedor de
    NENHUM preco da compra nao e levado em conta: na releitura de 2026-12-08 o modelo
    devolveu como "fornecedor da ata" o CNPJ do proprio orgao e numeros truncados, e a
    linha certa deixava de casar. Sem ele, vale a regra do documento sem fornecedor."""
    if doc.pncp_supplier:
        return item.get("forn") or doc.supplier or doc.pncp_supplier
    read = item.get("forn") or doc.supplier
    if read and not any(same_supplier(o.supplier, read) for o in offers):
        return None
    return read


def no_supplier(method: str, doc: Document, line: Mapping[str, Any]) -> bool:
    """A ligacao foi feita sem fornecedor: pelas regras do documento sem fornecedor
    ("preco+numero", "preco+descricao"), ou, na etapa com modelo, num documento que nao
    diz fornecedor nenhum."""
    if method.startswith("modelo"):
        return not (line.get("forn") or doc.supplier or doc.pncp_supplier)
    return not method.startswith("fornecedor")


def _same_product(a: str | None, b: str | None) -> bool:
    """Os dois textos falam do mesmo produto: descricao parecida, ou ao menos um termo do
    produto em comum ("Projetil nao letal" e "CALIBRE 12 - PROJETIL DE BORRACHA")."""
    return similarity(a, b) >= MIN_SIMILARITY or bool(specific_tokens(a) & specific_tokens(b))


def confidence(method: str, kind: str, price_check: str | None, quantity_check: str | None) -> str:
    """`forte`: fornecedor, preco igual e numero ou descricao, com a quantidade sem
    discordar (o metodo que nao errou nenhuma em 180 na auditoria de 2026-12-05).
    `media`: as outras ligacoes unicas. `fraca`: o que nao e ligacao unica."""
    if kind != UNIQUE:
        return FRACA
    main = method.startswith("fornecedor+preco") and ("+numero" in method or "+descricao" in method)
    if main and price_check == IGUAL and quantity_check != Q_DIFERENTE:
        return FORTE
    return MEDIA


def by_cover(method: str) -> bool:
    """Ligacao com o documento inteiro pela capa ou pelo valor global (sem linha)."""
    return method.startswith("contrato:") or method.endswith("+valor")


def grade(match: Match, offer: Offer, doc: Document, must_agree: Sequence[str] = ()) -> Match:
    """Confere o preco e a quantidade da ligacao e da a confianca. A ligacao unica sem
    base vira fraca, com o motivo (ver o comeco do modulo)."""
    index = match.extracted_index
    line = doc.items[index] if index is not None else None
    if line is not None:
        check = check_price(offer.unit_price, offer.quantity, offer.total, line, doc.flags.get(index, ()), offer.unit, offer.estimated)
    elif "lote" in match.method:  # a soma do lote ja foi conferida com o preco do item
        check = PriceCheck(IGUAL)
    else:
        check = PriceCheck(SEM_PRECO_NO_PDF)
    kind, why = match.kind, match.weak_reason
    if kind == UNIQUE:
        if line is None:
            why = WHY_OBJECT if by_cover(match.method) and not describes(doc, offer) else None
        elif check.check == DIVERGE or (
            check.check == VIRGULA_DESLOCADA and (match.method != COMMA_TRUSTED or not offer.estimated)
        ):
            # fase 8: com fornecedor e numero do item batendo e preco estimado para
            # desempatar, a virgula deslocada nao derruba: a publicacao fica com o lado
            # (PNCP ou PDF) mais perto do estimado (`publish_rules.comma_pdf_wins`)
            why = WHY_PRICE
        elif attribute_rules.conflicts(offer.description, line.get("desc"), must_agree):
            why = WHY_ATTRIBUTE
        elif no_supplier(match.method, doc, line) and not _same_product(line.get("desc"), offer.description):
            why = WHY_NO_SUPPLIER
        if why:
            kind = WEAK
    return replace(
        match,
        kind=kind,
        weak_reason=why,
        price_check=check.check,
        quantity_check=check.quantity,
        pdf_unit=check.pdf_unit,
        confidence=confidence(match.method, kind, check.check, check.quantity),
    )


def twins(a: Offer, b: Offer) -> bool:
    """Itens gemeos: mesmo fornecedor, mesmo preco unitario e descricao parecida. E o
    mesmo produto comprado em dois itens (cota principal e reservada, dois lotes iguais), e
    o documento costuma traze-los numa linha so, com a quantidade somada."""
    return (
        same_supplier(a.supplier, b.supplier)
        and close(a.unit_price, b.unit_price)
        and similarity(a.description, b.description) >= TWIN_SIMILARITY
    )


Slot = tuple[tuple[str, str, int], int]


def one_line_one_item(
    matches: Sequence[Match],
    taken: Mapping[Slot, Collection[tuple[str, int, int]]],
    offers: Mapping[tuple[str, int, int], Offer],
) -> list[Match]:
    """Uma linha de PDF so pode ser a ligacao unica de UM item; a excecao sao os itens
    gemeos (`twins`), que sao o mesmo produto. `taken`: (documento, linha) -> precos a que
    as regras ja ligaram a linha. Das ligacoes novas (as do modelo) para uma mesma linha,
    entra primeiro a de melhor base (preco igual, depois numero, depois a ordem em que
    vieram); a que disputa a linha com um item que nao e gemeo vira fraca, com o motivo
    `linha_de_outro_item`."""

    def rank(match: Match) -> tuple[bool, bool, bool]:
        return (match.price_check == IGUAL, "+preco" in match.method, "+numero" in match.method)

    holders: dict[Slot, list[tuple[str, int, int]]] = {slot: list(keys) for slot, keys in taken.items()}
    refused: set[int] = set()
    candidates = [m for m in matches if m.kind == UNIQUE and m.extracted_index is not None]
    for match in sorted(candidates, key=rank, reverse=True):
        held = holders.setdefault((match.document, match.extracted_index), [])
        mine = offers.get(match.offer)
        others = [key for key in held if key != match.offer]
        if all(mine is not None and key in offers and twins(mine, offers[key]) for key in others):
            held.append(match.offer)
        else:
            refused.add(id(match))
    return [
        replace(m, kind=WEAK, weak_reason=WHY_LINE_TAKEN, confidence=FRACA) if id(m) in refused else m for m in matches
    ]


Grader = Callable[[Match, Document], Match]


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


def _share_twins(doc: Document, offers: Sequence[Offer], matches: list[Match]) -> list[Match]:
    """Empate de preco entre itens GEMEOS (`twins`) cuja descricao se parece com a da
    linha: nao ha o que desempatar, a linha e do mesmo produto para todos. Cada um fica
    ligado a ela (fornecedor, preco e descricao batem). Empate entre itens que nao sao
    gemeos continua empate."""
    by_key = {o.key: o for o in offers}
    tied: dict[int, list[tuple[str, int, int]]] = {}
    for match in matches:
        if match.kind == GROUP and match.extracted_index is not None:
            tied.setdefault(match.extracted_index, []).append(match.offer)
    shared = set()
    for index, keys in tied.items():
        group = [by_key[key] for key in keys]
        alike = all(similarity(doc.items[index].get("desc"), o.description) >= MIN_SIMILARITY for o in group)
        if alike and all(twins(a, b) for n, a in enumerate(group) for b in group[n + 1 :]):
            shared.add(index)
    return [
        replace(m, method=m.method.replace("+grupo", TWINS), kind=UNIQUE) if m.kind == GROUP and m.extracted_index in shared else m
        for m in matches
    ]


def _match_listed(
    doc: Document, offers: Sequence[Offer], single_item: bool = False, grader: Grader | None = None
) -> list[Match]:
    out: list[Match] = []
    for index, item in enumerate(doc.items):
        if index in doc.ignored:
            continue
        supplier = line_supplier(doc, item, offers)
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
            if item.get("forn") or doc.supplier:
                # o PDF diz um fornecedor, que foi deixado de lado por nao ser de nenhum
                # preco da compra (`line_supplier`): ai a linha so vale com o numero do
                # item E o mesmo produto (a ata do cadastro de reserva repete preco e texto)
                by_price = [o for o in by_price if o.numero_item == number and _same_product(item.get("desc"), o.description)]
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
    out = _share_twins(doc, offers, out)
    out.extend(_contrary_supplier(doc, offers, out))
    if grader is not None:
        out = [grader(m, doc) for m in out]
    matched = {m.offer for m in out if m.kind != WEAK}
    lots = [m for m in _match_lots(doc, offers) if m.offer not in matched]
    out.extend(grader(m, doc) for m in lots) if grader is not None else out.extend(lots)
    return out


#: comeca com "fornecedor": a linha tem fornecedor (`no_supplier` e falso); cabe nos 40
#: caracteres de `item_matches.method`
CONTRARY = "fornecedor_outro"


def _contrary_supplier(doc: Document, offers: Sequence[Offer], found: Sequence[Match]) -> list[Match]:
    """Fase 8 (correcao 4; Diego: "pode seguir"): a linha de MESMO numero e MESMO preco
    unitario do item, com OUTRO fornecedor (um dos da compra, ou o da capa do contrato).
    Numero e preco sozinhos nao bastam; vale com mais um sinal do item:
      +descricao  (so contrato) a linha fala do mesmo produto (`_same_product`): contrato
                  assinado com outra empresa ao mesmo preco (remanescente) ou fornecedor
                  errado no PNCP. Na ata com fornecedor do documento, a linha e dele (a do
                  cadastro de reserva repete numero, preco e texto);
      +troca      ata em que o fornecedor do item aparece em OUTRA linha do documento e o
                  da linha venceu outro item da compra: a leitura trocou os fornecedores
                  entre as linhas (medido em 2026-12-10: compras com 4 e 5 itens todos
                  deslocados).
    So para o item sem ligacao unica nem empate neste documento, e linha que nenhuma
    ligacao unica usa; uma linha so por item (duas candidatas: nada)."""
    used = {m.extracted_index for m in found if m.kind == UNIQUE}
    linked = {m.offer for m in found if m.kind in (UNIQUE, GROUP)}
    lines = [(index, item, line_supplier(doc, item, offers)) for index, item in enumerate(doc.items) if index not in doc.ignored]
    out: list[Match] = []
    for offer in offers:
        if offer.key in linked:
            continue
        candidates = []
        for index, item, supplier in lines:
            if index in used or not supplier or same_supplier(offer.supplier, supplier):
                continue
            if item_number(item.get("n")) != offer.numero_item or not close(_unit_price(item), offer.unit_price):
                continue
            if doc.documento_tipo == "contrato" and _same_product(item.get("desc"), offer.description):
                candidates.append((index, "+descricao"))
            elif (
                item.get("forn")
                and any(same_supplier(o.supplier, supplier) for o in offers if o.key != offer.key)
                and any(same_supplier(offer.supplier, other) for i, _, other in lines if i != index)
            ):
                candidates.append((index, "+troca"))
        if len(candidates) == 1:
            index, signal = candidates[0]
            out.append(Match(offer.key, doc.key, index, f"{CONTRARY}+preco+numero{signal}"))
    return out


def lot_number(item: Mapping[str, Any]) -> int | None:
    """Numero do lote da linha: o campo `lote` ou, sem ele, o comeco de um numero de
    item "2.1" (lote 2, item 1; fase 8, F088)."""
    number = item_number(item.get("lote"))
    if number is None:
        found = re.fullmatch(r"0*(\d{1,4})\.\d{1,3}", str(item.get("n") or "").strip())
        number = int(found.group(1)) if found else None
    return number


def _match_lots(doc: Document, offers: Sequence[Offer]) -> list[Match]:
    """Compra julgada por lote: o item homologado e o lote inteiro, e o documento abre
    o lote em varias linhas. Casa quando a soma das linhas e o valor do item. O
    fornecedor e o do documento ou, sem ele, o das linhas do lote. Lote de uma linha so
    fica ligado a ela: a conferencia de preco ve o total do lote como unitario e a
    publicacao usa o unitario e a quantidade do PDF."""
    lots: dict[int, list[int]] = {}
    for index, item in enumerate(doc.items):
        if index in doc.ignored:
            continue
        number = lot_number(item)
        if number is not None and item.get("vt"):
            lots.setdefault(number, []).append(index)
    out: list[Match] = []
    for number, indexes in lots.items():
        total = sum(float(doc.items[i]["vt"]) for i in indexes)
        lines = {doc.items[i].get("forn") for i in indexes} - {None, ""}
        supplier = doc.supplier or doc.pncp_supplier or (next(iter(lines)) if len(lines) == 1 else None)
        same = [
            o
            for o in offers
            if o.numero_item == number
            and (not supplier or same_supplier(o.supplier, supplier))
            and (close(total, o.total) or close(total, o.unit_price))
        ]
        if len(same) == 1:
            index = indexes[0] if len(indexes) == 1 else None
            out.append(Match(same[0].key, doc.key, index, "fornecedor+lote" if supplier else "lote"))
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
    offers: Sequence[Offer],
    documents: Sequence[Document],
    total_items: int | None = None,
    must_agree: Mapping[str, Sequence[str]] | None = None,
) -> CompraResult:
    """Casa as ofertas de UMA compra com os documentos dela. `total_items` e quantos
    itens a compra tem ao todo (de interesse ou nao); com um so, preco e fornecedor bastam.
    `must_agree`: categoria prevista do item -> atributos que tem de bater entre a
    descricao do PNCP e a linha do PDF (`categories.must_agree`)."""
    result = CompraResult()
    by_key = {o.key: o for o in offers}
    attributes = must_agree or {}

    def grader(match: Match, doc: Document) -> Match:
        offer = by_key[match.offer]
        return grade(match, offer, doc, attributes.get(offer.category or "", ()))

    for doc in documents:
        found = _match_listed(doc, offers, single_item=total_items == 1, grader=grader) if doc.items else []
        if doc.documento_tipo == "contrato" and all(m.kind == WEAK for m in found):
            # nada firme pela lista: vale a capa. Ligacao firme da capa substitui a fraca
            # da lista; a fraca da capa so entra para quem a lista nao citou.
            cover = [grader(m, doc) for m in _match_by_cover(doc, offers)]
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
