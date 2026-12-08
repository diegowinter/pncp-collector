from pncp_collector.extraction_rules import (
    VERSION,
    document_checks,
    flags_by_index,
    ignored_indexes,
    is_not_item,
    line_flags,
    names_product,
    reread_reason,
    sum_mismatch,
)
from pncp_collector.match_rules import CASADO, PENDENTE, Document, Offer, match_compra

FORD = "11111111000191"
FIAT = "22222222000191"


def line(desc="Veiculo pick-up cabine dupla", vu=100.0, qtd=2.0, vt=200.0, n=None, **extra):
    return {"n": n, "desc": desc, "vu": vu, "qtd": qtd, "vt": vt, "forn": None, "lote": None} | extra


# --- linha ----------------------------------------------------------------------


def test_conta_que_fecha_e_razoes_conhecidas():
    assert sum_mismatch(line()) is None
    assert sum_mismatch(line(vu=33.333, qtd=3, vt=100.0)) is None  # arredondamento
    assert sum_mismatch(line(vu=5000.0, qtd=12, vt=5000.0)) == "x12"  # total e o valor mensal
    assert sum_mismatch(line(vu=5000.0, qtd=1, vt=60000.0)) == "/12"  # unitario mensal, total anual
    assert sum_mismatch(line(vu=1234.5, qtd=1, vt=12.345)) == "x100"  # virgula deslocada
    assert sum_mismatch(line(vu=1.5, qtd=2, vt=3000.0)) == "/1000"
    assert sum_mismatch(line(vu=10.0, qtd=3, vt=50.0)) == "outra"
    assert sum_mismatch(line(vt=None)) is None and sum_mismatch(line(qtd=None)) is None  # falta um dos tres


def test_linha_que_nao_e_item():
    for text in (
        "VALOR QUE SE EMPENHA PARA ATENDER DESPESAS COM LAVAGEM DOS VEICULOS",
        "Importância que se empenha para atender a despesa com aquisição de bateria",
        "Processo automático de inscrição do empenho em restos a pagar.",
        "Empenho da despesa com contratação da aquisições de lubrificante",
        "Item 07",
        "LOTE 2",
        "Total geral: R$ 1.234,56",
        "Valor total",
        "Processo nº 23.10.00/2025",
    ):
        assert is_not_item(text), text
    for text in (
        "Veículo tipo picape, cabine dupla",
        "Granada de efeito moral",
        "Item 3 - colete balístico nível III-A",
        "Total Flex 1.0",
        "Empenhadeira hidráulica",
    ):
        assert not is_not_item(text), text


def test_descricao_sem_nome_de_produto():
    for text in ("456358", "1.384,93", "-", "23.10.00.00187883-2", "Item 6 ref 12", ""):
        assert not names_product(text), text
    for text in ("VAN", "Filtro de ar", "S10 BCB 1385 2018", "GL-108/CS MAX I"):
        assert names_product(text), text


def test_marcas_de_linha_repetida_e_numero_repetido():
    items = [
        line(n="1"),
        line(n="1"),  # identica: repetida
        line(n="2", desc="Ambulancia", vu=5.0, qtd=1, vt=5.0),
        line(n="2", desc="Caminhao", vu=9.0, qtd=1, vt=9.0),  # mesmo numero, outro conteudo
        line(n="3", desc="Item 3"),
        line(n="4", desc="12345", vu=10.0, qtd=3, vt=50.0),
    ]
    assert line_flags(items) == [
        [],
        ["repetida"],
        ["numero_repetido"],
        ["numero_repetido"],
        ["nao_e_item"],
        ["conta_nao_fecha:outra", "sem_nome_produto"],
    ]
    lines = flags_by_index(items)
    assert sorted(lines) == ["1", "2", "3", "4", "5"]
    assert ignored_indexes(lines) == frozenset({1, 4})  # so repetida e nao_e_item saem do casamento
    assert ignored_indexes(None) == frozenset()


def test_linha_sem_valor_so_e_marcada_quando_o_documento_tem_preco():
    spec = {"n": "96", "desc": "Danos eletricos e equipamentos eletronicos", "vu": None, "qtd": None, "vt": None}
    assert line_flags([line(n="1"), spec]) == [[], ["sem_valor"]]
    assert line_flags([spec, spec | {"n": "97", "desc": "Quebra de vidros"}]) == [[], []]  # ata sem precos: nada a apontar
    assert ignored_indexes(flags_by_index([line(n="1"), spec])) == frozenset()  # o casamento nao pula


def test_numero_repetido_respeita_lote_e_fornecedor():
    items = [
        line(n="1", lote="1"),
        line(n="1", lote="2", desc="Outro"),
        line(n="2", forn=FORD),
        line(n="2", forn=FIAT, desc="Outro"),
    ]
    assert line_flags(items) == [[], [], [], []]


# --- documento ------------------------------------------------------------------


def test_soma_contra_a_capa_e_fornecedor_contra_a_capa():
    items = [line(vu=100.0, qtd=2, vt=200.0), line(desc="Ambulancia", vu=300.0, qtd=1, vt=300.0)]
    same = document_checks("contrato", items, FORD, cover_supplier=FORD, cover_value=500.0)
    assert (same["version"], same["sum_vs_cover"], same["supplier_vs_cover"], same["warnings"]) == (VERSION, "igual", "igual", [])
    assert same["supplier"] == "documento" and same["lines"] == {} and same["flags"] == {}

    partial = document_checks("contrato", items, None, cover_supplier=FORD, cover_value=5000.0)
    assert (partial["sum_vs_cover"], partial["sum_ratio"], partial["warnings"]) == ("abaixo", 0.1, ["lista_parcial"])
    assert (partial["supplier_vs_cover"], partial["supplier"]) == ("sem_fornecedor", "ausente")

    foreign = [line(forn=FORD), line(desc="Ambulancia", vu=300.0, qtd=1, vt=300.0, forn=FIAT)]
    above = document_checks("contrato", foreign, FIAT, cover_supplier=FORD, cover_value=200.0)
    assert (above["sum_vs_cover"], above["warnings"]) == ("acima", ["itens_de_outro_fornecedor"])
    assert above["supplier_vs_cover"] == "diferente"
    assert document_checks("contrato", items, FORD, cover_supplier=FORD, cover_value=200.0)["warnings"] == ["soma_acima_da_capa"]


def test_linha_ignorada_nao_entra_na_soma():
    items = [line(vu=100.0, qtd=2, vt=200.0), line(vu=100.0, qtd=2, vt=200.0), line(desc="Total", vu=None, qtd=None, vt=200.0)]
    checks = document_checks("contrato", items, FORD, cover_supplier=FORD, cover_value=200.0)
    assert checks["sum_vs_cover"] == "igual" and checks["flags"] == {"nao_e_item": 1, "repetida": 1}


def test_ata_nao_tem_capa_e_diz_de_onde_vem_o_fornecedor():
    assert document_checks("ata", [line()], FORD)["supplier"] == "documento"
    assert document_checks("ata", [line(forn=FORD), line(desc="B", forn=FIAT)])["supplier"] == "itens"
    assert document_checks("ata", [line(forn=FORD), line(desc="B")])["supplier"] == "parcial"
    checks = document_checks("ata", [line()], None, cover_value=10.0)
    assert (checks["supplier"], checks["sum_vs_cover"], checks["supplier_vs_cover"]) == ("ausente", "sem_valor", "sem_capa")


def test_quando_o_documento_volta_ao_gemini():
    absent = [line()]
    assert reread_reason("ata", absent, document_checks("ata", absent)) == "sem_fornecedor"
    assert reread_reason("ata", absent, document_checks("ata", absent, FORD)) is None
    assert reread_reason("contrato", absent, document_checks("contrato", absent)) is None  # a capa tem o fornecedor
    wrong = [line(n=str(n), desc=f"Produto {n}", vu=10.0, qtd=3, vt=50.0 + n) for n in range(1, 6)]
    assert reread_reason("contrato", wrong, document_checks("contrato", wrong, FORD)) == "conta_nao_fecha"
    few = wrong[:1] + [line(n=str(n), desc=f"Produto {n}") for n in range(2, 7)]
    assert reread_reason("contrato", few, document_checks("contrato", few, FORD)) is None  # 1 em 6
    assert reread_reason("ata", [], document_checks("ata", [])) is None  # sem itens: nada a reler


# --- o casamento le as marcas -----------------------------------------------------


def test_casamento_pula_a_linha_que_nao_e_item():
    compra = "00394429000100-1-000001/2025"
    offers = [Offer(compra, 1, 1, FORD, 1.0, 5000.0, 5000.0, "Bateria 150 Ah")]
    items = [line(desc="Importancia que se empenha para aquisicao de bateria 150 Ah", vu=5000.0, qtd=1, vt=5000.0, n="1")]
    plain = Document("ata", "a-1", 1, FORD, items)
    assert match_compra(offers, [plain]).statuses[0].status == CASADO
    marked = Document("ata", "a-1", 1, FORD, items, ignored=ignored_indexes(flags_by_index(items)))
    result = match_compra(offers, [marked])
    assert result.matches == [] and result.statuses[0].status == PENDENTE
