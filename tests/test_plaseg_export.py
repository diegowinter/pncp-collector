from datetime import date
from decimal import Decimal

from pncp_collector.catalog import NearestItems
from pncp_collector.plaseg_export import (
    COLUMNS,
    build_rows,
    end_of_term,
    format_quantity,
    format_value,
    specific_description,
    summarize,
    write_files,
)

COMPRA = "07954480000179-1-000012/2026"
ATA = f"{COMPRA}-000003"
CONTRATO = "07954480000179-2-000044/2026"
LINK_ATA = "https://pncp.gov.br/ata/1"
LINK_CONTRATO = "https://pncp.gov.br/contrato/1"


def offer(item=1, descricao="Veiculo  Pick-up 4x4", valor="250000.5", compra=COMPRA):
    return (compra, item, 1, descricao, "UN", Decimal("260000"), Decimal("2.0000"), Decimal(valor), "FORNECEDOR SA", date(2026, 5, 9), "viatura")


def inputs(**changes):
    base = {
        "offers": [offer()],
        "matches": [
            (COMPRA, 1, 1, "contrato", CONTRATO, 1, "pick-up do contrato", LINK_CONTRATO),
            (COMPRA, 1, 1, "ata", ATA, 1, "PICK-UP cabine dupla\n4x4", LINK_ATA),
        ],
        "documents": [
            ("ata", ATA, "PREFEITURA X", "07954480000179", None, date(2027, 6, 1), date(2026, 6, 1)),
            ("contrato", CONTRATO, "PREFEITURA X", "07954480000179", "CE", None, date(2026, 7, 1)),
        ],
        "uf_by_cnpj": [("07954480000179", "CE")],
        "catalog": [("veiculo pick-up 4x4", "material", 14419, "VEÍCULO PICK-UP", 150070, "alta")],
        "class_context": [("material", 14419, "VEÍCULOS SOBRE RODAS; VEÍCULOS")],
    }
    return base | changes


TEXTS = {("material", 150070): "VEÍCULO PICK-UP, TIPO: CABINE DUPLA"}


def test_formats():
    assert format_value(Decimal("1234567.5")) == "1.234.567,50"
    assert format_value(None) == ""
    assert format_quantity(Decimal("2.0000")) == "2"
    assert format_quantity(Decimal("1.5000")) == "1.5"
    assert end_of_term("contrato", None, date(2024, 2, 29)) == date(2025, 2, 28)
    assert end_of_term("ata", None, date(2026, 1, 1)) is None


def test_row_prefers_ata_and_keeps_other_links():
    rows, stats = build_rows(inputs(), TEXTS)
    assert list(rows[0]) == COLUMNS
    row = rows[0]
    assert row["Origem"] == "Ata" and row["Num Controle PNCP"] == ATA
    assert (row["Seq Compra"], row["Seq Ata"], row["Ano"], row["Item"]) == ("12", "3", "2026", "1")
    assert row["Codigo CATMAT/CATSER"] == "150070" and row["Nome"] == "VEÍCULO PICK-UP"
    assert row["Tipo"] == "VEÍCULOS SOBRE RODAS" and row["Material/Servico"] == "Material"
    assert row["Descricao Base"] == TEXTS[("material", 150070)]
    assert row["Descricao Especifica"] == "PICK-UP cabine dupla 4x4"
    assert row["UF"] == "CE"  # a ata nao traz UF: vem dos contratos do orgao
    assert row["Valor Homologado"] == "250.000,50" and row["Quantidade"] == "2"
    assert row["Fim de Vigencia"] == "01/06/2027" and row["Data Resultado"] == "09/05/2026"
    assert row["Link PDF"] == LINK_ATA and row["Outros PDFs"] == LINK_CONTRATO
    assert row["Codigo Atribuido Por"] == "modelo"
    assert (stats.prices, stats.exported, stats.with_code, stats.with_link) == (1, 1, 1, 1)


def test_contract_cover_only_uses_pncp_description_and_computed_term():
    data = inputs(matches=[(COMPRA, 1, 1, "contrato", CONTRATO, 0, None, None)])
    row = build_rows(data, TEXTS)[0][0]
    assert row["Origem"] == "Contrato" and row["Seq Ata"] == ""
    assert row["Descricao Especifica"] == "Veiculo Pick-up 4x4"
    assert row["Fim de Vigencia"] == "01/07/2027" and row["Link PDF"] == ""


def test_pdf_line_without_common_word_is_refused():
    data = inputs(matches=[(COMPRA, 1, 1, "ata", ATA, 1, "ARGOLAS DE ACRÍLICO", LINK_ATA)])
    rows, stats = build_rows(data, TEXTS)
    assert rows[0]["Descricao Especifica"] == "Veiculo Pick-up 4x4" and rows[0]["Link PDF"] == LINK_ATA
    assert (stats.pdf_refused, stats.pdf_description) == (1, 0)
    assert specific_description("Veículo pick-up", "PICAPE cabine dupla, VEICULO novo") == ("PICAPE cabine dupla, VEICULO novo", False)


def test_class_without_item_keeps_code_empty():
    data = inputs(catalog=[("veiculo pick-up 4x4", "material", 14419, "VEÍCULO PICK-UP", None, "media")])
    row = build_rows(data, TEXTS)[0][0]
    assert row["Codigo CATMAT/CATSER"] == "" and row["Descricao Base"] == "" and row["Nome"] == "VEÍCULO PICK-UP"
    assert row["Codigo Atribuido Por"] == ""
    # com a busca do item mais proximo, a linha ganha o codigo e diz de onde ele veio
    items = {("material", 14419): [(1, "VEÍCULO PICK-UP, TRAÇÃO: 4X2, CABINE SIMPLES"), (2, "VEÍCULO PICK-UP, TRAÇÃO: 4X4")]}
    rows, stats = build_rows(data, TEXTS, nearest=NearestItems(items))
    assert (rows[0]["Codigo CATMAT/CATSER"], rows[0]["Descricao Base"]) == ("2", "VEÍCULO PICK-UP, TRAÇÃO: 4X4")
    assert rows[0]["Codigo Atribuido Por"] == "mais proximo" and (stats.with_code, stats.nearest_code) == (0, 1)


def test_nearest_item_falls_back_to_the_most_generic():
    items = {("material", 1): [(10, "GRANADA, TIPO: EFEITO MORAL, USO: EXTERNO"), (11, "GRANADA, NOME: GRANADA")]}
    nearest = NearestItems(items)
    assert nearest.pick("material", 1, "granada de efeito moral outdoor")[0] == 10
    assert nearest.pick("material", 1, "xyz")[:2] == (11, "GRANADA, NOME: GRANADA")  # nada bate: o mais curto
    assert nearest.pick("material", 9, "granada") is None


def test_left_out_and_slice():
    low = inputs(catalog=[("veiculo pick-up 4x4", "material", 14419, "VEÍCULO PICK-UP", None, "baixa")])
    assert build_rows(low, TEXTS)[1].low_confidence == 1
    assert build_rows(inputs(catalog=[]), TEXTS)[1].no_class == 1
    assert build_rows(inputs(matches=[]), TEXTS)[1].no_document == 1
    rows, stats = build_rows(inputs(), TEXTS, compra_keys=["outra"])
    assert rows == [] and stats.prices == 0
    seen = []
    keep = lambda *args: seen.append(args) or False  # noqa: E731
    assert build_rows(inputs(), TEXTS, keep=keep)[1].out_of_scope == 1
    assert seen == [("viatura", "Veiculo  Pick-up 4x4", "material", "VEICULOS", "VEICULO PICK-UP")]


def test_sorted_by_class_then_price_and_summary(tmp_path):
    data = inputs(offers=[offer(1, valor="300"), offer(2, valor="100")])
    data["matches"] += [(COMPRA, 2, 1, "ata", ATA, 1, None, LINK_ATA)]
    rows, _ = build_rows(data, TEXTS)
    assert [r["Item"] for r in rows] == ["2", "1"]
    summary = summarize(rows)
    assert summary[0]["Linhas"] == 2 and summary[0]["Menor"] == "100,00" and summary[0]["Mediana"] == "200,00"
    paths = write_files(rows, tmp_path)
    assert [p.name for p in paths] == ["itens_plaseg.xlsx", "itens_plaseg.csv", "itens_plaseg_resumo.csv"]
    assert paths[1].read_text(encoding="utf-8-sig").splitlines()[0].startswith("Codigo CATMAT/CATSER,Material/Servico,Tipo")
