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


def contrato(items=(), supplier=FORD, value=None, n=1, seq=1):
    return Document("contrato", f"contrato-{n}", seq, None, items, supplier, value)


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
    doc = contrato([line(desc="Argolas de acrilico", vu=40.0, qtd=1.0)], value=200.0)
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
    a, b = offer(1, desc="Veiculo sedan cota principal"), offer(2, desc="Veiculo sedan cota reservada")
    status, matches = outcome([a, b], [ata([line(desc="Veiculo sedan", qtd=None)])])
    assert status == {1: (GRUPO, None), 2: (GRUPO, None)}
    assert {m[3] for m in matches} == {"fornecedor+preco+grupo"}


def test_preco_diferente_casa_por_numero_e_descricao_do_mesmo_fornecedor():
    status, matches = outcome([offer(7)], [ata([line(vu=104000.0, n="7")])])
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
    a, b = offer(1, desc="Veiculo sedan cota principal"), offer(2, desc="Veiculo sedan cota reservada")
    docs = [ata([line(desc="Veiculo sedan", qtd=None)]), contrato(value=200000.0, n=2)]
    status, _ = outcome([a, b], docs)
    assert status[1][0] == GRUPO and status[2][0] == GRUPO  # contrato de 200 mil serve aos dois
    docs.append(contrato([line(desc="Veiculo sedan", n="2", qtd=None)], n=3))
    assert outcome([a, b], docs)[0][2][0] == CASADO
