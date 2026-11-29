from types import SimpleNamespace

import pytest

from pncp_collector.file_rules import (
    EXTRACTION_SCHEMA,
    ITEM_KEYS,
    detect_extension,
    extraction_cost_usd,
    has_file_to_read,
    parse_extraction,
    read_tier,
    select_files_to_read,
    storage_key,
)

ATA_DOC = "Ata de Registro de Preços"
OUTROS = "Outros Documentos"


def files(*nomes):
    return [SimpleNamespace(seq=i, tipo_documento_nome=n) for i, n in enumerate(nomes, 1)]


def chosen(tipo, *nomes):
    return [f.seq for f in select_files_to_read(tipo, files(*nomes))]


# --- cascata --------------------------------------------------------------------


def test_ata_com_a_ata_ignora_outros_documentos():
    # As manifestacoes de consorcio entram como "Outros Documentos" as centenas.
    assert chosen("ata", OUTROS, ATA_DOC, OUTROS, ATA_DOC) == [2, 4]


def test_ata_so_com_outros_le_os_outros():
    assert chosen("ata", OUTROS, OUTROS) == [1, 2]


def test_ata_aceita_a_grafia_antiga_e_espacos():
    assert chosen("ata", " Ata de Registro de Preço ", OUTROS) == [1]


def test_contrato_prefere_contrato_depois_nota_depois_outros():
    assert chosen("contrato", "Nota de Empenho", "Contrato", OUTROS) == [2]
    assert chosen("contrato", OUTROS, "Nota de Empenho", "Termo Aditivo") == [2]
    assert chosen("contrato", "Termo Aditivo", OUTROS, OUTROS) == [2, 3]


def test_contrato_so_com_tipos_excluidos_nao_le_nada():
    assert chosen("contrato", "Termo Aditivo", "Termo de Rescisão", None) == []
    assert read_tier("contrato", []) == frozenset()


@pytest.mark.parametrize(
    "tipo, nomes, expected",
    [
        ("contrato", ["Contrato", OUTROS], True),
        ("contrato", ["Nota de Empenho"], True),
        ("contrato", [OUTROS], True),  # contrato cadastrado no tipo errado: ha o que ler
        ("contrato", ["Termo Aditivo", "Termo de Rescisão"], False),
        ("contrato", [], False),
        ("ata", [OUTROS], True),
        ("ata", [ATA_DOC], True),
        ("ata", [], False),
    ],
)
def test_tem_o_que_ler_segue_a_cascata(tipo, nomes, expected):
    assert has_file_to_read(tipo, nomes) is expected


# --- chave de armazenamento -----------------------------------------------------


def test_storage_key_e_relativa_estavel_e_sem_barra_do_id():
    key = storage_key("contrato", "00394429000100-2-001074/2025", 1, "pdf")
    assert key == "contrato/00394429000100/2-001074_2025/0001.pdf"
    assert storage_key("ata", "12075748000132-1-000036/2025-000007", 12, "docx") == (
        "ata/12075748000132/1-000036_2025-000007/0012.docx"
    )


def test_storage_key_nao_sai_da_raiz():
    key = storage_key("ata", "../../etc-1-..\\x/2025", 1, "pdf")
    assert ".." not in key.split("/") and "\\" not in key and not key.startswith("/")


# --- extensao -------------------------------------------------------------------


def test_extensao_vem_do_conteudo_antes_do_cabecalho():
    assert detect_extension(b"%PDF-1.7", "application/octet-stream", None) == "pdf"
    assert detect_extension(b"PK\x03\x04", None, 'attachment; filename="ata.docx"') == "docx"
    assert detect_extension(b"PK\x03\x04", "application/zip", None) == "zip"
    assert detect_extension(b"\xd0\xcf\x11\xe0", None, None) == "doc"
    assert detect_extension(b"\xff\xd8\xff\xe0", None, None) == "jpg"
    assert detect_extension(b"<html>", "text/html; charset=utf-8", None) == "html"
    assert detect_extension(b"????", None, None) == "bin"


# --- resposta do modelo ---------------------------------------------------------


def test_parse_normaliza_itens_e_numeros():
    text = """```json
    {"fornecedor": "44.257.157/0001-72", "itens": [
      {"n": 1, "desc": "  Colete balistico nivel III-A ", "marca": "X", "un": "UN",
       "qtd": "1.200", "vu": "1.234,56", "vt": 1481472, "forn": null},
      {"n": "2", "desc": ""},
      "lixo"
    ]}
    ```"""
    out = parse_extraction(text)
    assert out.fornecedor == "44257157000172"
    assert len(out.itens) == 1
    item = out.itens[0]
    assert tuple(item) == ITEM_KEYS
    assert item["n"] == "1" and item["desc"] == "Colete balistico nivel III-A"
    assert item["vu"] == 1234.56 and item["vt"] == 1481472.0 and item["forn"] is None
    assert item["qtd"] == 1.2  # "1.200" sem virgula e lido como decimal: o prompt pede ponto


def test_parse_documento_sem_itens_e_valido():
    out = parse_extraction('{"itens": []}')
    assert out.itens == [] and out.fornecedor is None
    assert out.empty_reason is None and out.global_value is None


def test_parse_sem_itens_traz_motivo_e_valor_global():
    out = parse_extraction('{"itens":[],"sem_itens":"SO_VALOR_GLOBAL","valor_global":"151.257,00"}')
    assert out.empty_reason == "so_valor_global" and out.global_value == 151257.0
    # motivo fora da lista nao e gravado; com itens, motivo e valor sao ignorados
    assert parse_extraction('{"itens":[],"sem_itens":"sei la"}').empty_reason is None
    com_itens = parse_extraction('{"itens":[{"desc":"x"}],"sem_itens":"ilegivel","valor_global":9}')
    assert com_itens.empty_reason is None and com_itens.global_value is None


@pytest.mark.parametrize("text", ["", "nao sei", '{"outra": 1}', '{"itens": "x"}'])
def test_parse_resposta_ruim_e_erro(text):
    with pytest.raises(ValueError):
        parse_extraction(text)


def test_schema_pede_so_as_chaves_curtas():
    assert set(EXTRACTION_SCHEMA["properties"]["itens"]["items"]["properties"]) == set(ITEM_KEYS)


# --- custo ----------------------------------------------------------------------


def test_custo_cobra_pensamento_como_saida():
    cost = extraction_cost_usd("gemini-3.1-flash-lite", 1_000_000, 100_000, 100_000)
    assert cost == pytest.approx(0.25 + 0.2 * 1.5)
    assert extraction_cost_usd("modelo-desconhecido", 10, 10) is None


def test_teto_de_saida_dobra_a_cada_tentativa_e_ni_degenerado_cai():
    from pncp_collector.file_rules import output_cap, parse_extraction

    assert [output_cap(16000, n) for n in range(4)] == [16000, 32000, 64000, 64000]
    assert output_cap(None, 2) is None
    data = parse_extraction('{"fornecedor":"' + "0" * 500 + '","itens":[{"desc":"x","forn":"11.222.333/0001-81"}]}')
    assert data.fornecedor is None and data.itens[0]["forn"] == "11222333000181"
