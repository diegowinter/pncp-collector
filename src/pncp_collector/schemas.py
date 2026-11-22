"""Do payload da API para a linha do banco.

A unica transformacao de nome e camelCase -> snake_case; objetos aninhados sao
achatados carregando o caminho no nome (`orgaoEntidade.razaoSocial` ->
`orgao_entidade_razao_social`). Os valores vao como vieram, so convertidos para o
tipo da coluna. Nada de renomear campo do PNCP.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Boolean, Date, Integer, Numeric, String

from .detail_rules import is_target_file_type
from .models import Arquivo, Ata, Base, Contrato, Item, ItemResultado

logger = logging.getLogger(__name__)

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def to_snake(name: str) -> str:
    """camelCase -> snake_case. `numeroControlePNCPAta` -> `numero_controle_pncp_ata`."""
    return _CAMEL_BOUNDARY.sub("_", name).lower()


def parse_date(value: Any) -> date | None:
    """Aceita 'yyyy-MM-dd' e ISO com hora; o que nao for data vira None."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def parse_decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def parse_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def flatten(payload: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Achata o payload em chaves snake_case, mantendo o caminho no nome."""
    flat: dict[str, Any] = {}
    for key, value in payload.items():
        name = f"{prefix}{to_snake(key)}"
        if isinstance(value, dict):
            flat.update(flatten(value, prefix=f"{name}_"))
        else:
            flat[name] = value
    return flat


def _coerce(value: Any, column: Any) -> Any:
    kind = column.type
    if isinstance(kind, Date):
        return parse_date(value)
    if isinstance(kind, Numeric):
        return parse_decimal(value)
    if isinstance(kind, Integer):
        return parse_int(value)
    if isinstance(kind, Boolean):
        return None if value is None else bool(value)
    if isinstance(kind, String) and kind.length and isinstance(value, str):
        return _fit(value, kind.length, column.name)
    return value


def _fit(value: str, length: int, column: str) -> str:
    """Corta texto maior que a coluna. O payload inteiro segue intacto em `raw`.

    Sem isso um unico campo acima do limite (`processo` com a descricao inteira
    do pregao, por exemplo) vira DataError no upsert da pagina, derruba a
    varredura e trava a retomada na mesma pagina.
    """
    if len(value) <= length:
        return value
    logger.warning(
        "Campo %s com %d caracteres cortado para %d: %r",
        column,
        len(value),
        length,
        value[:60],
    )
    return value[:length]


def normalize(raw: dict[str, Any], model: type[Base]) -> dict[str, Any]:
    """Monta a linha a partir das colunas do modelo que existem no payload."""
    flat = flatten(raw)
    record: dict[str, Any] = {}

    for column in model.__table__.columns:
        if column.name in CONTROL_COLUMNS or column.name not in flat:
            continue
        value = _coerce(flat[column.name], column)
        # Coluna obrigatoria com valor nulo fica de fora: ou o default assume,
        # ou o registro ja vai ser descartado pelos filtros locais.
        if value is None and not column.nullable:
            continue
        record[column.name] = value

    record["raw"] = raw
    return record


# Colunas nossas: nunca vem do payload.
CONTROL_COLUMNS = frozenset(
    {
        "collected_at",
        "updated_at",
        "raw",
        "suspicious",
        "suspicious_reasons",
        "derived_from_ata",
        "derivation_match",
        # fase 2 (detalhamento)
        "detail_status",
        "detail_error",
        "detailed_at",
        "detail_attempts",
        "compra_key",
        "compra_resolved_by",
        "is_target_type",
        "is_valid",
        "is_winner",
        "documento_tipo",
        "documento_id",
        # fase 5 (classificador local de itens)
        "results_fetched_at",
        "predicted_category",
        "predicted_confidence",
        "predicted_interest",
        "predicted_model",
        "predicted_at",
        # fase 6 (download dos arquivos)
        "download_status",
        "download_error",
        "download_attempts",
        "downloaded_at",
        "storage_key",
        "file_ext",
        "content_type",
        "size_bytes",
        "sha256",
    }
)


def normalize_ata(raw: dict[str, Any]) -> dict[str, Any]:
    return normalize(raw, Ata)


def normalize_contrato(raw: dict[str, Any]) -> dict[str, Any]:
    return normalize(raw, Contrato)


# --- fase 2 (detalhamento) ------------------------------------------------------
# A chave da compra / do documento nao vem no payload de detalhe (ou vem com
# nome enganoso, ver docs/API_DETALHE.md); e injetada por quem chamou.


def normalize_item(raw: dict[str, Any], compra_key: str) -> dict[str, Any]:
    record = normalize(raw, Item)
    record["compra_key"] = compra_key
    return record


def normalize_resultado(
    raw: dict[str, Any], compra_key: str, numero_item: int, posicao: int
) -> dict[str, Any]:
    """`posicao` (0-based) so entra se sequencialResultado faltar no payload."""
    record = normalize(raw, ItemResultado)
    record["compra_key"] = compra_key
    record["numero_item"] = numero_item
    if record.get("sequencial_resultado") is None:
        record["sequencial_resultado"] = posicao + 1
    # Resultado em vigor chega com dataCancelamento "0001-01-01": e campo vazio.
    cancelamento = record.get("data_cancelamento")
    if cancelamento is not None and cancelamento.year == 1:
        record["data_cancelamento"] = None
    return record


def normalize_arquivo(
    raw: dict[str, Any],
    documento_tipo: str,
    documento_id: str,
    targets: frozenset[str],
) -> dict[str, Any]:
    record = normalize(raw, Arquivo)
    record["documento_tipo"] = documento_tipo
    record["documento_id"] = documento_id
    record["is_target_type"] = is_target_file_type(record.get("tipo_documento_nome"), targets)
    return record
