"""Filtros locais aplicados a cada registro antes da persistencia."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from .config import Settings


class DiscardReason:
    NO_SIGNATURE = "sem_data_assinatura"
    OLD_SIGNATURE = "assinatura_fora_da_janela"
    CANCELLED = "cancelado"
    NO_ID = "sem_identificador"
    DERIVED_FROM_ATA = "contrato_derivado_de_ata"


class SuspicionReason:
    LONG_VALIDITY = "vigencia_maior_que_limite"
    VALIDITY_BEFORE_SIGNATURE = "vigencia_inicia_antes_da_assinatura"


@dataclass(frozen=True)
class DatasetFields:
    """De que campo do PNCP cada regra le, em cada dataset.

    Os nomes diferem entre atas e contratos porque seguimos a nomenclatura da
    API: a ata tem `vigencia_inicio`, o contrato tem `data_vigencia_inicio`.
    """

    identifier: str
    signature: str
    validity_start: str
    validity_end: str
    cancelled: str | None = None
    cancelled_at: str | None = None


ATA_FIELDS = DatasetFields(
    identifier="numero_controle_pncp_ata",
    signature="data_assinatura",
    validity_start="vigencia_inicio",
    validity_end="vigencia_fim",
    cancelled="cancelado",
    cancelled_at="data_cancelamento",
)

# A API nao devolve cancelamento para contratos, entao nao ha o que checar.
CONTRATO_FIELDS = DatasetFields(
    identifier="numero_controle_pncp",
    signature="data_assinatura",
    validity_start="data_vigencia_inicio",
    validity_end="data_vigencia_fim",
)


@dataclass
class FilterStats:
    """Contadores da execucao, exibidos ao final."""

    fetched: int = 0
    duplicates: int = 0
    kept: int = 0
    suspicious: int = 0
    derived_from_ata: int = 0
    failed_days: list[str] = field(default_factory=list)
    discarded: Counter = field(default_factory=Counter)
    #: chamadas de listagem feitas ao PNCP (uma por pagina, mais a do dia vazio)
    calls: int = 0
    # So a coleta incremental preenche (plano, fase 2): das capas mantidas, quantas sao
    # novas e quantas chegaram diferentes do que estava gravado; as iguais nao sao
    # regravadas; e quantas compras voltaram para a fila da etapa `itens`.
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    compras_reopened: int = 0

    @property
    def total_discarded(self) -> int:
        return sum(self.discarded.values())

    def add(self, other: "FilterStats") -> None:
        """Soma os contadores de uma pagina aos da rodada."""
        for name in ("fetched", "duplicates", "kept", "suspicious", "derived_from_ata", "new", "changed", "unchanged", "compras_reopened"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.discarded.update(other.discarded)

    def as_dict(self) -> dict[str, Any]:
        return {
            "fetched": self.fetched,
            "duplicates": self.duplicates,
            "kept": self.kept,
            "suspicious": self.suspicious,
            "derived_from_ata": self.derived_from_ata,
            "failed_days": self.failed_days,
            "discarded": dict(self.discarded),
            "calls": self.calls,
            "new": self.new,
            "changed": self.changed,
            "unchanged": self.unchanged,
            "compras_reopened": self.compras_reopened,
        }


def check_record(
    record: dict[str, Any],
    fields: DatasetFields,
    config: Settings,
    today: date | None = None,
) -> tuple[str | None, list[str]]:
    """Retorna (motivo_do_descarte | None, motivos_de_suspeita)."""
    today = today or date.today()

    if not record.get(fields.identifier):
        return DiscardReason.NO_ID, []

    # Corte que define a amostra: assinatura nos ultimos N dias.
    # Sem data de assinatura nao ha como atestar a atualidade do preco.
    signed_at = record.get(fields.signature)
    if signed_at is None:
        return DiscardReason.NO_SIGNATURE, []
    if signed_at < today - timedelta(days=config.signature_max_age_days):
        return DiscardReason.OLD_SIGNATURE, []

    cancelled = fields.cancelled and record.get(fields.cancelled)
    cancelled_at = fields.cancelled_at and record.get(fields.cancelled_at)
    if cancelled or cancelled_at is not None:
        return DiscardReason.CANCELLED, []

    reasons: list[str] = []
    start = record.get(fields.validity_start)
    end = record.get(fields.validity_end)
    if start and end and (end - start).days > config.suspicious_validity_days:
        reasons.append(SuspicionReason.LONG_VALIDITY)
    if start and start < signed_at:
        reasons.append(SuspicionReason.VALIDITY_BEFORE_SIGNATURE)

    return None, reasons
