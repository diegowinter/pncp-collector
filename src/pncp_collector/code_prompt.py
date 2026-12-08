"""Escolha do codigo do catalogo por modelo, com o catalogo da FAMILIA inteira na frente
(plano do pipeline, fase 6, entrega 3). Aqui ficam as partes sem banco e sem rede: o
catalogo compacto, o pedido e a leitura da resposta.

Em 2026-11-29 foram subagentes numa conversa que fizeram isto, lendo o catalogo compacto
da familia. A etapa automatica de antes mostrava ao modelo dois itens por classe
candidata e acertava o item em 11% das linhas. Aqui o modelo ve todos os itens da
familia, e varias descricoes vao no mesmo pedido para o catalogo ser pago uma vez so.

O codigo que o modelo devolve NAO e publicado direto: passa pelo conferidor de atributos
(`code_rules.Family.choose`), como qualquer outro.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .catalog_rules import short
from .code_rules import CatalogItem, is_generic

ITEM_CHARS = 260  # o item do catalogo e cortado aqui (o compacto de 29/11 cortava em 240)
DESCRIPTION_CHARS = 900
PER_REQUEST = 10  # descricoes por pedido: o catalogo (35 mil tokens em viatura) vai uma vez
HIGH, MEDIUM, LOW = "alta", "media", "baixa"

PROMPT = """Voce escolhe o codigo do catalogo federal de materiais (CATMAT) para itens comprados por orgaos publicos brasileiros.

Abaixo vem o CATALOGO da familia: cada classe abre com "## NOME DA CLASSE" e cada linha e "codigo|especificacao do item". O item "NOME: ..." e o GENERICO da classe: serve quando nenhum item especifico e compativel.

Depois vem a lista de ITENS COMPRADOS, cada um com um "id" e a descricao.

Para cada item comprado, responda:
- "id": o id dele.
- "codigo": o codigo do catalogo. Regras, nesta ordem:
  1. Escolha a classe pelo que o item E (picape, sedan, van, ambulancia, moto, caminhao basculante...), nao pelo uso que o orgao da a ele.
  2. Dentro da classe, escolha o item especifico SO se nada do que ele afirma contradiz a descricao: potencia, cilindrada, numero de lugares, portas, cambio, combustivel, tracao, cabine, carroceria, ano. O que a descricao nao informa nao contradiz. "Potencia minima 100 cv" no catalogo e compativel com um veiculo de 120 cv, e nao com um de 90.
  3. Se ha contradicao em todos os especificos, ou a descricao e vaga, use o GENERICO da classe. Generico certo vale mais que especifico errado. Nao escolha o "menos pior".
  4. Se o item nao e de nenhuma classe do catalogo, use null.
- "c": sua confianca no codigo: "alta", "media" ou "baixa".

Responda em JSON: uma lista com um objeto por item comprado, na mesma ordem.
"""

SCHEMA: dict[str, Any] = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "codigo": {"type": ["integer", "null"]},
            "c": {"type": "string", "enum": [HIGH, MEDIUM, LOW]},
        },
        "required": ["id", "codigo", "c"],
    },
}
#: tokens de saida por descricao (id, codigo e confianca), com folga
OUTPUT_TOKENS_EACH = 40


@dataclass(frozen=True)
class Answer:
    code: int | None
    confidence: str | None
    #: o que o modelo devolveu e nao foi aceito ("codigo fora do catalogo")
    rejected: str | None = None


def catalog_text(items: Iterable[CatalogItem], blocked: Iterable[int] = ()) -> str:
    """O catalogo compacto da familia: uma classe por bloco, o generico primeiro. O nome
    da classe sai do comeco de cada item (ja esta no titulo). Codigo bloqueado nao vai."""
    hidden = set(blocked)
    classes: dict[tuple[str, int], list[CatalogItem]] = {}
    for item in items:
        if item.code not in hidden:
            classes.setdefault((item.class_name, item.class_code), []).append(item)
    blocks = []
    for (name, _), members in sorted(classes.items()):
        members.sort(key=lambda i: (not is_generic(i.description, i.class_name), i.code))
        lines = [f"## {name}"]
        for item in members:
            text = " ".join((item.description or "").split())
            if text.upper().startswith(name.upper() + ","):
                text = text[len(name) + 1 :].strip()
            lines.append(f"{item.code}|{short(text, ITEM_CHARS)}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def build_prompt(catalog: str, descriptions: Sequence[tuple[int, str]]) -> str:
    """`descriptions`: [(id, descricao)]. Os ids so precisam ser unicos no pedido."""
    lines = [PROMPT, "CATALOGO:", catalog, "", "ITENS COMPRADOS:"]
    lines.extend(json.dumps({"id": number, "descricao": short(text, DESCRIPTION_CHARS)}, ensure_ascii=False) for number, text in descriptions)
    return "\n".join(lines)


def parse_answer(text: str, ids: Iterable[int], valid_codes: Mapping[int, Any] | set[int]) -> dict[int, Answer]:
    """Resposta do modelo -> id -> resposta conferida. ValueError se nao for o JSON
    pedido. Id que nao foi perguntado e ignorado; id sem resposta nao aparece; codigo que
    nao e da familia vira `None` com o motivo."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"resposta nao e JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("resposta nao e uma lista")
    wanted = set(ids)
    out: dict[int, Answer] = {}
    for entry in data:
        if not isinstance(entry, dict) or entry.get("id") not in wanted or entry["id"] in out:
            continue
        code, confidence = entry.get("codigo"), entry.get("c")
        confidence = confidence if confidence in (HIGH, MEDIUM, LOW) else None
        if code is not None and (isinstance(code, bool) or not isinstance(code, int) or code not in valid_codes):
            out[entry["id"]] = Answer(None, None, "codigo fora do catalogo")
        else:
            out[entry["id"]] = Answer(code, confidence if code is not None else None)
    return out


def chunks(rows: Sequence[Any], size: int = PER_REQUEST) -> list[Sequence[Any]]:
    return [rows[start : start + size] for start in range(0, len(rows), size)]
