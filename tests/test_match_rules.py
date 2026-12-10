from pncp_collector.match_rules import (
    CASADO,
    FRACO,
    GRUPO,
    NO_DOCUMENT,
    NO_FILE,
    NO_PRICE,
    PENDENTE,
    SUPPLIER_ABSENT,
    Document,
    Offer,
    close,
    item_number,
    match_compra,
    same_supplier,
    similarity,
)

COMPRA = "00394429000100-1-000001/2025"
FORD = "11111111000191"
FIAT = "22222222000191"


def offer(n, supplier=FORD, qty=2.0, unit=100000.0, desc="Veiculo pick-up cabine dupla", seq=1):
    return Offer(COMPRA, n, seq, supplier, qty, unit, qty * unit, desc)


def ata(items, supplier=FORD, n=1):
    return Document("ata", f"ata-{n}", 1, supplier, items)


def contrato(items=(), supplier=FORD, value=None, n=1, seq=1, subject=None):
    return Document("contrato", f"contrato-{n}", seq, None, items, supplier, value, None, subject)


def line(desc="Veiculo pick-up cabine dupla", vu=100000.0, qtd=2.0, n=None, **extra):
    return {"n": n, "desc": desc, "vu": vu, "qtd": qtd, "vt": None, "forn": None, "lote": None} | extra


def outcome(offers, documents):
    result = match_compra(offers, documents)
    return (
        {s.offer[1]: (s.status, s.reason) for s in result.statuses},
        [(m.offer[1], m.document[1], m.extracted_index, m.method) for m in result.matches],
    )


def test_comparacoes_basicas():
    assert same_supplier("11.111.111/0001-91", FORD)
    assert same_supplier(FORD, "11111111000272")  # filial da mesma raiz
    assert not same_supplier(FORD, FIAT) and not same_supplier(None, FORD)
    assert close(100.0, 100.4) and not close(100.0, 101.0) and not close(None, 5.0)
    assert close(0.1234, 0.12)  # 4 casas no PNCP, 2 no documento
    assert [item_number(v) for v in ("1", "007", "Item 3", "1.2", "A", None)] == [1, 7, 3, None, None, None]
    assert similarity("Veículo PICK-UP cabine dupla", "veiculo pick up cabine dupla 4x4") == 1.0
    assert similarity("granada", "colete") == 0.0


def test_fornecedor_e_preco_com_candidato_unico():
    status, matches = outcome(
        [offer(1), offer(2, unit=250000.0, desc="Ambulancia")],
        [ata([line(desc="Ford Ranger XL", vu=100000.0), line(desc="Outro item", vu=77.0)])],
    )
    assert matches == [(1, "ata-1", 0, "fornecedor+preco+quantidade")]
    assert status == {1: (CASADO, None), 2: (PENDENTE, NO_PRICE)}


def test_fornecedor_outro_com_numero_preco_e_mais_um_sinal():
    """Fase 8: linha de mesmo numero e mesmo preco com outro fornecedor. Ata com os
    fornecedores trocados entre as linhas (+troca) e contrato com outra empresa e o mesmo
    produto (+descricao) casam; sem mais um sinal, nada."""
    autos = [offer(1, desc="Automovel"), offer(2, supplier=FIAT, unit=200000.0, desc="Veiculo transporte pessoal")]
    trocada = ata([line(desc="Sedan executivo zero km", n="1", forn=FIAT), line(desc="Furgao de carga", vu=200000.0, n="2", forn=FORD)], supplier=None)
    status, matches = outcome(autos, [trocada])
    assert matches == [(1, "ata-1", 0, "fornecedor_outro+preco+numero+troca"), (2, "ata-1", 1, "fornecedor_outro+preco+numero+troca")]
    assert status == {1: (CASADO, None), 2: (CASADO, None)}
    outra = contrato([line(desc="Veiculo pick-up cabine dupla 4x4 diesel", n="1")], supplier=FIAT)
    status, matches = outcome([offer(1)], [outra])
    assert matches == [(1, "contrato-1", 0, "fornecedor_outro+preco+numero+descricao")] and status[1][0] == CASADO
    status, matches = outcome([offer(1)], [contrato([line(desc="Furgao de carga", n="1")], supplier=FIAT)])
    assert all(m[3] != "fornecedor_outro+preco+numero+descricao" for m in matches) and status[1][0] != CASADO
    # numero diferente ou preco diferente: nada
    status, matches = outcome([offer(1)], [contrato([line(desc="Veiculo pick-up cabine dupla", n="2")], supplier=FIAT)])
    assert status[1][0] != CASADO


def test_fornecedor_e_preco_sem_outro_sinal_fica_fraco():
    # O documento lista tambem itens que nao sao de interesse: a linha de mesmo preco
    # pode ser de outro item (caso real: espargidor a R$ 40 ligado a argolas de acrilico).
    spray = offer(168, qty=5.0, unit=40.0, desc="Espargidor defensivo")
    argolas = line(desc="Argolas de acrilico transparente", vu=40.0, qtd=1.0, n="6")
    status, matches = outcome([spray], [ata([argolas])])
    assert matches == [(168, "ata-1", 0, "fornecedor+preco:sem_sinal")] and status == {168: (FRACO, None)}
    # cada sinal, sozinho, confirma: numero, descricao, quantidade maior que 1, compra de um item so
    for changed, suffix in (({"n": "168"}, "numero"), ({"desc": "Espargidor de pimenta"}, "descricao"), ({"qtd": 5.0}, "quantidade")):
        assert outcome([spray], [ata([argolas | changed])])[1] == [(168, "ata-1", 0, f"fornecedor+preco+{suffix}")]
    result = match_compra([spray], [ata([argolas])], total_items=1)
    assert [(m.method, m.kind) for m in result.matches] == [("fornecedor+preco+item_unico", "unico")]
    # quantidade 1 = 1 nao confirma, e o desempate por quantidade entre itens de interesse tambem nao basta
    one = offer(168, qty=1.0, unit=40.0, desc="Espargidor defensivo")
    assert outcome([one], [ata([argolas])])[0] == {168: (FRACO, None)}


def test_contrato_com_linha_sem_sinal_ainda_casa_pela_capa():
    spray = offer(168, qty=5.0, unit=40.0, desc="Espargidor defensivo")
    doc = contrato([line(desc="Argolas de acrilico", vu=40.0, qtd=1.0)], value=200.0, subject="Aquisicao de espargidores")
    assert outcome([spray], [doc])[1] == [(168, "contrato-1", None, "contrato:soma")]
    doc = contrato([line(desc="Argolas de acrilico", vu=40.0, qtd=1.0)], value=777.0)
    assert outcome([spray], [doc]) == ({168: (FRACO, None)}, [(168, "contrato-1", 0, "fornecedor+preco:sem_sinal")])


def test_empate_de_preco_desempata_por_numero_quantidade_e_descricao():
    a = offer(1, qty=2.0, desc="Seguro veiculo placa ABC-1111")
    b = offer(2, qty=5.0, desc="Seguro veiculo placa XYZ-9999")
    by_number = outcome([a, b], [ata([line(n="02")])])[1]
    by_quantity = outcome([a, b], [ata([line(qtd=5.0)])])[1]
    by_text = outcome([a, b], [ata([line(desc="Seguro do veiculo, placa XYZ 9999", qtd=None)])])[1]
    assert [m[0] for m in by_number] == [m[0] for m in by_quantity] == [m[0] for m in by_text] == [2]
    assert [m[3].rsplit("+", 1)[1] for m in (by_number[0], by_quantity[0], by_text[0])] == [
        "numero",
        "quantidade",
        "descricao",
    ]


def test_empate_real_vira_grupo():
    a, b = offer(1, desc="Veiculo sedan"), offer(2, desc="Ambulancia furgao")
    status, matches = outcome([a, b], [ata([line(desc="Conforme termo de referencia", qtd=None)])])
    assert status == {1: (GRUPO, None), 2: (GRUPO, None)}
    assert {m[3] for m in matches} == {"fornecedor+preco+grupo"}


def test_preco_diferente_casa_por_numero_e_descricao_do_mesmo_fornecedor():
    # fase 5 do plano: "fornecedor+numero" aceitava qualquer diferenca de preco. Agora o
    # preco da linha tem de ser o do item ou ter explicacao; senao a ligacao fica fraca.
    status, matches = outcome([offer(7)], [ata([line(vu=104000.0, n="7")])])
    assert matches == [(7, "ata-1", 0, "fornecedor+numero")] and status[7][0] == FRACO
    for explained in (line(vu=None, n="7"), line(vu=50000.0, qtd=2.0, vt=100000.0, n="7"), line(vu=8333.33, qtd=1.0, n="7")):
        status, matches = outcome([offer(7, qty=1.0)], [ata([explained])])
        assert matches == [(7, "ata-1", 0, "fornecedor+numero")] and status[7][0] == CASADO
    assert outcome([offer(7)], [ata([line(desc="Granada", vu=104000.0, n="7")])])[1] == []


def test_documento_sem_fornecedor_nao_casa_so_por_preco():
    docs = [ata([line(desc="Granada de efeito moral")], supplier=None)]
    assert outcome([offer(1)], docs)[0] == {1: (PENDENTE, SUPPLIER_ABSENT)}
    docs = [ata([line(desc="Pick-up cabine dupla 4x4")], supplier=None)]
    assert outcome([offer(1)], docs)[1] == [(1, "ata-1", 0, "preco+descricao")]


def test_fornecedor_de_outro_documento_nao_casa():
    status, matches = outcome([offer(1)], [ata([line()], supplier=FIAT)])
    assert matches == [] and status == {1: (PENDENTE, SUPPLIER_ABSENT)}
    assert outcome([offer(1)], [])[0] == {1: (PENDENTE, NO_DOCUMENT)}


def test_item_julgado_por_lote_casa_pela_soma_das_linhas():
    lot = offer(3, qty=1.0, unit=1500.0, desc="Lote 3 - pecas para onibus")
    lines = [
        line(desc="Filtro de ar", vu=10.0, qtd=50.0, vt=500.0, lote="3"),
        line(desc="Filtro de oleo", vu=20.0, qtd=50.0, vt=1000.0, lote="3"),
    ]
    assert outcome([lot], [ata(lines)])[1] == [(3, "ata-1", None, "fornecedor+lote")]


def test_lote_pelo_numero_com_ponto_e_lote_de_uma_linha_fica_ligado_a_ela():
    # fase 8, F088: "GRUPO 02", 1 LOTE de R$ 240.000; a ata traz "2.1", 10 x R$ 24.000
    from pncp_collector.match_rules import lot_number

    assert lot_number({"n": "2.1"}) == 2 and lot_number({"n": "2"}) is None and lot_number({"lote": "3", "n": "7"}) == 3
    lot = offer(2, qty=1.0, unit=240000.0, desc="GRUPO 02 - AMPLA CONCORRENCIA")
    # a ata nao diz o fornecedor na capa; as linhas dizem
    lines = [line(desc="Veiculo", vu=24000.0, qtd=10.0, vt=240000.0, n="2.1", forn=FORD),
             line(desc="Outro", vu=24934.0, qtd=3.0, vt=74802.0, n="3.1", forn=FORD)]
    found = match_compra([lot], [ata(lines, supplier=None)]).matches
    assert [(m.offer[1], m.extracted_index, m.method, m.price_check) for m in found] == [
        (2, 0, "fornecedor+lote", "total_como_unitario")
    ]


def test_contrato_sem_itens_casa_pelo_valor_global_da_capa():
    a, b = offer(1), offer(2, qty=3.0, unit=70000.0, desc="Motocicleta")  # totais 200 mil e 210 mil
    assert outcome([a, b], [contrato(value=410000.0)])[1] == [
        (1, "contrato-1", None, "contrato:soma"),
        (2, "contrato-1", None, "contrato:soma"),
    ]
    assert outcome([a, b], [contrato(value=210000.0)])[1] == [(2, "contrato-1", None, "contrato:total_item")]
    assert outcome([a, b], [contrato(value=100000.0)])[1] == [(1, "contrato-1", None, "contrato:parcial")]


def test_contrato_em_que_so_o_fornecedor_bate_fica_fraco():
    status, matches = outcome([offer(1)], [contrato(value=12345.67, seq=NO_FILE)])
    assert matches == [(1, "contrato-1", None, "contrato:fornecedor")] and status == {1: (FRACO, None)}
    assert outcome([offer(1)], [contrato(value=200000.0, supplier=FIAT, seq=NO_FILE)])[0] == {
        1: (PENDENTE, NO_DOCUMENT)
    }


def test_contrato_com_lista_que_nao_casa_cai_na_capa():
    doc = contrato([line(desc="Empenho de despesa", vu=None, qtd=None)], value=200000.0)
    assert outcome([offer(1)], [doc])[1] == [(1, "contrato-1", None, "contrato:soma")]


def test_ligacao_unica_em_um_documento_prevalece_sobre_grupo_em_outro():
    a, b = offer(1, desc="Veiculo sedan"), offer(2, desc="Ambulancia furgao")
    docs = [ata([line(desc="Conforme termo de referencia", qtd=None)]), contrato(value=200000.0, n=2)]
    status, _ = outcome([a, b], docs)
    assert status[1][0] == GRUPO and status[2][0] == GRUPO  # contrato de 200 mil serve aos dois
    docs.append(contrato([line(desc="Veiculo sedan", n="2", qtd=None)], n=3))
    assert outcome([a, b], docs)[0][2][0] == CASADO


# --- fase 5 do plano: conferencia de preco, confianca e motivos da ligacao fraca -------


def graded(offers, documents, must_agree=None):
    result = match_compra(offers, documents, must_agree=must_agree)
    return [(m.method, m.kind, m.confidence, m.price_check, m.quantity_check, m.weak_reason) for m in result.matches]


def test_toda_ligacao_sai_com_conferencia_de_preco_e_confianca():
    from pncp_collector.match_rules import FORTE, MEDIA

    strong = graded([offer(1)], [ata([line(n="1")])])
    assert strong == [("fornecedor+preco+numero", "unico", FORTE, "igual", "igual", None)]
    # quantidade diferente com preco igual rebaixa a confianca (documento parcial ou vizinho)
    assert graded([offer(1)], [ata([line(n="1", qtd=7.0)])])[0][2:5] == (MEDIA, "igual", "diferente")
    # sinal mais fraco que numero ou descricao: media
    alone = graded([offer(1, desc="Ambulancia")], [ata([line(desc="Ford Ranger XL")])])
    assert alone == [("fornecedor+preco+quantidade", "unico", MEDIA, "igual", "igual", None)]
    # o total lancado como unitario no PNCP: a ligacao vale, e o unitario certo e o do PDF
    total = match_compra([offer(4, qty=1.0, unit=300000.0)], [ata([line(n="4", vu=100000.0, qtd=3.0, vt=300000.0)])]).matches[0]
    assert (total.price_check, total.pdf_unit, total.kind) == ("total_como_unitario", 100000.0, "unico")


def test_linha_de_outro_preco_ou_de_outro_atributo_fica_fraca_com_motivo():
    from pncp_collector.match_rules import MEDIA, WHY_ATTRIBUTE, WHY_NO_SUPPLIER, WHY_PRICE

    assert graded([offer(7)], [ata([line(vu=104000.0, n="7")])])[0][1:] == ("fraco", "fraca", "diverge", "igual", WHY_PRICE)
    # fase 8: com fornecedor, numero e preco estimado para desempatar, a virgula deslocada
    # nao derruba (media); sem estimado, continua fraca
    estimated = Offer(COMPRA, 7, 1, FORD, 2.0, 100000.0, 200000.0, "Veiculo pick-up cabine dupla", estimated=110000.0)
    assert graded([estimated], [ata([line(vu=1000.0, n="7")])])[0] == ("fornecedor+numero", "unico", MEDIA, "virgula_deslocada", "igual", None)
    assert graded([offer(7)], [ata([line(vu=1000.0, n="7")])])[0][3:] == ("virgula_deslocada", "igual", WHY_PRICE)
    # micro-onibus de 20+1 lugares contra linha de 17+1: numero e preco batem, e outro item
    bus = offer(3, desc="Minibus teto alto 20+1 lugares")
    other = ata([line(desc="Minibus teto alto 17+1 lugares", n="3")])
    assert graded([bus], [other], {None: ("lugares",)})[0][1] == "unico"  # sem categoria, a regra nao vale
    bus = Offer(COMPRA, 3, 1, FORD, 2.0, 100000.0, 200000.0, "Minibus teto alto 20+1 lugares", "viatura")
    assert graded([bus], [other], {"viatura": ("lugares",)})[0][1:] == ("fraco", "fraca", "igual", "igual", WHY_ATTRIBUTE)
    # documento sem fornecedor: numero e preco iguais nao bastam sem a descricao
    grenade = offer(5, desc="Granada")
    no_supplier = ata([line(desc="Calibre 12 - cartucho jato direto", n="5")], supplier=None)
    assert graded([grenade], [no_supplier])[0] == ("preco+numero", "fraco", "fraca", "igual", "igual", WHY_NO_SUPPLIER)
    assert graded([grenade], [ata([line(desc="Granada de efeito moral", n="5")], supplier=None)])[0][1] == "unico"


def test_contrato_pela_capa_so_vale_se_o_documento_descreve_o_item():
    from pncp_collector.match_rules import WHY_OBJECT, describes

    van = offer(1, qty=1.0, unit=290000.0, desc="Veiculo van")
    generic = contrato(value=290000.0, subject="Aquisicao de veiculos novos zero quilometro")
    assert graded([van], [generic]) == [("contrato:soma", "fraco", "fraca", "sem_preco_no_pdf", "sem_quantidade", WHY_OBJECT)]
    assert match_compra([van], [generic]).statuses[0].status == FRACO
    specific = contrato(value=290000.0, subject="Aquisicao de 3 vans para a Secretaria de Saude")
    assert graded([van], [specific])[0][:4] == ("contrato:soma", "unico", "media", "sem_preco_no_pdf")
    # tambem vale a lista: uma linha do documento parecida com o item
    listed = contrato([line(desc="Veiculo tipo van 16 lugares", vu=None, qtd=None)], value=290000.0, subject="Fornecimento de veiculo")
    assert describes(listed, van) and not describes(generic, van)


def test_itens_gemeos_dividem_a_linha_e_itens_diferentes_nao():
    # cota principal e cota reservada do mesmo sedan: mesmo fornecedor, mesmo preco, mesma
    # descricao. O documento traz uma linha so, com a quantidade somada: e dos dois.
    a, b = offer(1, desc="Veiculo sedan cota principal"), offer(2, desc="Veiculo sedan cota reservada")
    result = match_compra([a, b], [ata([line(desc="Veiculo sedan", qtd=4.0)])])
    assert [(m.offer[1], m.extracted_index, m.method, m.kind, m.confidence) for m in result.matches] == [
        (1, 0, "fornecedor+preco+gemeos", "unico", "media"),
        (2, 0, "fornecedor+preco+gemeos", "unico", "media"),
    ]
    assert {s.status for s in result.statuses} == {CASADO}
    # mesmo preco, produtos diferentes: a linha nao e dos dois, e o empate continua
    c = offer(3, desc="Ambulancia furgao")
    assert {s.status for s in match_compra([a, c], [ata([line(desc="Conforme termo de referencia")])]).statuses} == {GRUPO}


def test_uma_linha_so_e_a_ligacao_unica_de_um_item_salvo_gemeos():
    from pncp_collector.match_rules import WHY_LINE_TAKEN, Match, one_line_one_item, twins

    doc = ("ata", "ata-1", 1)
    sedan, twin, van = offer(1, desc="Veiculo sedan 1.0 flex"), offer(2, desc="Veiculo sedan 1.0 flex"), offer(3, desc="Veiculo van 16 lugares")
    offers = {o.key: o for o in (sedan, twin, van)}
    assert twins(sedan, twin) and not twins(sedan, van) and not twins(sedan, offer(4, supplier=FIAT, desc="Veiculo sedan 1.0 flex"))
    first = Match(sedan.key, doc, 0, "modelo:alta+descricao", price_check="igual")
    second = Match(van.key, doc, 0, "modelo:alta+preco", price_check="igual")
    third = Match(twin.key, doc, 0, "modelo:alta+descricao", price_check="igual")
    # entra primeiro a de melhor base (a do preco); o item diferente que disputa a linha perde
    kept = one_line_one_item([first, second], {}, offers)
    assert [(m.offer[1], m.kind, m.weak_reason) for m in kept] == [(1, "fraco", WHY_LINE_TAKEN), (3, "unico", None)]
    # gemeos dividem a linha
    assert [m.kind for m in one_line_one_item([first, third], {}, offers)] == ["unico", "unico"]
    # linha que as regras ja deram a outro item
    assert [m.kind for m in one_line_one_item([first, third], {(doc, 0): {van.key}}, offers)] == ["fraco", "fraco"]
    assert [m.kind for m in one_line_one_item([third], {(doc, 0): {sedan.key}}, offers)] == ["unico"]


def test_fornecedor_lido_da_ata_que_nao_e_de_nenhum_preco_nao_e_levado_em_conta():
    # releitura de 2026-12-08: o "fornecedor da ata" veio com o CNPJ do orgao. A linha de
    # mesmo numero, preco e produto continua casando, pela regra do documento sem fornecedor
    wrong = ata([line(n="1")], supplier="88185020000125")
    result = match_compra([offer(1)], [wrong])
    assert [(m.method, m.kind) for m in result.matches] == [("preco+numero", "unico")]
    # e continua exigindo o produto: numero e preco sozinhos nao bastam
    other = ata([line(desc="Cartucho calibre 12", n="1")], supplier="88185020000125")
    assert match_compra([offer(1, desc="Granada")], [other]).matches == []
    # nem a descricao sozinha, sem o numero do item (a ata do cadastro de reserva repete o texto)
    assert match_compra([offer(1)], [ata([line()], supplier="88185020000125")]).matches == []
    # fornecedor da ata que e de outro preco da compra continua valendo: a linha e dele
    both = [offer(1), offer(2, supplier=FIAT, unit=5.0, desc="Ambulancia")]
    assert match_compra(both, [ata([line(n="1")], supplier=FIAT)]).matches == []
