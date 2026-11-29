import json

from pncp_collector.catalog_rules import (
    MATERIAL,
    SERVICO,
    build_prompt,
    catalog_tipo,
    class_quota,
    merge_ranked,
    parse_choice,
    plain,
)


def test_texto_plano_e_tipo_de_catalogo():
    assert plain("  Veículo  PICK-UP\n4x4 ") == "veiculo pick-up 4x4"
    assert [catalog_tipo(v) for v in ("M", "s", None, "X")] == [MATERIAL, SERVICO, None, None]


def test_candidatos_alternam_as_buscas_sem_repetir():
    assert merge_ranked([[1, 2, 3], [9, 2, 8], [1, 7]], 10) == [1, 9, 2, 7, 3, 8]
    assert merge_ranked([[1, 2, 3], [9, 2, 8]], 3) == [1, 9, 2]
    assert merge_ranked([[], [7]], 5) == [7] and merge_ranked([], 5) == []


def test_os_dois_catalogos_entram_e_o_campo_do_pncp_so_pesa():
    assert class_quota(MATERIAL) == {MATERIAL: 10, SERVICO: 5}
    assert class_quota(SERVICO) == {SERVICO: 10, MATERIAL: 5}
    assert class_quota(None) == {MATERIAL: 7, SERVICO: 7}


def test_pedido_leva_descricao_candidatos_e_tipo():
    prompt = build_prompt(
        "Caminhonete cabine dupla",
        MATERIAL,
        [{"cod": 5, "nome": "VEICULO PICK-UP", "grupo": "VEICULOS"}],
        [{"cod": 77, "classe": 5, "desc": "VEICULO PICK-UP, TRACAO: 4X4"}],
    )
    assert "DESCRICAO: Caminhonete cabine dupla" in prompt and "registra este item como material, mas" in prompt
    assert '"cod": 5' in prompt and '"cod": 77' in prompt


def choice(**answer):
    return parse_choice(json.dumps(answer), [5, 6], {77: 5, 88: 6})


def test_escolha_do_modelo_e_conferida():
    ok = choice(classe=5, item=77, c="alta")
    assert (ok.class_code, ok.item_code, ok.confidence, ok.rejected) == (5, 77, "alta", ())
    only_class = choice(classe=6, item=None, c="media")
    assert (only_class.class_code, only_class.item_code) == (6, None)
    none = choice(classe=None, item=None, c="baixa")
    assert (none.class_code, none.item_code, none.confidence) == (None, None, None)


def test_codigo_fora_dos_candidatos_e_descartado():
    invented = choice(classe=999, item=12345, c="alta")
    assert (invented.class_code, invented.item_code) == (None, None) and len(invented.rejected) == 2
    other_class = choice(classe=5, item=88, c="alta")  # o item 88 e da classe 6
    assert (other_class.class_code, other_class.item_code) == (5, None)
    assert other_class.rejected == ("item de outra classe",)
    by_item = choice(classe=None, item=88, c="media")  # item valido diz a classe
    assert (by_item.class_code, by_item.item_code) == (6, 88)
