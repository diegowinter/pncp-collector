"""Fase 6 do plano: o que a publicacao faz com o codigo do catalogo. O conferidor de
atributos derruba o codigo que contradiz a descricao para o generico do tipo, toda linha
ganha o tipo de comparacao, a descricao identica sai com um codigo so e a enriquecida que
inventa nao sai. Regras puras, sem banco."""

from pncp_collector import categories as category_files
from pncp_collector.code_rules import CatalogItem, Family
from pncp_collector.models import PriceState
from pncp_collector.publish_rules import BY_CHECKER, BY_PACKAGE, WARN_GENERIC, WARN_UNCHECKED, decide, decide_all

from test_publish_rules import context, decision, keys_of, match, price

RULES = category_files.code_rules_for(category_files.load()["viatura"], 2026)
CTX = "VEÍCULOS SOBRE RODAS; VEÍCULOS"
PICKUP_CD = CatalogItem(150070, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, TIPO TRAÇÃO: 4X4, CARACTERÍSTICAS ADICIONAIS: CABINE DUPLA, POTÊNCIA MOTOR: 190 CV", context=CTX)
PICKUP = CatalogItem(150066, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, NOME: VEÍCULO PICK-UP", context=CTX)
FAMILIES = {"viatura": Family([PICKUP_CD, PICKUP], RULES)}
ITEMS = {
    ("material", 150070): (PICKUP_CD.description, "VEÍCULO PICK-UP", CTX),
    ("material", 150066): (PICKUP.description, "VEÍCULO PICK-UP", CTX),
    ("material", 777): ("TRATOR AGRÍCOLA, POTÊNCIA: 75 CV", "TRATOR", "MÁQUINAS"),
}


def published(p, links=None, families=FAMILIES, **fields):
    ctx = context([p], matches=links)
    key = keys_of(p, ctx).base
    return decide(p, context([p], [decision(key, **fields)], matches=links, families=families, catalog_items=ITEMS))


def test_codigo_que_passa_na_conferencia_fica_e_a_linha_ganha_o_tipo():
    out = published(price(), descricao_especifica="PICK-UP cabine dupla 4x4, 190 cv")
    assert out.status == PriceState.PUBLICADO
    row = out.row
    assert (row["codigo_catalogo"], row["confianca_codigo"], row["codigo_atribuido_por"]) == (150070, "alta", BY_PACKAGE)
    assert row["tipo_comparacao"] == "picape_cabine_dupla" and WARN_GENERIC not in row["warnings"]


def test_codigo_que_contradiz_a_descricao_cai_para_o_generico_com_aviso():
    row = published(price(), descricao_especifica="PICK-UP cabine dupla 4x2, potência mínima 120 cv").row
    assert (row["codigo_catalogo"], row["confianca_codigo"], row["codigo_atribuido_por"]) == (150066, "generico", BY_CHECKER)
    assert (row["nome"], row["tipo"]) == ("VEÍCULO PICK-UP", "VEÍCULOS SOBRE RODAS")
    assert row["descricao_base"] == PICKUP.description and WARN_GENERIC in row["warnings"]
    assert row["tipo_comparacao"] == "picape_cabine_dupla"


def test_codigo_generico_da_decisao_tambem_leva_o_aviso():
    row = published(price(), item_code=150066, code_confidence="media").row
    assert (row["codigo_catalogo"], row["confianca_codigo"], row["codigo_atribuido_por"]) == (150066, "generico", BY_PACKAGE)
    assert WARN_GENERIC in row["warnings"]


def test_codigo_de_fora_da_familia_sai_avisado_e_sem_familia_nada_muda():
    row = published(price(), item_code=777).row
    assert row["codigo_catalogo"] == 777 and WARN_UNCHECKED in row["warnings"]
    plain = published(price(), families={}, descricao_especifica="PICK-UP cabine dupla 4x2, 120 cv").row
    assert (plain["codigo_catalogo"], plain["tipo_comparacao"], plain["warnings"]) == (150070, None, [])


def test_marca_da_linha_do_pdf_vai_para_a_coluna_propria():
    link = (*match(), "forte", "igual", "igual", None, "TOYOTA / HILUX")
    assert published(price(), [link]).row["marca"] == "TOYOTA / HILUX"
    assert published(price()).row["marca"] is None


def test_enriquecida_que_inventa_nao_sai():
    kept = published(price(), descricao_especifica="PICK-UP cabine dupla 4x4", enriched_description="Picape cabine dupla 4x4")
    assert kept.row["descricao_enriquecida"] == "Picape cabine dupla 4x4"
    invented = published(price(), descricao_especifica="PICK-UP cabine dupla 4x4", enriched_description="Picape cabine dupla 4x4, diesel, 190 cv")
    assert invented.row["descricao_enriquecida"] == ""


def test_descricao_identica_sai_com_um_codigo_so():
    one, two = price(item=1), price(item=2)
    links = [match(item=1), match(item=2)]
    base = context([one, two], matches=links)
    keys = [keys_of(p, base).base for p in (one, two)]
    assert keys[0] == keys[1]  # mesma descricao, mesma chave: a decisao ja e uma so
    # chaves diferentes (texto do PNCP diferente) com a MESMA especifica e codigos diferentes
    two = price(item=2, descricao="Caminhonete 4x4")
    base = context([one, two], matches=links)
    decisions = [
        decision(keys_of(one, base).base, item_code=150070, code_confidence="media"),
        decision(keys_of(two, base).base, item_code=150066, code_confidence="media", descricao="Caminhonete 4x4"),
    ]
    ctx = context([one, two], decisions, matches=links, families=FAMILIES, catalog_items=ITEMS)
    rows = [o.row for o in decide_all([one, two], ctx)]
    assert [r["descricao_especifica"] for r in rows] == ["PICK-UP cabine dupla 4x4"] * 2
    assert {r["codigo_catalogo"] for r in rows} == {150070}  # o especifico (confianca media) vale antes do generico
    assert all(WARN_GENERIC not in r["warnings"] for r in rows)
