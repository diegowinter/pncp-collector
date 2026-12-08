from pncp_collector.price_rules import (
    DIVERGE,
    IGUAL,
    MENSAL_X_N,
    Q_DIFERENTE,
    Q_IGUAL,
    Q_SEM,
    SEM_PRECO_NO_PDF,
    TOTAL_COMO_UNITARIO,
    VIRGULA_DESLOCADA,
    check_price,
)


def line(vu=None, qtd=None, vt=None, un="UN"):
    return {"vu": vu, "qtd": qtd, "vt": vt, "un": un}


def check(unit, quantity, row, **extra):
    return check_price(unit, quantity, unit * quantity if unit and quantity else None, row, **extra)


def test_preco_igual_pelo_unitario_ou_pelo_total_dividido():
    assert check(100000.0, 2.0, line(vu=100000.0, qtd=2.0, vt=200000.0)).check == IGUAL
    assert check(0.1234, 10.0, line(vu=0.12)).check == IGUAL  # 4 casas no PNCP, 2 no PDF
    # o unitario do PDF esta errado (digito a mais), mas total / quantidade da o do PNCP
    fixed = check(384000.0, 1.0, line(vu=1384000.0, qtd=1.0, vt=384000.0))
    assert (fixed.check, fixed.pdf_unit) == (IGUAL, 384000.0)
    # o PDF pos o total na coluna do unitario: mesma quantidade e total igual
    assert check(100000.0, 3.0, line(vu=300000.0, qtd=3.0, vt=300000.0)).check == IGUAL


def test_quantidade_e_conferida_a_parte():
    assert check(10.0, 5.0, line(vu=10.0, qtd=5.0)).quantity == Q_IGUAL
    assert check(10.0, 5.0, line(vu=10.0, qtd=2.0)).quantity == Q_DIFERENTE
    assert check(10.0, 5.0, line(vu=10.0)).quantity == Q_SEM


def test_total_lancado_como_unitario_no_pncp():
    # caso real: caminhao a R$ 11,49 milhoes, que e o total de 19 unidades
    found = check(11489500.0, 1.0, line(vu=604710.52, qtd=19.0, vt=11489500.0))
    assert (found.check, found.pdf_unit, found.quantity) == (TOTAL_COMO_UNITARIO, 604710.52, Q_DIFERENTE)
    assert check(64190.5, 1.0, line(qtd=5.0, vt=64190.5)).pdf_unit == 12838.1  # sem unitario no PDF: total / quantidade


def test_mesma_quantidade_dos_dois_lados_so_o_estimado_desempata():
    # ata que dividiu o unitario pela quantidade: 97.930 / 90 = 1.088. O PNCP esta certo.
    row = line(vu=1088.11, qtd=90.0, vt=97930.0)
    assert check(97930.0, 90.0, row, estimated=98862.96).check == IGUAL
    # estimado perto do unitario do PDF: o PNCP e que traz o total
    assert check(97930.0, 90.0, row, estimated=1100.0).check == TOTAL_COMO_UNITARIO
    assert check(97930.0, 90.0, row).check == DIVERGE  # sem estimado nao se afirma nada


def test_valor_mensal_vezes_n_e_locacao():
    # a propria linha mostra: 3.000 por mes, total 36.000, quantidade 1
    found = check(36000.0, 1.0, line(vu=3000.0, qtd=1.0, vt=36000.0))
    assert (found.check, found.months, found.pdf_unit) == (MENSAL_X_N, 12, 3000.0)
    assert check(778992.0, 1.0, line(vu=32458.0, qtd=1.0, vt=778992.0, un="MES")).months == 24
    # o PNCP traz o total / 12 de uma linha medida em meses: continua sendo locacao
    assert check(16449.0, 12.0, line(vu=3289.8, qtd=12.0, vt=197388.0, un="Meses")).check == MENSAL_X_N
    # so a razao entre os dois precos, sem mais nada na linha
    assert check(36000.0, 1.0, line(vu=3000.0)).check == MENSAL_X_N
    assert check(27999.0, 1.0, line(vu=1166.63, qtd=24.0, vt=27999.0, un="mês")).check == MENSAL_X_N
    # 12 unidades compradas de verdade nao sao 12 meses
    assert check(1200000.0, 1.0, line(vu=100000.0, qtd=12.0, vt=1200000.0)).check == TOTAL_COMO_UNITARIO


def test_virgula_deslocada_e_preco_que_diverge():
    assert check(22500.0, 1.0, line(vu=225.0, qtd=1.0)).check == VIRGULA_DESLOCADA
    assert check(1499000.0, 1.0, line(vu=1499.0)).check == VIRGULA_DESLOCADA
    found = check(386000.0, 3.0, line(vu=373500.0, qtd=19.0, vt=7096500.0))
    assert (found.check, found.quantity) == (DIVERGE, Q_DIFERENTE)
    assert check(100000.0, 2.0, line(vu=104000.0, qtd=2.0)).check == DIVERGE  # 4% de diferenca nao tem explicacao


def test_linha_sem_preco_ou_ligacao_com_o_documento_inteiro():
    assert check(100.0, 5.0, line(qtd=5.0)).check == SEM_PRECO_NO_PDF
    assert check(100.0, 5.0, line(vu=0.0, qtd=5.0)).quantity == Q_IGUAL
    assert check(100.0, 5.0, None).check == SEM_PRECO_NO_PDF
