"""Fase 6 do plano: o pedido de escolha de codigo ao modelo e a leitura da resposta.
Regras puras, sem rede."""

import pytest

from pncp_collector import code_prompt
from pncp_collector.code_prompt import Answer
from pncp_collector.code_rules import CatalogItem

ITEMS = [
    CatalogItem(463232, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, TIPO MOTOR: FLEX , POTÊNCIA MOTOR: 120 CV"),
    CatalogItem(150066, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, NOME: VEÍCULO PICK-UP"),
    CatalogItem(320118, 16796, "MOTOCICLETA", "MOTOCICLETA, TIPO: CROSS, ANO/MODELO: 2005"),
    CatalogItem(150800, 16796, "MOTOCICLETA", "NOME: MOTOCICLETA"),
]


def test_catalogo_compacto_poe_o_generico_primeiro_e_esconde_o_bloqueado():
    text = code_prompt.catalog_text(ITEMS, blocked=[320118])
    assert text == "## MOTOCICLETA\n150800|NOME: MOTOCICLETA\n\n## VEÍCULO PICK-UP\n150066|NOME: VEÍCULO PICK-UP\n463232|TIPO MOTOR: FLEX , POTÊNCIA MOTOR: 120 CV"


def test_pedido_leva_o_catalogo_uma_vez_e_uma_linha_por_descricao():
    prompt = code_prompt.build_prompt("## X\n1|NOME: X", [(0, "Pick-up cabine dupla"), (1, "Moto 150 cc")])
    assert prompt.count("## X") == 1
    assert prompt.endswith('{"id": 0, "descricao": "Pick-up cabine dupla"}\n{"id": 1, "descricao": "Moto 150 cc"}')
    assert [len(c) for c in code_prompt.chunks(list(range(23)))] == [10, 10, 3]


def test_resposta_so_vale_com_codigo_da_familia_e_id_perguntado():
    valid = {463232, 150066}
    text = '[{"id": 0, "codigo": 463232, "c": "alta"}, {"id": 1, "codigo": 999, "c": "alta"}, {"id": 2, "codigo": null, "c": "baixa"}, {"id": 7, "codigo": 150066, "c": "alta"}, {"id": 0, "codigo": 150066, "c": "media"}]'
    parsed = code_prompt.parse_answer(text, range(4), valid)
    assert parsed == {
        0: Answer(463232, "alta"),  # a primeira resposta de um id vale
        1: Answer(None, None, "codigo fora do catalogo"),
        2: Answer(None, None),
    }  # id 3 ficou sem resposta; id 7 nao foi perguntado
    with pytest.raises(ValueError):
        code_prompt.parse_answer('{"id": 0}', range(1), valid)
    with pytest.raises(ValueError):
        code_prompt.parse_answer("nao e json", range(1), valid)
