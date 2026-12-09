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


def test_numero_com_expoente_negativo_lixo_vale_a_mantissa():
    from pncp_collector.file_rules import parse_extraction

    text = (
        '{"itens":[{"desc":"a","vu":72000.00E-20,"qtd":2},{"desc":"b","vu":28100.005000000002E-15},'
        '{"desc":"c","vu":1.498e-15,"vt":5992.0e-3},{"desc":"d","vu":1.5e5,"vt":123.45}]}'
    )
    itens = parse_extraction(text).itens
    assert [i["vu"] for i in itens] == [72000.0, 28100.005000000002, 1.498, 150000.0]
    assert itens[2]["vt"] == 5992.0 and itens[3]["vt"] == 123.45


# --- fase 4 do plano: caminhos de recuperacao -------------------------------------

from pncp_collector.file_rules import (  # noqa: E402
    UPLOAD,
    BASE64_PDF_HEAD,
    PROMPT_VERSION,
    Extraction,
    Route,
    merge_extractions,
    next_route,
    page_blocks,
    part_key,
    part_prompt,
    pdf_bytes,
    skip_contract,
    split_part_key,
    text_pages,
    text_prompt,
)

MB = 1024 * 1024


def route(ext="pdf", size=1 * MB, status=None, error=None, checks=None, attempts=0, max_attempts=3):
    found = next_route(ext, size, status, error, checks, attempts, max_attempts)
    return found.name if found else None


def test_caminho_do_arquivo_nunca_tentado():
    assert route() == "pdf"
    assert route(size=22 * MB) == "pdf:arquivo"  # grande demais para ir dentro do pedido: Files API
    assert next_route("pdf", 60 * MB, None, None, None, 0, 3).reason == "grande_demais"  # passa do limite da Files API
    assert route(ext="zip") == "pdf" and route(ext="docx") == "texto" and route(ext="txt") == "texto"
    unreadable = next_route("rar", 10, None, None, None, 0, 3)
    assert (unreadable.kind, unreadable.reason) == ("ilegivel", "formato_rar")
    assert route(ext="rar", status="ok") is None  # registrado uma vez so


def test_resposta_cortada_vai_em_blocos_cada_vez_menores():
    cut = "ValueError: resposta nao e JSON [MAX_TOKENS]"
    assert route(status="erro", error=cut, attempts=3) == "pdf:5"  # mesmo com as tentativas comuns esgotadas
    assert route(status="erro", error=cut, checks={"route": "pdf:5", "route_tries": 1}, attempts=4) == "pdf:2"
    assert route(status="erro", error=cut, checks={"route": "pdf:2", "route_tries": 1}, attempts=5) is None
    assert route(status="erro", error=cut, checks={"route": "pdf:arquivo"}, attempts=2) == "pdf:5"
    assert route(status="erro", error=cut, checks={"route": "texto"}, attempts=2) == "texto:5"


def test_bloqueio_vai_como_texto_uma_vez():
    blocked = "ValueError: resposta nao e JSON [RECITATION]"
    assert route(status="erro", error=blocked, attempts=3) == "texto"
    assert route(status="erro", error=blocked, checks={"route": "texto", "route_tries": 1}, attempts=4) is None
    assert route(status="erro", error="GeminiError: Request blocked due to copyright/recitation content", attempts=1) == "texto"


def test_arquivo_grande_e_argumento_invalido():
    big = "GeminiError: arquivo de 23000000 bytes passa do limite do envio inline"
    assert route(status="erro", error=big, attempts=3, size=23 * MB) == "pdf:arquivo"
    assert route(status="erro", error=big, checks={"route": "pdf:arquivo", "route_tries": 1}, attempts=4) is None
    invalid = 'GeminiError: {"code": 400, "message": "Request contains an invalid argument."}'
    assert route(status="erro", error=invalid, attempts=3) == "pdf:arquivo"
    assert route(status="erro", error=invalid, checks={"route": "pdf:arquivo", "route_tries": 1}, attempts=4) == "texto"
    assert route(status="erro", error=invalid, checks={"route": "texto", "route_tries": 1}, attempts=5) is None


def test_outro_erro_repete_o_caminho_ate_o_limite():
    assert route(status="erro", error="GeminiError: sem resposta no lote", attempts=2) == "pdf"
    assert route(status="erro", error="GeminiError: sem resposta no lote", attempts=3) is None
    assert route(status="erro", error="x", attempts=9, max_attempts=None) == "pdf"
    failed = {"route": "pdf:5", "route_tries": 1}
    assert route(status="erro", error="GeminiError: parte 2/3: sem resposta no lote", checks=failed, attempts=4) == "pdf:5"
    assert route(status="erro", error="x", checks=failed | {"route_tries": 2}, attempts=5) is None
    assert route(status="enviado") is None and route(status="ok") is None


def test_documento_reprovado_so_volta_se_foi_lido_com_o_pedido_antigo():
    assert route(status="ok", checks={"reread": "sem_fornecedor"}, attempts=1) == "pdf"
    assert route(status="ok", checks={"reread": "sem_fornecedor", "prompt": PROMPT_VERSION}, attempts=1) is None
    assert route(status="ok", checks={"version": 1}, attempts=1) is None


def test_blocos_de_paginas_e_chaves_das_partes():
    # do segundo bloco em diante, a faixa comeca uma pagina antes (a linha que atravessa a quebra)
    assert page_blocks(12, 5) == [(1, 5), (5, 10), (10, 12)]
    assert page_blocks(12, 5, overlap=0) == [(1, 5), (6, 10), (11, 12)]
    assert page_blocks(3, 5) == [(1, 3)] and page_blocks(2, 1) == [(1, 1), (2, 2)]  # bloco de 1 pagina nao repete
    assert part_key("contrato|x|1", 1, 1) == "contrato|x|1" and part_key("contrato|x|1", 2, 3) == "contrato|x|1#2/3"
    assert split_part_key("contrato|x|1#2/3") == ("contrato|x|1", 2, 3)
    assert split_part_key("contrato|x|1") == ("contrato|x|1", 1, 1)
    assert Route("pdf", UPLOAD).name == "pdf:arquivo" and Route("texto", 5).name == "texto:5"


def test_texto_em_paginas_e_pedidos():
    assert text_pages("um\fdois\f \f") == ["um", "dois"]
    long = "\n".join(f"linha {n} " + "x" * 90 for n in range(100))
    pages = text_pages(long)
    assert len(pages) == 3 and "\n".join(pages) == long
    assert part_prompt(1, 1) == __import__('pncp_collector.file_rules', fromlist=['x']).EXTRACTION_PROMPT
    assert "PARTE 2 de 3" in part_prompt(2, 3, 6, 10) and "paginas 6 a 10" in part_prompt(2, 3, 6, 10)
    assert text_prompt("ITEM 1 | Colete").endswith("<<<DOCUMENTO\nITEM 1 | Colete\nDOCUMENTO>>>")


def test_pedido_novo_traz_tipo_e_parse_le():
    assert "tipo" in EXTRACTION_SCHEMA["properties"]
    got = parse_extraction('{"tipo": "Termo_Aditivo", "itens": [{"desc": "Colete"}]}')
    assert got.real_type == "termo_aditivo"
    assert parse_extraction('{"tipo": "carta", "itens": []}').real_type is None


def test_juntar_os_blocos_de_um_documento():
    a = Extraction("11222333000181", [{"desc": "A"}], real_type="ata")
    b = Extraction(None, [{"desc": "B"}, {"desc": "C"}])
    merged = merge_extractions([a, b])
    assert [i["desc"] for i in merged.itens] == ["A", "B", "C"]
    assert (merged.fornecedor, merged.real_type, merged.empty_reason) == ("11222333000181", "ata", None)
    assert merge_extractions([a, Extraction("99888777000166", [])]).fornecedor is None  # dois fornecedores
    empty = merge_extractions([Extraction(None, [], "outro_documento"), Extraction(None, [], "so_valor_global", 10.0)])
    assert (empty.empty_reason, empty.global_value) == ("so_valor_global", 10.0)
    assert merge_extractions([a]) is a


def test_linha_da_pagina_repetida_entra_uma_vez_so():
    first = Extraction(None, [{"n": "1", "desc": "Caminhao pipa", "vu": 10.0, "vt": 20.0}, {"n": "2", "desc": "VEICULO: CAMINHAO", "vu": None, "vt": None}])
    second = Extraction(
        None,
        [
            {"n": "2", "desc": "VEICULO: CAMINHAO TRACAO 6X2, zero km", "vu": 539000.0, "vt": 1617000.0},  # a mesma, agora inteira
            {"n": "3", "desc": "Onibus", "vu": 5.0, "vt": 5.0},
        ],
    )
    merged = merge_extractions([first, second]).itens
    assert [i["n"] for i in merged] == ["1", "2", "3"]
    assert merged[1] == {"n": "2", "desc": "VEICULO: CAMINHAO TRACAO 6X2, zero km", "vu": 539000.0, "vt": 1617000.0}
    # mesmo numero com preco diferente (lote que recomeca em 1) nao e a mesma linha
    other = Extraction(None, [{"n": "1", "desc": "Caminhao pipa", "vu": 99.0, "vt": 99.0}])
    assert len(merge_extractions([first, other]).itens) == 3
    # sem numero: so com preco igual e o comeco da descricao igual
    loose = Extraction(None, [{"desc": "Caminhao pipa", "vu": 10.0}])
    assert len(merge_extractions([Extraction(None, [{"desc": "Caminhao tanque", "vu": 10.0}]), loose]).itens) == 2
    # o lote so desempata quando os dois blocos o leram
    with_lot = Extraction(None, [{"n": "24", "lote": "04", "desc": "Seguro total - Fiat Strada", "vt": 616.66}])
    without = Extraction(None, [{"n": "24", "lote": None, "desc": "Seguro total - Fiat Strada", "vt": 616.66}])
    assert len(merge_extractions([with_lot, without]).itens) == 1
    assert len(merge_extractions([with_lot, Extraction(None, [without.itens[0] | {"lote": "05"}])]).itens) == 2
    assert len(merge_extractions([Extraction(None, [{"desc": "Caminhao pipa", "vu": 10.0}]), loose]).itens) == 1


def test_pdf_em_base64_e_reconhecido_e_decodificado():
    import base64

    raw = b"%PDF-1.7 conteudo"
    encoded = base64.b64encode(raw)
    assert encoded.startswith(BASE64_PDF_HEAD)
    assert detect_extension(encoded[:16], "application/octet-stream", None) == "pdf"
    assert pdf_bytes(encoded) == raw and pdf_bytes(raw) is raw


def test_contrato_de_quem_nao_venceu_nada_nao_e_lido():
    ford, fiat = "11111111000191", "22222222000191"
    assert skip_contract(fiat, [ford]) is True
    assert skip_contract(ford, [ford]) is False
    assert skip_contract("11111111000272", [ford]) is False  # filial da mesma raiz
    assert skip_contract(None, [ford]) is False and skip_contract(fiat, []) is False  # na duvida, le
    assert skip_contract("12345678901", ["12345678901"]) is False and skip_contract("12345678901", [ford]) is True
