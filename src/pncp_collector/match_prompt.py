"""Fase 7, etapa com modelo: o que as regras de `match_rules` nao resolveram.

So texto, sem PDF: o modelo recebe os precos homologados em aberto de UMA compra e os
documentos dela (capa + itens ja extraidos na fase 6) e diz em qual documento e em qual
linha cada preco esta. Aqui ficam o pedido e a leitura da resposta, sem banco e sem rede.

O modelo nao pode inventar ligacao: a resposta so vale se citar preco e documento que
foram enviados, linha que existe e, quando a capa do contrato informa o fornecedor,
fornecedor igual ao do preco.

E a palavra dele nao basta para `casado`. No piloto de 2026-11-28 o flash-lite deu
confianca "alta" a linhas de preco 30% diferente so porque as duas descricoes diziam
"caminhao". Por isso a ligacao so conta como unica se o codigo achar um sinal que nao
depende do julgamento do modelo (`_evidence`); sem sinal, fica gravada como `fraco`.

Plano do pipeline, fase 5: a conferencia de preco vai na frente. Antes de pagar, so vai
ao modelo o preco que algum documento da compra PODE confirmar (`can_confirm`): linha
com sinal objetivo e preco que nao diverge, ou contrato cujo valor global bate e cujo
objeto descreve o item. Na volta, toda ligacao passa por `match_rules.grade` (preco,
quantidade, atributos, confianca), e a linha que ja e de outro item nao e tomada
(`match_rules.one_line_one_item`).
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .match_rules import (
    GROUP,
    MIN_SIMILARITY,
    UNIQUE,
    WEAK,
    Document,
    Match,
    Offer,
    _confirmation,
    _is_partial,
    _unit_price,
    close,
    describes,
    grade,
    item_number,
    one_line_one_item,
    same_supplier,
    similarity,
    tokens,
)

STAGE_MODEL = "llm_texto"
SEM_PAR = "sem_par"

HIGH, MEDIUM, LOW = "alta", "media", "baixa"
NOT_THERE, UNSURE = "nao_consta", "insuficiente"

MAX_OFFERS_PER_REQUEST = 120  # a resposta cresce com os precos: acima disso, divide
LONG_DOCUMENT = 40  # documento com mais linhas que isso so vai com as linhas plausiveis
STRONG_SIMILARITY = 0.6
SPECIFIC_TOKENS = 5  # descricao com menos termos que isso e generica demais para decidir sozinha

MATCH_PROMPT = """Voce confere compras publicas brasileiras registradas no PNCP.

Abaixo estao os PRECOS HOMOLOGADOS de uma compra (item, fornecedor vencedor, quantidade e preco) e os DOCUMENTOS dessa mesma compra: atas de registro de precos e contratos, cada um com o fornecedor, o objeto, o valor global e as linhas de itens que foram lidas do PDF.

Para cada preco homologado, diga em qual documento, e em qual linha dele, esse item esta formalizado.

Como decidir:
- O fornecedor do documento tem de ser o do preco (o mesmo CNPJ/CPF, ou matriz e filial). Documento de outro fornecedor nao serve.
- A descricao pode estar resumida, ou trazer a marca e o modelo ofertados no lugar da especificacao do edital. Numero do item, quantidade e preco ajudam a confirmar.
- O preco unitario da linha tem de ser o homologado, ou ter explicacao: valor mensal no lugar do anual, total no lugar do unitario, linha sem preco. Linha com outro preco NAO serve, mesmo com descricao parecida: procure outra linha ou outro documento e, se nao houver, use "insuficiente".
- Descricao generica ("caminhao carga", "veiculo", "automovel") nao basta: so ligue se o preco, o numero do item ou a quantidade tambem baterem.
- O mesmo preco pode estar em mais de um documento (a ata e os contratos que saem dela): devolva todos.
- Contrato sem linhas de itens pode ser ligado pelo objeto e pelo valor global: use "i": null.
- Varios precos identicos do mesmo fornecedor (cotas, veiculos de uma frota): use o que distingue um do outro (placa, chassi, numero do item). Se nada distingue, nao escolha.
- Nao chute. Se os documentos nao trazem o item, ponha o preco em "sem_par" com motivo "nao_consta". Se pode ser, mas nao da para afirmar, use "insuficiente".

Confianca: "alta" quando fornecedor e item batem sem duvida; "media" quando batem com alguma divergencia explicavel; "baixa" quando e so o mais provavel.

Responda em JSON: {"casamentos": [{"o": "o1", "d": "d1", "i": 0, "c": "alta"}], "sem_par": [{"o": "o2", "motivo": "nao_consta"}]}
Todo preco recebido deve aparecer em "casamentos" ou em "sem_par".
"""

MATCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "casamentos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "o": {"type": "string"},
                    "d": {"type": "string"},
                    "i": {"type": ["integer", "null"]},
                    "c": {"type": "string", "enum": [HIGH, MEDIUM, LOW]},
                },
                "required": ["o", "d", "c"],
            },
        },
        "sem_par": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "o": {"type": "string"},
                    "motivo": {"type": "string", "enum": [NOT_THERE, UNSURE]},
                },
                "required": ["o", "motivo"],
            },
        },
    },
    "required": ["casamentos", "sem_par"],
}


@dataclass(frozen=True)
class MatchRequest:
    compra_key: str
    part: int
    prompt: str
    #: o que os apelidos do pedido querem dizer: {"offers": [[numero_item, seq]], "docs": [[tipo, id, seq]]}
    request_map: dict[str, list[list[Any]]]


@dataclass
class ModelAnswer:
    matches: list[Match] = field(default_factory=list)
    confirmed: set[tuple[str, int, int]] = field(default_factory=set)  # alta ou media
    not_there: set[tuple[str, int, int]] = field(default_factory=set)
    rejected: int = 0  # ligacoes que o modelo devolveu e nao passaram na conferencia


def _short(text: str | None, size: int) -> str | None:
    text = " ".join((text or "").split())
    return (text[:size] + "...") if len(text) > size else (text or None)


def _resembles(item: dict[str, Any], offer: Offer, strong: bool = False) -> bool:
    if close(_unit_price(item), offer.unit_price) or (item.get("vt") and close(float(item["vt"]), offer.total)):
        return True
    if not strong and item_number(item.get("n")) == offer.numero_item:
        return True
    return similarity(item.get("desc"), offer.description) >= (STRONG_SIMILARITY if strong else MIN_SIMILARITY)


def _evidence(offer: Offer, doc: Document, index: int | None) -> str | None:
    """Sinal objetivo de que a ligacao do modelo procede, ou None."""
    if index is None:  # documento inteiro: so o valor global confirma
        value = doc.pncp_value or doc.global_value
        if close(value, offer.total) or _is_partial(value, offer):
            return "valor"
        return None
    item = doc.items[index]
    same_price = close(_unit_price(item), offer.unit_price) or (item.get("vt") and close(float(item["vt"]), offer.total))
    # preco igual so vale com outro sinal de que a linha e deste item (`_confirmation`):
    # o documento lista tambem itens que nao sao de interesse, e o modelo erra por descricao
    if same_price and _confirmation(item, offer, single_item=False):
        return "preco"
    alike = similarity(item.get("desc"), offer.description)
    if item_number(item.get("n")) == offer.numero_item and alike >= MIN_SIMILARITY:
        return "numero"
    if len(tokens(offer.description)) >= SPECIFIC_TOKENS and alike >= STRONG_SIMILARITY:
        return "descricao"
    return None


def can_confirm(offer: Offer, documents: Sequence[Document], must_agree: Sequence[str] = ()) -> bool:
    """Algum documento da compra pode confirmar este preco? E a conferencia de preco na
    frente do modelo: se nenhuma linha tem sinal objetivo com preco que nao diverge, e
    nenhum contrato bate pelo valor global descrevendo o item, a resposta do modelo seria
    recusada de qualquer jeito, e o pedido nao e pago."""
    for doc in documents:
        if doc.pncp_supplier and not same_supplier(doc.pncp_supplier, offer.supplier):
            continue
        if _evidence(offer, doc, None) and describes(doc, offer):
            return True
        for index in range(len(doc.items)):
            if index in doc.ignored:
                continue
            evidence = _evidence(offer, doc, index)
            if evidence is None:
                continue
            graded = grade(Match(offer.key, doc.key, index, f"modelo:{HIGH}+{evidence}"), offer, doc, must_agree)
            if graded.kind == UNIQUE:
                return True
    return False


def _document_view(doc: Document, offers: Sequence[Offer]) -> dict[str, Any] | None:
    """Como o documento vai no pedido, ou None se nao tem o que dizer a estes precos."""
    supplier = doc.pncp_supplier or doc.supplier
    compatible = [
        o
        for o in offers
        if same_supplier(o.supplier, supplier)
        or any(same_supplier(o.supplier, item.get("forn")) for item in doc.items)
    ]
    lines = [(i, item) for i, item in enumerate(doc.items) if i not in doc.ignored]
    if supplier and not compatible:
        # Fornecedor do documento nao e de nenhum preco em aberto. A capa do contrato e
        # confiavel; o fornecedor lido do PDF de uma ata pode estar errado, entao a ata
        # ainda vai se alguma linha se parece muito com um dos precos.
        if doc.documento_tipo == "contrato":
            return None
        lines = [(i, item) for i, item in lines if any(_resembles(item, o, strong=True) for o in offers)]
        if not lines:
            return None
    elif len(lines) > LONG_DOCUMENT:
        lines = [(i, item) for i, item in lines if any(_resembles(item, o) for o in compatible or offers)]
    if not lines and doc.documento_tipo != "contrato":
        return None
    return {
        "tipo": doc.documento_tipo,
        "forn": supplier,
        "valor_global": doc.pncp_value or doc.global_value,
        "objeto": _short(doc.subject, 300),
        "itens": [
            {"i": i}
            | {
                k: (_short(v, 400) if k == "desc" else v)
                for k, v in item.items()
                if k in ("n", "lote", "desc", "marca", "qtd", "vu", "vt", "forn") and v is not None
            }
            for i, item in lines
        ],
    }


def build_requests(
    compra_key: str,
    offers: Sequence[Offer],
    documents: Sequence[Document],
    status: dict[tuple[str, int, int], str],
    must_agree: Mapping[str, Sequence[str]] | None = None,
) -> list[MatchRequest]:
    """Pedidos de uma compra para os precos em aberto (`offers`). Lista vazia quando
    nenhum documento tem o que dizer a eles. So entra o preco que algum documento pode
    confirmar (`can_confirm`); quem chama grava os que ficaram de fora como pulados."""
    attributes = must_agree or {}
    offers = [o for o in offers if can_confirm(o, documents, attributes.get(o.category or "", ()))]
    requests: list[MatchRequest] = []
    for part, start in enumerate(range(0, len(offers), MAX_OFFERS_PER_REQUEST)):
        chunk = offers[start : start + MAX_OFFERS_PER_REQUEST]
        views = [(doc, view) for doc in documents if (view := _document_view(doc, chunk)) is not None]
        if not views:
            continue
        lines = [MATCH_PROMPT, "PRECOS HOMOLOGADOS:"]
        for n, offer in enumerate(chunk, start=1):
            lines.append(
                json.dumps(
                    {
                        "o": f"o{n}",
                        "item": offer.numero_item,
                        "forn": offer.supplier,
                        "qtd": offer.quantity,
                        "vu": offer.unit_price,
                        "vt": offer.total,
                        "desc": _short(offer.description, 400),
                        "situacao": status.get(offer.key),
                    },
                    ensure_ascii=False,
                )
            )
        lines.append("\nDOCUMENTOS:")
        for n, (_, view) in enumerate(views, start=1):
            lines.append(json.dumps({"d": f"d{n}"} | view, ensure_ascii=False))
        requests.append(
            MatchRequest(
                compra_key,
                part,
                "\n".join(lines),
                {
                    "offers": [[o.numero_item, o.sequencial_resultado] for o in chunk],
                    "docs": [list(doc.key) for doc, _ in views],
                },
            )
        )
    return requests


def parse_answer(
    text: str,
    compra_key: str,
    request_map: dict[str, list[list[Any]]],
    offers: Sequence[Offer],
    documents: Sequence[Document],
    must_agree: Mapping[str, Sequence[str]] | None = None,
    taken: Mapping[tuple[tuple[str, str, int], int], Collection[tuple[str, int, int]]] | None = None,
) -> ModelAnswer:
    """Resposta do modelo -> ligacoes conferidas. ValueError se nao for o JSON pedido.
    `must_agree`: categoria -> atributos que tem de bater. `taken`: (documento, linha) ->
    precos a que as regras ja ligaram a linha como unica."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"resposta nao e JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("casamentos"), list):
        raise ValueError("resposta sem a lista `casamentos`")
    sent_offers = {f"o{n}": (compra_key, item, seq) for n, (item, seq) in enumerate(request_map["offers"], start=1)}
    sent_docs = {f"d{n}": tuple(key) for n, key in enumerate(request_map["docs"], start=1)}
    offer_by_key = {o.key: o for o in offers}
    doc_by_key = {d.key: d for d in documents}
    answer = ModelAnswer()
    attributes = must_agree or {}
    seen: set[tuple[Any, ...]] = set()
    for row in data["casamentos"]:
        if not isinstance(row, dict):
            continue
        offer = offer_by_key.get(sent_offers.get(str(row.get("o")), ()))
        doc = doc_by_key.get(sent_docs.get(str(row.get("d")), ()))
        index, confidence = row.get("i"), row.get("c")
        valid = (
            offer is not None
            and doc is not None
            and confidence in (HIGH, MEDIUM, LOW)
            and (index is None or (isinstance(index, int) and 0 <= index < len(doc.items)))
            and not (doc.pncp_supplier and not same_supplier(doc.pncp_supplier, offer.supplier))
        )
        if not valid or (offer.key, doc.key, index) in seen:
            answer.rejected += 0 if valid else 1
            continue
        seen.add((offer.key, doc.key, index))
        evidence = _evidence(offer, doc, index)
        sure = confidence != LOW and evidence is not None
        method = f"modelo:{confidence}+{evidence}" if evidence else f"modelo:{confidence}"
        match = Match(offer.key, doc.key, index, method, UNIQUE if sure else WEAK)
        answer.matches.append(grade(match, offer, doc, attributes.get(offer.category or "", ())))
    answer.matches = one_line_one_item(answer.matches, taken or {}, offer_by_key)
    answer.confirmed = {m.offer for m in answer.matches if m.kind == UNIQUE}
    linked = {m.offer for m in answer.matches}  # quem tem ligacao, mesmo fraca, nao e "nao consta"
    for row in data.get("sem_par") or []:
        if isinstance(row, dict) and row.get("motivo") == NOT_THERE:
            key = sent_offers.get(str(row.get("o")))
            if key in offer_by_key and key not in linked:
                answer.not_there.add(key)
    return answer


__all__ = [
    "GROUP",
    "MATCH_PROMPT",
    "MATCH_SCHEMA",
    "MatchRequest",
    "ModelAnswer",
    "SEM_PAR",
    "STAGE_MODEL",
    "build_requests",
    "parse_answer",
]
