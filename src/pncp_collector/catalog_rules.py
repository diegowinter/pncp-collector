"""Fase 8: classifica a descricao do item no catalogo federal (CATMAT/CATSER).

Dois niveis, os dois gravados:
  classe  o que o item e. No CATMAT e o PDM ("CAMINHAO CARGA", "PASTILHA FREIO"); no
          CATSER, a classe do servico.
  item    a especificacao detalhada dentro da classe (o CATMAT desce ate cor e material).
          E comum nao existir item compativel: nesse caso fica vazio.

Sem GPU. Os candidatos vem de tres buscas baratas: palavras em comum com a descricao dos
itens do catalogo, palavras em comum com o nome das classes (as duas por TF-IDF) e sentido
(vetores do Gemini sobre o nome das classes). O modelo so escolhe entre os candidatos, ou
responde que nenhum serve. Aqui ficam as partes sem banco e sem rede: textos, pedido,
leitura da resposta.

Procura-se nos DOIS catalogos, seja o que for que o PNCP diga do item. No piloto de
2026-11-28, "locacao de caminhonete" vinha marcada como material e "ambulancia furgao"
como servico; filtrando pelo campo, a classe certa nem chegava ao modelo. O campo so
decide de qual catalogo vem a maior parte dos candidatos.
"""

from __future__ import annotations

import json
import re
import struct
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

MATERIAL = "material"
SERVICO = "servico"

MAX_ITEMS = 14
LEXICAL_POOL = 40  # itens que a busca por palavras traz antes do corte
CLASSES_MAIN = 10  # classes candidatas do catalogo que o PNCP indica (M ou S)
CLASSES_OTHER = 5  # e do outro catalogo
CLASSES_EACH = 7  # dos dois, quando o PNCP nao indica

HIGH, MEDIUM, LOW = "alta", "media", "baixa"

EMBEDDING_PRICES_USD_PER_MTOK = {"gemini-embedding-2": 0.20, "gemini-embedding-001": 0.15}

CATALOG_PROMPT = """Voce classifica itens de compras publicas brasileiras no catalogo oficial do governo federal: CATMAT para materiais, CATSER para servicos.

Recebe a DESCRICAO de um item comprado e duas listas de candidatos tiradas do catalogo:
- CLASSES: o tipo de bem ou servico.
- ITENS: especificacoes detalhadas, cada uma dentro de uma classe.

Responda em JSON com:
- "classe": o codigo da classe que diz o que o item E. Tem de ser uma das candidatas. Use null se nenhuma serve.
- "item": o codigo do item do catalogo cuja especificacao e compativel com a descricao: nenhuma caracteristica informada na descricao pode contradizer a do item. Tem de ser um dos candidatos e pertencer a classe escolhida. E comum nao haver item compativel: nesse caso use null. Nao escolha o "menos pior".
- "c": sua confianca na classe: "alta", "media" ou "baixa".

Atencao:
- Classifique o que esta sendo comprado. Peca, acessorio, seguro, locacao, manutencao ou combustivel de um veiculo nao e o veiculo.
- Se a descricao e de um lote com varias coisas diferentes, classifique pela principal; se nao ha principal, use null.
"""

CATALOG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "classe": {"type": ["integer", "null"]},
        "item": {"type": ["integer", "null"]},
        "c": {"type": "string", "enum": [HIGH, MEDIUM, LOW]},
    },
    "required": ["classe", "item", "c"],
}


@dataclass(frozen=True)
class CatalogChoice:
    class_code: int | None
    item_code: int | None
    confidence: str | None
    rejected: tuple[str, ...] = ()  # o que o modelo devolveu e nao passou na conferencia


def plain(text: str | None) -> str:
    """Minusculas, sem acento, espacos colapsados: a forma que a busca por palavras ve."""
    flat = unicodedata.normalize("NFKD", (text or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", flat).strip()


def short(text: str | None, size: int) -> str:
    text = " ".join((text or "").split())
    return text[:size] + "..." if len(text) > size else text


def catalog_tipo(material_ou_servico: str | None) -> str | None:
    """O catalogo que o PNCP indica para o item (M ou S); None = nao indica."""
    return {"M": MATERIAL, "S": SERVICO}.get((material_ou_servico or "").upper())


def class_quota(tipo: str | None) -> dict[str, int]:
    """Quantas classes candidatas tirar de cada catalogo."""
    if tipo is None:
        return {MATERIAL: CLASSES_EACH, SERVICO: CLASSES_EACH}
    other = SERVICO if tipo == MATERIAL else MATERIAL
    return {tipo: CLASSES_MAIN, other: CLASSES_OTHER}


def class_text(name: str, context: str | None) -> str:
    """Texto de uma classe do catalogo para o vetor (formato de documento do gemini-embedding-2)."""
    return f"title: {short(name, 120)} | text: {short(name, 120)}. {short(context, 200)}"


def query_text(description: str) -> str:
    return f"task: search result | query: {short(description, 1500)}"


def pack_vector(values: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def embedding_cost_usd(model: str, tokens: int) -> float | None:
    price = EMBEDDING_PRICES_USD_PER_MTOK.get(model)
    return None if price is None else tokens * price / 1_000_000


def merge_ranked(rankings: Sequence[Sequence[Any]], limit: int) -> list[Any]:
    """Junta varias listas ordenadas numa so, alternando entre elas e sem repetir: o
    primeiro de cada busca entra antes do segundo de qualquer uma."""
    merged: list[Any] = []
    for position in range(max((len(r) for r in rankings), default=0)):
        for ranking in rankings:
            if position < len(ranking) and ranking[position] not in merged:
                merged.append(ranking[position])
                if len(merged) >= limit:
                    return merged
    return merged


def build_prompt(
    description: str,
    tipo: str | None,
    classes: Sequence[dict[str, Any]],
    items: Sequence[dict[str, Any]],
) -> str:
    """`classes`: [{"cod", "nome", "grupo"}]; `items`: [{"cod", "classe", "desc"}]."""
    lines = [CATALOG_PROMPT, f"DESCRICAO: {short(description, 700)}"]
    if tipo:
        kind = "servico" if tipo == SERVICO else "material"
        lines.append(f"O PNCP registra este item como {kind}, mas esse campo erra com frequencia: decida pela descricao.")
    lines.append("\nCLASSES:")
    lines.extend(json.dumps(c, ensure_ascii=False) for c in classes)
    lines.append("\nITENS:")
    lines.extend(json.dumps({**i, "desc": short(i.get("desc"), 320)}, ensure_ascii=False) for i in items)
    return "\n".join(lines)


def parse_choice(text: str, classes: Sequence[int], item_class: dict[int, int]) -> CatalogChoice:
    """Resposta do modelo -> escolha conferida. `item_class`: item candidato -> classe dele.
    ValueError se nao for o JSON pedido. Codigo fora dos candidatos e descartado."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"resposta nao e JSON: {exc}") from exc
    if not isinstance(data, dict) or "classe" not in data:
        raise ValueError("resposta sem `classe`")
    class_code, item_code, confidence = data.get("classe"), data.get("item"), data.get("c")
    rejected: list[str] = []
    if item_code is not None and item_code not in item_class:
        rejected.append("item fora dos candidatos")
        item_code = None
    if class_code is not None and class_code not in classes:
        rejected.append("classe fora dos candidatos")
        class_code = None
    if item_code is not None:
        if class_code is None:  # o item e valido e diz a classe
            class_code = item_class[item_code]
        elif item_class[item_code] != class_code:
            rejected.append("item de outra classe")
            item_code = None
    return CatalogChoice(
        class_code,
        item_code,
        confidence if confidence in (HIGH, MEDIUM, LOW) and class_code is not None else None,
        tuple(rejected),
    )
