from pncp_collector.attribute_rules import conflicts, values

NAO_LETAL = ("calibre", "agente", "ativo_inerte", "capacidade")


def test_o_que_cada_texto_afirma():
    assert values("calibre", "Projétil de borracha, características adicionais: calibre 12") == {"12"}
    assert values("calibre", "LANÇADOR - CALIBRE 40MM X 46MM") == {"40", "46"}
    assert values("calibre", "Car 37/40 mm com 3 projéteis de borracha (AM-404)") == {"37", "40"}
    assert values("calibre", "Cartucho cal. 12") == {"12"} and values("calibre", "Granada outdoor") == set()
    assert values("agente", "Espargidor de agente lacrimogêneo CS") == {"cs"}
    assert values("agente", "Granada indoor pimenta (OC)") == {"oc"}
    assert values("ativo_inerte", "Cartucho taser 7 inerte (demo)") == {"inerte"}
    # "princípio ativo" e "dívida ativa" nao dizem que o cartucho e ativo
    assert values("ativo_inerte", "princípio ativo: agente lacrimogêneo; certidão da dívida ativa") == set()
    assert values("capacidade", "Spray de pimenta 70 g, frasco de 50ml") == {"70g", "50ml"}
    assert values("lugares", "MINIBUS TETO ALTO COM NO MÍNIMO 15 + 1 LUGARES") == {"16"}
    assert values("lugares", "capacidade mínima para 15 1 lugares, 5 lugares") == set()  # so a forma 15+1


def test_conflito_so_quando_os_dois_lados_afirmam_coisas_sem_nada_em_comum():
    pncp = "Projétil Não Letal Tipo: Projétil De Borracha, Peso: 155G, Características Adicionais: Calibre 37/40 mm"
    assert conflicts(pncp, "Car 12 com projétil de borracha de precisão (AM-403/PRS)", NAO_LETAL) == ["calibre"]
    assert conflicts(pncp, "Cartucho cal. 37/40mm com carga múltipla", NAO_LETAL) == []
    assert conflicts("Granada", "CALIBRE 12 - CARTUCHO JATO DIRETO PIMENTA (OC)", NAO_LETAL) == []  # o PNCP nao afirma nada
    assert conflicts("Spray de pimenta OC 50 g", "Espargidor lacrimogêneo CS 70 g", NAO_LETAL) == ["agente", "capacidade"]
    assert conflicts("Cartucho ativo 7,6 m", "Cartucho inerte de treinamento", NAO_LETAL) == ["ativo_inerte"]
    assert conflicts("Minibus 20+1 lugares", "Minibus teto alto 17+1 lugares", ("lugares",)) == ["lugares"]
    assert conflicts("Minibus 20+1 lugares", "Minibus teto alto 17+1 lugares", ()) == []
