"""Fase 6 do plano: conferidor de atributos do codigo do catalogo, tipo de comparacao e a
trava da descricao enriquecida. Regras puras, sem banco."""

from pncp_collector import categories as category_files
from pncp_collector import code_rules
from pncp_collector.code_rules import GENERIC, KEPT, NONE, UNCHECKED, CatalogItem, Family, Rules

VIATURA = category_files.code_rules_for(category_files.load()["viatura"], 2026)
NAO_LETAL = category_files.code_rules_for(category_files.load()["arma_nao_letal"], 2026)

AUTOMOVEL = CatalogItem(150682, 3142, "AUTOMÓVEL", "NOME: AUTOMÓVEL")
HATCH_65 = CatalogItem(
    601403, 3142, "AUTOMÓVEL", "AUTOMÓVEL, TIPO MOTOR: MÍNIMO 1.0 L, QUANTIDADE PORTAS: 4 , TIPO COMBUSTÍVEL: ÁLCOOL / GASOLINA , POTÊNCIA: MÍNIMA 65 CV, QUANTIDADE PASSAGEIRO: 5 , TIPO CÂMBIO: MANUAL , MODELO: HATCH"
)
PICKUP_120 = CatalogItem(
    463232, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, TIPO MOTOR: FLEX , TIPO DIREÇÃO: HIDRÁULICA , POTÊNCIA MOTOR: 120 CV, CAPACIDADE PASSAGEIRO: 5 , QUANTIDADE PORTAS: 4 , TIPO TRAÇÃO: 4 X 2 , COR: BRANCA"
)
PICKUP = CatalogItem(150066, 14419, "VEÍCULO PICK-UP", "VEÍCULO PICK-UP, NOME: VEÍCULO PICK-UP")
MOTO_2005 = CatalogItem(320118, 16796, "MOTOCICLETA", "MOTOCICLETA, TIPO: CROSS, ANO/MODELO: 2005, POTÊNCIA: 14 CV")
MOTO = CatalogItem(150800, 16796, "MOTOCICLETA", "NOME: MOTOCICLETA")
ONIBUS_60 = CatalogItem(613276, 10218, "ÔNIBUS", "ÔNIBUS, COR: BRANCA , POTÊNCIA: MÍNIMO 175 CV, CAPACIDADE: 60 LUGARES , QUANTIDADE PORTAS: 2")
SPRAY_OC = CatalogItem(458226, 17996, "ESPARGIDOR DEFENSIVO", "ESPARGIDOR DEFENSIVO, TIPO: SPRAY , PRINCÍPIO ATIVO: AGENTE PIMENTA , ALCANCE: 5,0 A 6,0 M")
ITEMS = [AUTOMOVEL, HATCH_65, PICKUP_120, PICKUP, MOTO_2005, MOTO, ONIBUS_60]


def test_campos_do_item_do_catalogo():
    fields = code_rules.item_fields(HATCH_65.description)
    assert fields["tipo motor"] == "minimo 1.0 l" and fields["potencia"] == "minima 65 cv" and fields["modelo"] == "hatch"
    assert code_rules.is_generic("NOME: AUTOMÓVEL") and code_rules.is_generic("VEÍCULO PICK-UP, NOME: VEÍCULO PICK-UP", "VEÍCULO PICK-UP")
    assert not code_rules.is_generic(HATCH_65.description, "AUTOMÓVEL")
    assert code_rules.item_minimums(HATCH_65.description) == {"potencia"}
    assert code_rules.fixed_old_year(MOTO_2005.description, 2023) == 2005
    assert code_rules.fixed_old_year("AUTOMÓVEL, ANO/MODELO: CORRENTE / 0 (ZERO) KM", 2023) is None


def test_potencia_fixa_contradiz_e_potencia_minima_so_quando_a_descricao_fica_abaixo():
    assert code_rules.check_code("Pick-up cabine dupla, potência mínima 140 cv, 4 portas", PICKUP_120, VIATURA) == ["potencia"]
    assert code_rules.check_code("Pick-up cabine dupla, potência de 122 cv", PICKUP_120, VIATURA) == []
    # "minima 65 cv" no catalogo: um carro de 75 cv atende; um de 55 nao
    assert code_rules.check_code("Veículo tipo hatch, motorização mínima de 75 cv, câmbio manual", HATCH_65, VIATURA) == []
    assert code_rules.check_code("Veículo tipo hatch, potência de 55 cv", HATCH_65, VIATURA) == ["potencia"]
    # quem nao diz nada sobre o atributo nunca contradiz
    assert code_rules.check_code("Veículo tipo hatch, zero km, cor branca", HATCH_65, VIATURA) == []


def test_cambio_combustivel_lugares_tracao_e_tipo():
    assert code_rules.check_code("Veículo hatch, transmissão automática CVT", HATCH_65, VIATURA) == ["cambio"]
    assert code_rules.check_code("Veículo hatch, câmbio manual ou automático", HATCH_65, VIATURA) == []
    assert code_rules.check_code("Veículo hatch, motor diesel", HATCH_65, VIATURA) == ["combustivel"]
    assert code_rules.check_code("Veículo hatch flex", HATCH_65, VIATURA) == []
    assert code_rules.check_code("Veículo hatch híbrido plug-in (PHEV), gasolina", HATCH_65, VIATURA) == ["propulsao"]
    assert code_rules.check_code("Ônibus com capacidade máxima para 89 passageiros", ONIBUS_60, VIATURA) == ["lugares"]
    assert code_rules.check_code("Ônibus de 59 lugares mais motorista", ONIBUS_60, VIATURA) == []
    assert code_rules.check_code("Caminhonete cabine dupla tração 4x4", PICKUP_120, VIATURA) == ["tracao"]
    assert code_rules.check_code("Veículo tipo SUV, flex", HATCH_65, VIATURA) == ["tipo"]
    assert code_rules.check_code("Veículo de passeio tipo hatch ou sedã", HATCH_65, VIATURA) == []
    assert code_rules.check_code("Motocicleta zero km 160 cc", MOTO_2005, VIATURA) == ["ano"]


def test_tipo_de_comparacao():
    kind = lambda text, class_code=None: code_rules.comparison_type([text], class_code, VIATURA.types, VIATURA.fallback)  # noqa: E731
    assert kind("VEÍCULO TIPO CAMINHONETE (PICK-UP), CARROCERIA COM CABINE DUPLA, CAÇAMBA DE 1000 L") == "picape_cabine_dupla"
    assert kind("Caminhão toco com caçamba basculante de 6 m3") == "caminhao_basculante"
    assert kind("Motocicleta 150 cc, partida elétrica") == "moto_ate_160cc"
    assert kind("Motocicleta 300 cc") == "moto_161_a_400cc"
    assert kind("Motocicleta zero km") == "moto"
    assert kind("Veículo automotor minibus teto alto 15+1 lugares") == "van_passageiros"
    assert kind("Micro-ônibus rodoviário 29 lugares") == "micro_onibus"
    assert kind("Ambulância tipo furgão, simples remoção") == "ambulancia"
    assert kind("Veículo utilitário fechado tipo caminhonete versão SUV") == "suv"
    assert kind("Veículo zero km", 14411) == "van_passageiros"  # o texto nao diz: vale a classe do codigo
    assert kind("Veículo zero km") == "veiculo_outro"
    assert code_rules.types_agree("picape", "picape_cabine_dupla", VIATURA.types)
    assert not code_rules.types_agree("picape_cabine_simples", "picape_cabine_dupla", VIATURA.types)
    assert not code_rules.types_agree("sedan", "picape", VIATURA.types)
    nao_letal = lambda text: code_rules.comparison_type([text], None, NAO_LETAL.types, NAO_LETAL.fallback)  # noqa: E731
    assert nao_letal("ESPARGIDOR QUÍMICO GEL MAX - AGENTE PIMENTA (OC)") == "espargidor_gel_espuma"
    assert nao_letal("Granada lacrimogênea tríplice CS") == "granada_lacrimogenea"
    assert nao_letal("Cartucho calibre 12 com projétil de borracha") == "municao_calibre_12"


def test_codigo_que_contradiz_cai_para_o_generico_do_tipo():
    family = Family(ITEMS, VIATURA)
    kept = family.choose("Pick-up cabine dupla flex, 120 cv, 4x2", PICKUP_120.code)
    assert (kept.how, kept.item.code, kept.kind) == (KEPT, PICKUP_120.code, "picape_cabine_dupla")
    dropped = family.choose("Pick-up cabine dupla diesel 4x4, 190 cv", PICKUP_120.code)
    assert (dropped.how, dropped.item.code) == (GENERIC, PICKUP.code)
    assert set(dropped.dropped) == {"potencia", "combustivel", "tracao"}
    # o generico e o do TIPO da descricao, nao o da classe do codigo errado
    other = family.choose("Veículo tipo sedan, flex, 5 lugares", PICKUP_120.code)
    assert (other.how, other.item.code, other.kind) == (GENERIC, AUTOMOVEL.code, "sedan")
    # codigo bloqueado no arquivo da categoria
    blocked = family.choose("Motocicleta 2005 cross 14 cv", MOTO_2005.code)
    assert (blocked.how, blocked.item.code, blocked.dropped) == (GENERIC, MOTO.code, ("bloqueado",))
    # sem codigo proposto: o generico do tipo; codigo de fora da familia: nao ha o que conferir
    assert family.choose("Motocicleta 150 cc").item.code == MOTO.code
    assert family.choose("Ambulância furgão").how == NONE  # a familia de teste nao tem classe de ambulancia
    assert family.choose("Motocicleta 150 cc", 999999).how == UNCHECKED


def test_nao_letal_agente_e_forma():
    assert code_rules.check_code("ESPARGIDOR QUÍMICO GEL MAX - AGENTE PIMENTA (OC)", SPRAY_OC, NAO_LETAL) == ["forma"]
    assert code_rules.check_code("Espargidor spray de agente lacrimogêneo CS", SPRAY_OC, NAO_LETAL) == ["agente"]
    assert code_rules.check_code("Espargidor de agente pimenta, spray, 50 g", SPRAY_OC, NAO_LETAL) == []


def test_trava_da_enriquecida():
    source = ["RENAULT DUSTER INTENSE MT 1.6 2025/2026", "Veículo utilitário"]
    assert code_rules.invented(source, "Utilitário esportivo (SUV), motor 1.6, ano/modelo 2025/2026", VIATURA) == ["tipo"]
    assert code_rules.invented(source, "Veículo utilitário, motor 1.6, 2025/2026", VIATURA) == []
    assert code_rules.invented(source, "Veículo utilitário, motor 1.6, 110 cv, câmbio manual", VIATURA) == ["numero:110", "cambio"]
    spec = ["Caminhão tração 4×2, PBT 16.000 kg, cinco marchas", None]
    assert code_rules.invented(spec, "Caminhão 4x2 com PBT de 16000 kg e 5 marchas", VIATURA) == []


def test_arquivo_de_categoria_recusa_atributo_e_tipo_invalidos(tmp_path):
    import shutil

    import pytest

    folder = tmp_path / "categories"
    shutil.copytree(category_files.default_dir(), folder)
    path = folder / "camera_corporal.toml"
    path.write_text(path.read_text(encoding="utf-8") + '\n[[comparison_types]]\nname = "x"\n', encoding="utf-8")
    with pytest.raises(category_files.CategoryError, match="pattern"):
        category_files.load(folder)


def test_regras_vazias_nao_conferem_nada():
    family = Family([], Rules())
    assert family.choose("qualquer coisa", 123).how == UNCHECKED
    assert family.choose("qualquer coisa").how == NONE


def test_subdivisao_do_tipo_vale_so_para_comparar_preco():
    refine = lambda kind, *texts: code_rules.refined(kind, texts, VIATURA.types)  # noqa: E731
    assert refine("picape_cabine_dupla", "Pick-up cabine dupla 4x4, motor diesel") == "picape_cabine_dupla_diesel"
    assert refine("picape_cabine_dupla", "Pick-up cabine dupla, bicombustível") == "picape_cabine_dupla_flex"
    assert refine("picape_cabine_dupla", "Pick-up cabine dupla", "Caminhonete a diesel") == "picape_cabine_dupla_diesel"  # o PNCP diz
    assert refine("picape_cabine_dupla", "Pick-up cabine dupla") == "picape_cabine_dupla"
    assert refine("van_passageiros", "Van teto alto 15+1 lugares") == "van_passageiros_ate_16_lugares"
    assert refine("van_passageiros", "Minibus 20 passageiros mais motorista") == "van_passageiros_acima_16_lugares"
    assert refine("sedan", "Sedan diesel") == "sedan" and refine(None, "x") is None
    # o conferidor compara o tipo SEM a subdivisao: codigo de picape sem combustivel serve a picape diesel
    assert code_rules.check_code("Pick-up cabine dupla diesel 4x4", PICKUP, VIATURA) == []
