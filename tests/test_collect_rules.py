"""Regras da coleta incremental (plano, fase 2): sem rede e sem banco."""

from datetime import date, datetime

from pncp_collector.collect_rules import (
    ALTERADA,
    DESCARTADA,
    IGUAL,
    NOVA,
    capa_action,
    delta_days,
    delta_start,
    item_changes,
    listing_calls,
)
from pncp_collector.filters import DiscardReason

D = date(2026, 12, 1)


def day(offset: int) -> date:
    return date.fromordinal(D.toordinal() + offset)


# --- quais dias buscar ---------------------------------------------------------------


def test_busca_do_inicio_ate_ontem_quando_nada_foi_buscado():
    assert delta_days({}, start=day(0), today=day(3), rescan_days=2) == [day(0), day(1), day(2)]


def test_hoje_nunca_entra_porque_o_dia_ainda_nao_acabou():
    assert delta_days({}, start=day(0), today=day(0), rescan_days=2) == []


def test_segunda_rodada_no_mesmo_dia_nao_busca_nada():
    scanned = {day(0): day(3), day(1): day(3), day(2): day(3)}
    assert delta_days(scanned, start=day(0), today=day(3), rescan_days=2) == []


def test_no_dia_seguinte_busca_ontem_e_refaz_a_cauda():
    scanned = {day(0): day(3), day(1): day(3), day(2): day(3)}
    # dia 0 ja foi buscado 3 dias depois de acabar: assentou; dias 1 e 2 estao na cauda
    assert delta_days(scanned, start=day(0), today=day(4), rescan_days=2) == [day(1), day(2), day(3)]


def test_cada_dia_e_buscado_uma_vez_por_rodada_ate_assentar():
    scanned: dict[date, date] = {}
    times = 0
    for today in range(1, 10):
        todo = delta_days(scanned, start=day(0), today=day(today), rescan_days=2)
        times += day(0) in todo
        scanned.update({d: day(today) for d in todo})
    assert times == 3  # no dia seguinte e mais dois dias de cauda


def test_sem_cauda_cada_dia_e_buscado_uma_vez():
    scanned = {day(0): day(1)}
    assert delta_days(scanned, start=day(0), today=day(2), rescan_days=0) == [day(1)]


def test_rodada_atrasada_refaz_uma_vez_o_dia_que_nao_tinha_assentado():
    scanned = {day(0): day(1)}  # buscado na vespera de fechar a cauda, depois dias sem rodar
    todo = delta_days(scanned, start=day(0), today=day(10), rescan_days=2)
    assert todo[0] == day(0)
    scanned.update({d: day(10) for d in todo})
    assert day(0) not in delta_days(scanned, start=day(0), today=day(11), rescan_days=2)


def test_buraco_no_meio_e_preenchido():
    scanned = {day(0): day(9), day(2): day(9)}
    assert delta_days(scanned, start=day(0), today=day(3), rescan_days=0) == [day(1)]


def test_ponto_de_partida():
    today = date(2026, 12, 5)
    # com historico: o primeiro dia ja buscado
    assert delta_start(date(2026, 9, 24), date(2026, 9, 24), today, 365) == date(2026, 9, 24)
    assert delta_start(date(2026, 9, 24), None, today, 365) == date(2026, 9, 24)
    # o primeiro dia falhou e o seguinte fechou: continua partindo da varredura completa
    assert delta_start(date(2026, 9, 26), date(2026, 9, 24), today, 365) == date(2026, 9, 24)
    # sem historico: a referencia da ultima varredura completa
    assert delta_start(None, date(2026, 9, 24), today, 365) == date(2026, 9, 24)
    # banco vazio: a janela de assinatura inteira
    assert delta_start(None, None, today, 365) == date(2025, 12, 5)


# --- o que fazer com a capa -----------------------------------------------------------


def test_capa_nova_alterada_e_igual():
    assert capa_action(stored=False, same=False, discard=None) == NOVA
    assert capa_action(stored=True, same=False, discard=None) == ALTERADA
    assert capa_action(stored=True, same=True, discard=None) == IGUAL


def test_capa_nova_descartada_pelos_filtros_nao_entra():
    for reason in (DiscardReason.CANCELLED, DiscardReason.OLD_SIGNATURE, DiscardReason.NO_SIGNATURE):
        assert capa_action(stored=False, same=False, discard=reason) == DESCARTADA


def test_ata_cancelada_que_ja_esta_no_banco_e_regravada():
    """Senao o banco continuaria dizendo que ela vale, e o preco seguiria publicado."""
    assert capa_action(stored=True, same=False, discard=DiscardReason.CANCELLED) == ALTERADA


def test_capa_que_envelheceu_continua_sendo_atualizada():
    assert capa_action(stored=True, same=False, discard=DiscardReason.OLD_SIGNATURE) == ALTERADA
    assert capa_action(stored=True, same=True, discard=DiscardReason.OLD_SIGNATURE) == IGUAL


def test_capa_gravada_que_perdeu_a_assinatura_nao_e_regravada():
    assert capa_action(stored=True, same=False, discard=DiscardReason.NO_SIGNATURE) == DESCARTADA


# --- item baixado de novo -------------------------------------------------------------

FETCHED_AT = datetime(2026, 11, 20, 12, 0)


def stored_item(**values):
    base = {
        "descricao": "Viatura tipo picape",
        "data_atualizacao": date(2026, 10, 1),
        "situacao_compra_item_nome": "Homologado",
        "tem_resultado": True,
        "results_fetched_at": FETCHED_AT,
    }
    return base | values


def fetched_item(numero=1, **values):
    base = {
        "numero_item": numero,
        "descricao": "Viatura tipo picape",
        "data_atualizacao": date(2026, 10, 1),
        "situacao_compra_item_nome": "Homologado",
        "tem_resultado": True,
    }
    return base | values


def test_item_igual_nao_reabre_nada():
    changes = item_changes({1: stored_item()}, [fetched_item()])
    assert changes.repredict == [] and changes.refetch_results == []


def test_espaco_a_mais_na_descricao_nao_conta_como_mudanca():
    changes = item_changes({1: stored_item()}, [fetched_item(descricao="Viatura  tipo picape ")])
    assert changes.repredict == [] and changes.refetch_results == []


def test_descricao_nova_pede_previsao_e_resultado_de_novo():
    changes = item_changes({1: stored_item()}, [fetched_item(descricao="Seguro de viatura")])
    assert changes.repredict == [1]
    assert changes.refetch_results == [1]


def test_item_alterado_no_pncp_pede_o_resultado_de_novo():
    changes = item_changes({1: stored_item()}, [fetched_item(data_atualizacao=date(2026, 12, 2))])
    assert changes.repredict == []
    assert changes.refetch_results == [1]


def test_item_cujo_resultado_nunca_foi_buscado_nao_precisa_reabrir():
    """Ele ja esta na fila da etapa `precos` (ou nao e de interesse)."""
    known = {1: stored_item(results_fetched_at=None, tem_resultado=False, situacao_compra_item_nome="Em andamento")}
    changes = item_changes(known, [fetched_item()])
    assert changes.refetch_results == []


def test_item_novo_na_compra_nao_aparece_nas_mudancas():
    changes = item_changes({1: stored_item()}, [fetched_item(), fetched_item(numero=2, descricao="Outro")])
    assert changes.repredict == [] and changes.refetch_results == []


def test_chamadas_de_listagem():
    assert listing_calls([0, 1, 500, 501], page_size=500) == 1 + 1 + 1 + 2
