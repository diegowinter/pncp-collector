"""Regras da coleta incremental (plano, fase 2). Funcoes puras: sem rede, sem banco.

A etapa `capas` deixou de varrer a janela inteira a cada rodada. Ela pergunta ao PNCP o
que foi INCLUIDO OU ALTERADO em cada dia (`/atas/atualizacao` e `/contratos/atualizacao`,
filtro por `dataAtualizacaoGlobal`) e so busca os dias que faltam. Aqui ficam as tres
decisoes dessa coleta:

- quais dias buscar (`delta_days`);
- o que fazer com cada capa que chega (`capa_action`);
- o que um item baixado de novo reabre (`item_changes`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from .filters import DiscardReason

#: nomes da coleta incremental em `collection_days` e `collection_runs`
DELTA_ATAS = "atas_alteradas"
DELTA_CONTRATOS = "contratos_alterados"
#: a varredura completa (comandos de manutencao `atas` e `contratos`)
FULL_DATASETS = ("atas", "contratos")

NOVA = "nova"
ALTERADA = "alterada"
IGUAL = "igual"
DESCARTADA = "descartada"

#: descarte que vale para capa NOVA mas nao tira do banco a capa que ja esta la: a ata que
#: foi cancelada tem de ser gravada como cancelada, e a capa que envelheceu continua sendo
#: o documento de precos ja publicados
_KEPT_WHEN_STORED = frozenset({DiscardReason.CANCELLED, DiscardReason.OLD_SIGNATURE})


def delta_days(
    scanned_on: Mapping[date, date],
    start: date,
    today: date,
    rescan_days: int,
) -> list[date]:
    """Dias de atualizacao a buscar nesta rodada, do mais antigo para o mais novo.

    `scanned_on`: dia -> data em que ele foi buscado por inteiro pela ultima vez. Vai de
    `start` ate ontem (hoje ainda nao acabou). Entra o dia nunca buscado e o dia da cauda:
    o que ainda nao foi buscado `rescan_days` dias depois de ter acabado e nem hoje. A
    cauda existe porque a pagina de um dia anda enquanto ele e lido (registro alterado de
    novo sai do dia) e porque o dia buscado na vespera pode ter sido lido antes de fechar.
    Rodar duas vezes no mesmo dia nao busca nada na segunda.
    """
    out: list[date] = []
    day = start
    while day < today:
        last = scanned_on.get(day)
        settled = day + timedelta(days=1 + max(0, rescan_days))
        if last is None or last < min(today, settled):
            out.append(day)
        day += timedelta(days=1)
    return out


def delta_start(
    first_delta_day: date | None,
    last_full_reference: date | None,
    today: date,
    max_age_days: int,
) -> date:
    """Primeiro dia de atualizacao que a coleta incremental cobre.

    O mais antigo entre o primeiro dia ja buscado e o dia de referencia da ultima
    varredura completa (o que mudou desde ela e o que falta). Os dois, e nao so o
    primeiro: os dias sao buscados em paralelo e o mais antigo pode falhar enquanto o
    seguinte fecha. Buraco no meio e preenchido por `delta_days`. Banco vazio: a janela de
    assinatura inteira, porque toda capa assinada nela foi incluida (logo, atualizada)
    dentro dela.
    """
    known = [day for day in (first_delta_day, last_full_reference) if day is not None]
    if known:
        return min(known)
    return today - timedelta(days=max_age_days)


def capa_action(stored: bool, same: bool, discard: str | None) -> str:
    """O que fazer com uma capa que a busca por atualizacao devolveu.

    `stored`: ja esta no banco. `same`: o payload e identico ao gravado. `discard`: o
    motivo de descarte dos filtros locais (`filters.check_record`), se houver.
    """
    if discard is not None and not (stored and discard in _KEPT_WHEN_STORED):
        return DESCARTADA
    if not stored:
        return NOVA
    return IGUAL if same else ALTERADA


@dataclass
class ItemChanges:
    """O que mudou nos itens de uma compra baixada de novo (numeros dos itens)."""

    #: descricao mudou: a previsao do classificador deixa de valer
    repredict: list[int] = field(default_factory=list)
    #: o item mudou no PNCP depois de o resultado ter sido buscado: buscar de novo
    refetch_results: list[int] = field(default_factory=list)


#: campos do item cuja mudanca pede o resultado de novo
_RESULT_FIELDS = ("data_atualizacao", "situacao_compra_item_nome", "tem_resultado", "descricao")


def item_changes(stored: Mapping[int, Mapping[str, Any]], fetched: Sequence[Mapping[str, Any]]) -> ItemChanges:
    """Compara os itens gravados de uma compra (`numero_item` -> campos) com os que
    acabaram de chegar. Item novo nao aparece aqui: nasce sem previsao e sem resultado, e
    as etapas seguintes ja o pegam."""
    changes = ItemChanges()
    for item in fetched:
        number = item.get("numero_item")
        old = stored.get(number)
        if old is None:
            continue
        if _text(old.get("descricao")) != _text(item.get("descricao")):
            changes.repredict.append(number)
        if old.get("results_fetched_at") is not None and any(
            _plain(old.get(name)) != _plain(item.get(name)) for name in _RESULT_FIELDS
        ):
            changes.refetch_results.append(number)
    return changes


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _plain(value: Any) -> Any:
    return _text(value) if isinstance(value, str) or value is None else value


def listing_calls(records_by_day: Sequence[int], page_size: int) -> int:
    """Chamadas de listagem para ler dias com esses totais de registros (dia vazio custa
    uma chamada)."""
    return sum(max(1, -(-records // page_size)) for records in records_by_day)
