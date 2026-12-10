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
    vest = category_files.code_rules_for(category_files.load()["vestuario_operacional"], 2026)
    roupa = lambda text: code_rules.comparison_type([text], None, vest.types, vest.fallback)  # noqa: E731
    assert roupa("BOTA ESPECIAL PARA COMBATE INCENDIO - COURO") == "coturno_combate_incendio"
    assert roupa("(BRIGADA DE INCÊNDIO) ROUPA TÁTICA: Conjunto De Proteção Contra Incendio, para-aramida") == "roupa_combate_incendio"
    assert roupa("(BRIGADA DE INCÊNDIO) CALÇA E CAMISA OPERACIONAL") == "farda_conjunto"
    assert roupa("Bota tática preta cano alto") == "bota_botina"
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


DRONE = category_files.code_rules_for(category_files.load()["drone_rpas"], 2026)
DRONE_1200 = CatalogItem(482665, 16741, "AERONAVES TELEGUIADAS", "AERONAVES TELEGUIADAS, TIPO: AERONAVE REMOTAMENTE PILOTADA (DRONE) , QUANTIDADE MOTORES: 4 MOTORES , TAMANHO DIAGONAL: 400 MM, PESO MÁXIMO: 1.200 G, VELOCIDADE ASCENSÃO VERTICAL: 8 M/S")
DRONE_180KG = CatalogItem(631114, 16741, "veículos teleguiados", "veículos teleguiados, TIPO: AERONAVE REMOTAMENTE PILOTADA (DRONE) , QUANTIDADE MOTORES: 8 MOTORES , TAMANHO DIAGONAL: 3.895 MM, PESO MÁXIMO: 180 KG")
DRONE_ASA_FIXA = CatalogItem(606253, 16741, "AERONAVES TELEGUIADAS", "AERONAVES TELEGUIADAS, TIPO: AERONAVE REMOTAMENTE PILOTADA (DRONE ASA FIXA) , QUANTIDADE MOTORES: 01 , TAMANHO DIAGONAL: 120 CM, PESO MÁXIMO: 4 KG")
DARDO_45 = CatalogItem(604547, 11255, "PROJÉTIL NÃO LETAL", "PROJÉTIL NÃO LETAL, TIPO: CARTUCHO DE LANÇAMENTO DE DARDOS (MSK 100) , MATERIAL: POLIMERO DE ALTA RESISTÊNCIA , PESO: 51,6 G, ALCANCE: 4,5 M")
GRANADA_MORAL = CatalogItem(304599, 8079, "GRANADA", "GRANADA, MATERIAL CORPO: BORRACHA , TIPO: EFEITO MORAL , FORMATO: CILÍNDRICA , ACIONAMENTO: MANUAL")
PNEUMATICO = CatalogItem(112232, 11255, "PROJÉTIL NÃO LETAL", "PROJÉTIL NÃO LETAL, NOME: PROJETIL PNEUMATICO")
MUNICAO_30_75 = CatalogItem(191310, 16698, "MUNIÇÃO DE CALIBRE ACIMA DE 30 MM ATÉ 75 MM", "MUNIÇÃO DE CALIBRE ACIMA DE 30 MM ATÉ 75 MM, NOME: MUNIÇÃO DE CALIBRE ACIMA DE 30 MM ATÉ 75 MM")


def test_drone_peso_motores_e_asa():
    # fase 8: drone de 250 g com codigo de 1.200 g, 180 kg ou asa fixa
    assert code_rules.check_code("Drone asa rotativa (quadricóptero), peso bruto máximo aeronave de 250g", DRONE_1200, DRONE) == ["peso"]
    assert code_rules.check_code("DRONE (QUADRICOPTERO) PESO BRUTO MAXIMO DE 250G", DRONE_180KG, DRONE) == ["peso", "motores"]
    assert code_rules.check_code("Aeronave remotamente pilotada (drone), categoria leve, peso inferior a 250 g", DRONE_1200, DRONE) == ["peso"]
    assert code_rules.check_code("Kit ARP, bateria padrão de modo a não exceder os 249g de peso de decolagem", DRONE_1200, DRONE) == ["peso"]
    assert code_rules.check_code("Aeronave DJI Matrice 4T, tipo multirotor de quatro hélices", DRONE_ASA_FIXA, DRONE) == ["asa"]
    # peso perto, quem nao diz nada, e o mesmo numero de motores passam
    assert code_rules.check_code("Drone quadricóptero, peso máximo de decolagem 1.050 g", DRONE_1200, DRONE) == []
    assert code_rules.check_code("Drone com câmera 4K e 3 baterias", DRONE_180KG, DRONE) == []
    assert code_rules.check_code("Aeronave dobrável, peso superior a 250g, câmeras duplas", DRONE_1200, DRONE) == []
    assert code_rules.item_claims(DRONE_ASA_FIXA.description, DRONE.names) == {"peso": {4000.0}, "motores": {1}, "asa": {"fixa"}}


def test_nao_letal_alcance_efeito_e_generico_bloqueado():
    assert code_rules.check_code("CARTUCHO DE LANÇAMENTO DE DARDOS ENERGIZADOS 6M – MSK 106", DARDO_45, NAO_LETAL) == ["alcance"]
    assert code_rules.check_code("Cartucho para lançador de dardo de choque; alcance: 4,5 metros", DARDO_45, NAO_LETAL) == []
    assert code_rules.check_code("Espargidor de agente pimenta, spray, alcance de 3 a 5 metros", SPRAY_OC, NAO_LETAL) == []
    assert code_rules.check_code("Espargidor de agente pimenta, spray, alcance: 2m a 3m", SPRAY_OC, NAO_LETAL) == ["alcance"]
    assert code_rules.ATTRIBUTES["alcance"].extract("alcance: 150 m 20 m a 45 comprimento") == {(150.0, 150.0)}
    assert code_rules.ATTRIBUTES["alcance"].extract("alcance: 20m a 50m tempo") == {(20.0, 50.0)}
    assert code_rules.ATTRIBUTES["alcance"].extract("projetil longo alcance lacrimogeneo cal. 37/40mm") == frozenset()
    assert code_rules.ATTRIBUTES["alcance"].extract("alcance efetivo: ate 10 metros") == frozenset()
    assert code_rules.check_code("Granada fumígena colorida azul", GRANADA_MORAL, NAO_LETAL) == ["tipo", "efeito"]
    assert code_rules.check_code("Granada lacrimogênea CS", GRANADA_MORAL, NAO_LETAL)[-1:] == ["efeito"]
    assert code_rules.check_code("Granada outdoor efeito moral GL-304", GRANADA_MORAL, NAO_LETAL) == []
    # o "projetil pneumatico" nao vale como codigo proposto; a municao 37/40 cai no generico
    # da municao de 30 a 75 mm; o calibre 12, sem classe no tipo, no da classe
    family = Family([DARDO_45, PNEUMATICO, MUNICAO_30_75, GRANADA_MORAL], NAO_LETAL)
    choice = family.choose("GL-202 Projétil Cal. 37/40mm de longo alcance com carga lacrimogênea", PNEUMATICO.code)
    assert (choice.how, choice.item.code, choice.kind) == (GENERIC, MUNICAO_30_75.code, "municao_40mm")
    assert family.choose("Cartucho calibre 12 com projétil de borracha", PNEUMATICO.code).item.code == PNEUMATICO.code
    # a compra que cita o codigo nao o salva: medido na fase 8, o comprador cita codigo
    # que contradiz a propria descricao (cabine simples citado, cabine dupla descrita)
    cited = family.choose("GRANADA LUZ E SOM – OUTDOOR CATMAT: 304599 SIADES: 0281544", GRANADA_MORAL.code)
    assert cited.how != KEPT and "efeito" in cited.dropped
    kind = code_rules.comparison_type(["NT-907/CS (Cartucho de Espuma Lacrimogênea - 40/46mm)"], None, NAO_LETAL.types, NAO_LETAL.fallback)
    assert kind == "municao_40mm"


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
