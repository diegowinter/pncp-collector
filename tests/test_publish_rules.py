"""Regras puras de `codificar` e `publicar` (plano do pipeline, fase 1). Sem banco."""

import hashlib
from datetime import date
from decimal import Decimal

from dataclasses import replace

from pncp_collector import categories, scope_rules
from pncp_collector.categories import Category
from pncp_collector.item_rules import normalize_descricao
from pncp_collector.match_rules import CASADO, FRACO, GRUPO, NO_DOCUMENT, PENDENTE
from pncp_collector.models import PriceState
from pncp_collector.plaseg_export import BY_MODEL, BY_NEAREST, DELIVERY_COLUMNS, export_file_row
from pncp_collector.publish_rules import (
    BY_AUTOMATIC,
    BY_PACKAGE,
    CASAR,
    CLASSIFICAR,
    CODIFICAR,
    DENTRO,
    FORA,
    PDFS,
    PRECOS,
    PUBLICAR,
    Context,
    Decision,
    Price,
    automatic_decision,
    decide,
    decide_all,
    enrichment_key,
    in_scope,
    package_keys,
    resolve,
    scope_gate,
    scope_reason,
    target_category,
    target_rules,
)

COMPRA = "07954480000179-1-000012/2026"
ATA = f"{COMPRA}-000003"
CONTRATO = "07954480000179-2-000044/2026"
LINK = "https://pncp.gov.br/ata/1"

VIATURA = Category(
    name="viatura",
    order=1,
    includes="veiculo",
    export_group="Viatura",
    scope={"nature": "aquisicao", "min_estimated_price": 5000},
    catalog={"classes": [{"tipo": "material", "class_code": 14419}]},
)
NAO_LETAL = Category(
    name="arma_nao_letal",
    order=2,
    includes="taser",
    export_group="Arma não letal",
    target={"extra_pattern": r"taser|\yspark\y", "from_categories": {"municao": "borracha|lacrimog"}},
)
CAMERA = Category(name="camera_corporal", order=3, includes="camera", scope={"nature": "ambos"})
CATEGORIES = {c.name: c for c in (VIATURA, NAO_LETAL, CAMERA)}
SCOPE_RULES = scope_rules.build_rules({}, {c.name: c.scope for c in CATEGORIES.values()})


def price(item=1, category="viatura", descricao="Veiculo Pick-up 4x4", status=CASADO, reason=None, valor="250000.5", unidade="UN"):
    return Price(
        COMPRA, item, 1, category, descricao, unidade, Decimal("260000"), Decimal("2.0000"), Decimal(valor),
        "FORNECEDOR SA", date(2026, 5, 9), status, reason,
    )  # fmt: skip


def match(item=1, tipo="ata", doc=ATA, pdf="PICK-UP cabine dupla 4x4", url=LINK, index=3, method="fornecedor+preco+numero"):
    return (COMPRA, item, 1, tipo, doc, 1 if url else 0, pdf, url, index, method, 250000.5, 2.0)


DOCUMENTS = {
    ("ata", ATA): ("ata", ATA, "PREFEITURA X", "07954480000179", None, date(2027, 6, 1), date(2026, 6, 1), False, "Registro de precos de veiculos"),
    ("contrato", CONTRATO): ("contrato", CONTRATO, "PREFEITURA X", "07954480000179", "CE", None, date(2026, 7, 1), True, "Aquisicao de veiculo"),
}
ITEMS = {("material", 150070): ("VEÍCULO PICK-UP, TIPO: CABINE DUPLA", "VEÍCULO PICK-UP", "VEÍCULOS SOBRE RODAS; VEÍCULOS")}


def decision(key, **changes):
    base = dict(
        description_key=key, category="viatura", scope_final=DENTRO, decided_by=BY_PACKAGE, descricao="Veiculo Pick-up 4x4",
        descricao_especifica="PICK-UP cabine dupla 4x4", grupo_plaseg="Viatura", catalog_tipo="material", item_code=150070,
        code_confidence="alta", item_kind="picape cabine dupla 4x4", enriched_description="Picape cabine dupla 4x4",
    )  # fmt: skip
    return Decision(**(base | changes))


def context(prices, decisions=(), matches=None, **changes):
    matches = [match()] if matches is None else matches
    grouped = {}
    for m in matches:
        grouped.setdefault(tuple(m[:3]), []).append(m)
    base = dict(
        categories=CATEGORIES,
        matches=grouped,
        documents=DOCUMENTS,
        uf_by_cnpj={"07954480000179": "CE"},
        decisions={d.description_key: d for d in decisions},
        catalog_items=ITEMS,
    )
    return Context(**(base | changes))


def keys_of(p, ctx):
    return resolve(p, ctx).keys


# --- alvo ---------------------------------------------------------------------------------


def test_alvo_e_por_item_e_a_categoria_prevista_vale_antes_do_texto():
    rules = target_rules(CATEGORIES, ["viatura", "arma_nao_letal"])
    assert target_category("viatura", "Viatura com Spark instalado", rules) == "viatura"
    assert target_category("outros", "Dispositivo SPARK Z 2.0", rules) == "arma_nao_letal"
    assert target_category("outros", "Sparkling water", rules) is None  # fronteira de palavra
    assert target_category("municao", "Projetil de borracha cal. 12", rules) == "arma_nao_letal"
    assert target_category("outros", "Projetil de borracha cal. 12", rules) is None  # so vindo de municao
    assert target_category("municao", "Cartucho 9mm", rules) is None
    assert target_category("camera_corporal", "Camera corporal", rules) is None  # categoria nao ativa


def test_alvo_das_categorias_de_verdade_le_o_arquivo():
    loaded = categories.load()
    rules = target_rules(loaded, ["viatura", "arma_nao_letal", "camera_corporal"])
    assert target_category("outros", "ARMA DE CHOQUE tipo taser", rules) == "arma_nao_letal"
    assert target_category("municao", "Munição calibre 12 elastômero", rules) == "arma_nao_letal"
    assert target_category("camera_corporal", "Câmera corporal", rules) == "camera_corporal"
    assert target_category("equip_ti", "Notebook", rules) is None


# --- chave da decisao ----------------------------------------------------------------------


def test_chave_e_a_do_pacote_de_2026_11_29():
    keys = package_keys("arma_nao_letal", "Taser  X26", "TASER X26 com 2 cartuchos", "Aquisicao de armas")
    norm = normalize_descricao
    base = hashlib.md5(f"nao_letal|{norm('Taser X26')}|{norm('TASER X26 com 2 cartuchos')}".encode()).hexdigest()[:12]
    rework = "r" + hashlib.md5(
        f"nao_letal|{norm('Taser X26')}|{norm('TASER X26 com 2 cartuchos')}|{norm('Aquisicao de armas')}".encode()
    ).hexdigest()[:11]
    assert (keys.base, keys.rework) == (base, rework)
    assert (keys.specific, keys.source_text) == ("TASER X26 com 2 cartuchos", "pdf")


def test_linha_do_pdf_sem_palavra_em_comum_fica_fora_da_chave_base_mas_nao_da_do_retrabalho():
    com = package_keys("viatura", "Veiculo sedan", "Pneu aro 14", None)
    sem = package_keys("viatura", "Veiculo sedan", None, None)
    assert com.specific == "Veiculo sedan" and com.source_text == "pncp"
    assert com.base == sem.base  # a linha recusada nao entra na descricao especifica
    assert com.rework != sem.rework  # o retrabalho levou a linha do PDF como veio


def test_chave_da_enriquecida_ignora_espacos_e_caixa():
    assert enrichment_key("PICK-UP  cabine\ndupla") == enrichment_key("pick-up cabine dupla")
    assert enrichment_key("x").startswith("e") and len(enrichment_key("x")) == 12


# --- escopo ----------------------------------------------------------------------------------


def test_motivo_de_fora_cai_na_gaveta_da_lista_fechada():
    assert scope_reason("locação ou serviço", "unidade MÊS") == "fora_escopo:locacao"
    assert scope_reason("seguro de frota", "") == "fora_escopo:seguro"
    assert scope_reason("não é compra de veículo", "preço abaixo de 5 mil") == "fora_escopo:outro"
    assert scope_reason("retroescavadeira", None) == "fora_escopo:maquina"
    assert scope_reason("veículo usado", "leilão") == "fora_escopo:usado"
    assert scope_reason("peça", "pneu") == "fora_escopo:peca"
    assert scope_reason("manutenção preventiva", None) == "fora_escopo:servico"
    assert scope_reason(None, None) == "fora_escopo:outro"


# --- decisao da etapa automatica ----------------------------------------------------------------

CLASSES = {("material", 14419): "viatura", ("material", 999): "municao", ("material", 555): "arma_nao_letal"}


class Nearest:
    def pick(self, tipo, class_code, description):
        return (150070, "VEÍCULO PICK-UP", 0.5)


def test_automatica_sem_resposta_do_catalogo_espera():
    keys = package_keys("viatura", "Pick-up", None, None)
    assert automatic_decision(VIATURA, keys, None, CLASSES) is None


def test_automatica_classe_de_servico_em_categoria_de_compra_e_fora():
    keys = package_keys("viatura", "Seguro de veiculo", None, None)
    d = automatic_decision(VIATURA, keys, ("servico", 77, "SEGUROS", None, "alta"), CLASSES)
    assert (d.scope_final, d.decided_by, d.description_key) == (FORA, BY_AUTOMATIC, keys.base)
    assert "SEGUROS" in d.note and scope_reason(d.item_kind, d.note) == "fora_escopo:seguro"
    # categoria que aceita locacao nao cai nessa regra
    assert automatic_decision(CAMERA, keys, ("servico", 77, "LOCACAO", 5, "alta"), CLASSES).scope_final == DENTRO


def test_automatica_classe_de_outra_familia_e_fora_e_municao_e_familia_de_nao_letal():
    keys = package_keys("viatura", "Pneu", None, None)
    assert automatic_decision(VIATURA, keys, ("material", 999, "PNEU", 1, "alta"), CLASSES).scope_final == FORA
    municao = automatic_decision(NAO_LETAL, keys, ("material", 999, "PROJETIL", 42, "alta"), CLASSES)
    assert (municao.scope_final, municao.item_code, municao.code_source) == (DENTRO, 42, BY_MODEL)


def test_automatica_dentro_entra_com_confianca_baixa_e_o_item_mais_proximo():
    keys = package_keys("viatura", "Pick-up 4x4", None, None)
    com_item = automatic_decision(VIATURA, keys, ("material", 14419, "VEÍCULO PICK-UP", 150070, "alta"), CLASSES)
    assert (com_item.item_code, com_item.code_confidence, com_item.code_source) == (150070, "baixa", BY_MODEL)
    assert com_item.grupo_plaseg == "Viatura" and com_item.descricao_especifica == "Pick-up 4x4"
    proximo = automatic_decision(VIATURA, keys, ("material", 14419, "VEÍCULO PICK-UP", None, "media"), CLASSES, Nearest())
    assert (proximo.item_code, proximo.code_source) == (150070, BY_NEAREST)
    sem = automatic_decision(VIATURA, keys, ("material", 14419, "VEÍCULO PICK-UP", None, "media"), CLASSES)
    assert sem.item_code is None and sem.code_confidence is None


def test_automatica_linha_do_pdf_na_exclusao_da_categoria_e_fora():
    # fase 8: o PNCP diz so "Camisa Uniforme"; a linha do PDF diz que e do administrativo
    from pncp_collector import categories as category_files
    from pncp_collector.publish_rules import PDF_EXCLUDED, _fora_reason

    vestuario = category_files.load()["vestuario_operacional"]
    found = ("material", 14086, "CAMISA UNIFORME", None, "alta")
    classes = {("material", 14086): "vestuario_operacional"}
    pdf = package_keys("vestuario_operacional", "Camisa Uniforme", "(ADMINISTRATIVO) BLUSA GOLA POLO, camisa em malha piquet", None)
    fora = automatic_decision(vestuario, pdf, found, classes)
    assert (fora.scope_final, fora.note) == (FORA, PDF_EXCLUDED) and _fora_reason(fora) == "fora_escopo:outro"
    so_pncp = package_keys("vestuario_operacional", "Camisa Uniforme", None, None)
    assert automatic_decision(vestuario, so_pncp, found, classes).scope_final == DENTRO
    farda = package_keys("vestuario_operacional", "Camisa Uniforme", "Camisa de combate com emblema da GCM bordado", None)
    assert automatic_decision(vestuario, farda, found, classes).scope_final == DENTRO
    colete = package_keys("vestuario_operacional", "Capa colete", "Capa de colete tatico, bolso administrativo grande, sistema molle", None)
    assert automatic_decision(vestuario, colete, found, classes).scope_final == DENTRO


def test_automatica_sem_classe_ou_com_confianca_baixa_fica_sem_codigo():
    keys = package_keys("viatura", "Coisa", None, None)
    for found in ((None, None, None, None, None), ("material", 14419, "VEÍCULO PICK-UP", 150070, "baixa")):
        d = automatic_decision(VIATURA, keys, found, CLASSES)
        assert d.scope_final == DENTRO and d.item_code is None and d.note


# --- destino do preco --------------------------------------------------------------------------------


def test_preco_casado_com_decision_do_pacote_e_publicado():
    p = price()
    key = keys_of(p, context([p])).base
    out = decide(p, context([p], [decision(key)]))
    assert (out.stage, out.status, out.reason, out.description_key) == (PUBLICAR, PriceState.PUBLICADO, None, key)
    row = out.row
    assert row["codigo_catalogo"] == 150070 and row["nome"] == "VEÍCULO PICK-UP" and row["tipo"] == "VEÍCULOS SOBRE RODAS"
    assert row["descricao_especifica"] == "PICK-UP cabine dupla 4x4"
    assert row["descricao_enriquecida"] == "Picape cabine dupla 4x4"
    assert (row["origem"], row["numero_controle_pncp"], row["sequencial_ata"], row["sequencial_compra"]) == ("Ata", ATA, 3, 12)
    assert (row["uf"], row["fim_vigencia"], row["link_pdf"]) == ("CE", date(2027, 6, 1), LINK)
    assert (row["confianca_codigo"], row["grupo_plaseg"], row["codigo_atribuido_por"]) == ("alta", "Viatura", BY_PACKAGE)
    assert (row["match_method"], row["extracted_index"], row["documento_tipo"]) == ("fornecedor+preco+numero", 3, "ata")
    assert (row["valor_unitario_pdf"], row["quantidade_pdf"]) == (Decimal("250000.5"), Decimal("2"))
    assert row["warnings"] == []


def test_linha_no_texto_do_arquivo_entregue():
    p = price()
    key = keys_of(p, context([p])).base
    line = export_file_row(decide(p, context([p], [decision(key)])).row)
    assert list(line)[:25] == [title for title, _ in DELIVERY_COLUMNS]
    assert line["Valor Homologado"] == "250.000,50" and line["Quantidade"] == "2"
    assert line["Data Resultado"] == "09/05/2026" and line["Fim de Vigencia"] == "01/06/2027"
    assert line["Codigo CATMAT/CATSER"] == "150070" and line["Seq Ata"] == "3" and line["Avisos"] == ""


def test_decisao_do_retrabalho_vale_antes_da_descricao():
    p = price()
    ctx = context([p])
    keys = keys_of(p, ctx)
    antiga = decision(keys.base, item_kind="antiga")
    nova = decision(keys.rework, item_kind="nova", scope_final=FORA, note="retroescavadeira")
    out = decide(p, context([p], [antiga, nova]))
    assert (out.status, out.reason, out.stage, out.description_key) == (PriceState.RETIDO, "fora_escopo:maquina", CODIFICAR, keys.rework)
    assert "retroescavadeira" in out.detail


def test_decisao_fora_guarda_o_motivo_e_o_texto_original():
    p = price()
    key = keys_of(p, context([p])).base
    d = decision(key, scope_final=FORA, item_kind="locação ou serviço", note="unidade MÊS", item_code=None)
    out = decide(p, context([p], [d]))
    assert (out.status, out.reason, out.detail, out.row) == (PriceState.RETIDO, "fora_escopo:locacao", "locação ou serviço | unidade MÊS", None)


def test_fora_da_etapa_automatica_nao_le_maquina_nem_peca_no_nome_da_classe():
    p = price()
    key = keys_of(p, context([p])).base
    auto = dict(scope_final=FORA, decided_by=BY_AUTOMATIC, item_kind=None, item_code=None)
    for tipo, note, reason in (
        ("servico", "classe de servico do catalogo: MANUTENCAO DE MAQUINAS E PECAS", "fora_escopo:servico"),
        ("servico", "classe de servico do catalogo: SEGUROS DE VEICULOS", "fora_escopo:seguro"),
        ("servico", "classe de servico do catalogo: LOCACAO DE VEICULOS", "fora_escopo:locacao"),
        ("material", "classe do catalogo de outra familia: PNEU PARA MAQUINA", "fora_escopo:outro"),
        # fase 8: classe de servico de outra familia (categoria de servico) e `outro`, nao `servico`
        ("servico", "classe do catalogo de outra familia: SERVICOS DE CONSULTORIA", "fora_escopo:outro"),
    ):
        out = decide(p, context([p], [decision(key, catalog_tipo=tipo, note=note, **auto)]))
        assert (out.status, out.reason, out.detail) == (PriceState.RETIDO, reason, note)


def test_descricao_nova_espera_a_etapa_automatica():
    p = price()
    out = decide(p, context([p]))
    assert (out.stage, out.status, out.reason) == (CODIFICAR, PriceState.ANDANDO, None)
    assert out.description_key == keys_of(p, context([p])).base


def test_decisao_automatica_publica_com_confianca_baixa():
    auto = dict(decided_by=BY_AUTOMATIC, code_confidence="baixa", code_source=BY_MODEL, item_kind=None, enriched_description=None)
    p = price()
    key = keys_of(p, context([p])).base
    publicado = decide(p, context([p], [decision(key, **auto)])).row
    assert (publicado["confianca_codigo"], publicado["codigo_atribuido_por"]) == ("baixa", BY_MODEL)
    assert publicado["descricao_enriquecida"] == ""


def test_porta_de_escopo_para_o_preco_antes_do_pdf_e_grava_a_natureza():
    """Fase 3: a natureza vem da etapa `classificar`; a publicacao so a le. O preco para
    com o motivo mesmo sem casamento e mesmo com decisao `dentro` do pacote."""
    for scope, reason in (("locacao", "fora_escopo:locacao"), ("seguro", "fora_escopo:seguro"), ("peca", "fora_escopo:peca"), ("outro", "fora_escopo:outro")):
        for status in (CASADO, None, PENDENTE):
            p = replace(price(status=status), scope=scope, scope_source="regra:unidade")
            key = keys_of(price(), context([price()])).base
            out = decide(p, context([p], [decision(key)], scope_rules=SCOPE_RULES))
            assert (out.stage, out.status, out.reason) == (CLASSIFICAR, PriceState.RETIDO, reason)
            assert "regra:unidade" in out.detail and out.row is None
            assert not in_scope(p, SCOPE_RULES)


def test_item_indefinido_sem_escopo_ou_de_compra_segue_adiante():
    for scope in (None, "indefinido", "aquisicao"):
        p = replace(price(), scope=scope)
        key = keys_of(p, context([p])).base
        assert scope_gate(p, SCOPE_RULES) is None and in_scope(p, SCOPE_RULES)
        assert decide(p, context([p], [decision(key)], scope_rules=SCOPE_RULES)).status == PriceState.PUBLICADO
    # sem as regras no contexto a porta fica desligada
    assert decide(replace(price(), scope="locacao"), context([price()], [decision(key)])).status == PriceState.PUBLICADO


def test_categoria_decide_a_natureza_que_quer():
    """A locacao nao e descartada: fica marcada, e a categoria diz se a quer."""
    rental = replace(price(category="camera_corporal"), scope="locacao")
    assert in_scope(rental, SCOPE_RULES)  # camera_corporal: nature = "ambos"
    only_rental = scope_rules.build_rules({}, {"locacao_veiculo": {"nature": "locacao"}})
    assert in_scope(replace(price(category="locacao_veiculo"), scope="locacao"), only_rental)
    buy = replace(price(category="locacao_veiculo"), scope="aquisicao")
    assert scope_gate(buy, only_rental)[1] == "fora_escopo:aquisicao"


def test_piso_de_preco_vale_pelo_homologado_na_etapa_precos():
    p = replace(price(valor="4999.99"), scope="aquisicao")
    key = keys_of(p, context([p])).base
    out = decide(p, context([p], [decision(key)], scope_rules=SCOPE_RULES))
    assert (out.stage, out.status, out.reason) == (PRECOS, PriceState.RETIDO, "fora_escopo:outro")
    assert "5000" in out.detail
    # categoria sem piso nao tem essa porta
    barato = replace(price(category="arma_nao_letal", valor="90.00"), scope="aquisicao")
    assert in_scope(barato, SCOPE_RULES)


def test_decisao_automatica_fora_por_classe_de_servico_nao_derruba_item_que_e_compra():
    """A decisao ja gravada como `fora` so pela classe de servico deixa de valer para o
    preco cujo item a etapa `classificar` marcou como compra: fica retido por codigo."""
    auto = dict(scope_final=FORA, decided_by=BY_AUTOMATIC, item_kind=None, item_code=None, catalog_tipo="servico",
                note="classe de servico do catalogo: COMERCIALIZACAO - AUTOMOVEL")  # fmt: skip
    for scope, reason in (("aquisicao", "sem_codigo"), ("indefinido", "fora_escopo:servico"), (None, "fora_escopo:servico")):
        p = replace(price(), scope=scope, scope_source="modelo:escopo-x")
        key = keys_of(p, context([p])).base
        out = decide(p, context([p], [decision(key, **auto)], scope_rules=SCOPE_RULES))
        assert (out.stage, out.status, out.reason) == (CODIFICAR, PriceState.RETIDO, reason)
    # a decisao do pacote (revisor com o PDF na frente) continua valendo
    out = decide(p, context([p], [decision(key, scope_final=FORA, note="seguro de frota", catalog_tipo="servico")], scope_rules=SCOPE_RULES))
    assert out.reason == "fora_escopo:seguro"


def test_classe_de_servico_em_item_que_e_compra_fica_dentro_sem_codigo():
    """"Comercializacao - Automovel" para um veiculo: o errado e o codigo, nao o escopo."""
    keys = package_keys("viatura", "Veiculo sedan zero km", None, None)
    found = ("servico", 77, "COMERCIALIZACAO - AUTOMOVEL", 5, "alta")
    assert automatic_decision(VIATURA, keys, found, CLASSES).scope_final == FORA
    assert automatic_decision(VIATURA, keys, found, CLASSES, item_scope="indefinido").scope_final == FORA
    d = automatic_decision(VIATURA, keys, found, CLASSES, item_scope="aquisicao")
    assert (d.scope_final, d.item_code, d.class_code) == (DENTRO, None, None) and "item de compra" in d.note


def test_decisao_automatica_sem_codigo_fica_retida():
    p = price()
    key = keys_of(p, context([p])).base
    d = decision(key, decided_by=BY_AUTOMATIC, item_code=None, code_confidence=None, note="sem classe no catalogo")
    out = decide(p, context([p], [d]))
    assert (out.stage, out.status, out.reason, out.detail) == (CODIFICAR, PriceState.RETIDO, "sem_codigo", "sem classe no catalogo")


def test_sem_arquivo_do_documento_nao_entra_e_contrato_pela_capa_usa_o_arquivo_principal():
    p = price()
    capa = [match(tipo="contrato", doc=CONTRATO, pdf=None, url=None, index=None, method="contrato:fornecedor")]
    ctx = context([p], matches=capa)
    key = keys_of(p, ctx).base
    d = decision(key, descricao_especifica="Veiculo Pick-up 4x4")
    out = decide(p, context([p], [d], matches=capa))
    assert (out.stage, out.status, out.reason) == (PRECOS, PriceState.RETIDO, "sem_arquivo")
    out = decide(p, context([p], [d], matches=capa, cover_link={CONTRATO: "https://pncp.gov.br/contrato/9"}))
    assert out.status == PriceState.PUBLICADO and out.row["link_pdf"].endswith("/9")
    assert out.row["warnings"] == ["contrato_derivado_de_ata"] and out.row["extracted_index"] is None
    assert out.row["fim_vigencia"] == date(2027, 7, 1)  # contrato sem vigencia na capa: assinatura + 1 ano


def test_preco_sem_casamento_diz_onde_parou():
    cases = [
        (dict(status=None), {}, (CASAR, PriceState.ANDANDO, None)),
        (dict(status=None), {"waiting_files": {COMPRA: (2, 0)}}, (PDFS, PriceState.ANDANDO, None)),
        (dict(status=FRACO), {"waiting_files": {COMPRA: (2, 2)}}, (PDFS, PriceState.ESPERANDO, None)),
        (dict(status=PENDENTE, reason=NO_DOCUMENT), {}, (PRECOS, PriceState.RETIDO, "sem_arquivo")),
        (dict(status=PENDENTE, reason=NO_DOCUMENT), {"listed_files": frozenset({COMPRA})}, (PDFS, PriceState.RETIDO, "documento_ilegivel")),
        (dict(status=PENDENTE, reason="fornecedor_ausente"), {}, (CASAR, PriceState.RETIDO, "nao_casou")),
        (dict(status=PENDENTE, reason="fornecedor_ausente"), {"open_for_model": frozenset({(COMPRA, 1, 1)})}, (CASAR, PriceState.ANDANDO, None)),
        (dict(status=FRACO), {}, (CASAR, PriceState.RETIDO, "casamento_fraco")),
        (dict(status=GRUPO), {}, (CASAR, PriceState.RETIDO, "casamento_fraco")),
        (dict(status="sem_par", reason="nao_consta"), {}, (CASAR, PriceState.RETIDO, "nao_casou")),
    ]  # fmt: skip
    for fields, changes, expected in cases:
        p = price(**fields)
        out = decide(p, context([p], matches=[], **changes))
        assert (out.stage, out.status, out.reason) == expected, (fields, changes)
        assert out.status != PriceState.RETIDO or out.reason  # retido nunca fica sem motivo


def test_casado_sem_ligacao_unica_e_retido():
    p = price()
    out = decide(p, context([p], matches=[]))
    assert (out.stage, out.status, out.reason) == (CASAR, PriceState.RETIDO, "nao_casou")


def test_ata_cancelada_depois_tira_o_preco_com_motivo():
    """Fase 2: a coleta incremental grava o cancelamento; o preco sai e diz por que."""
    p = price()
    key = keys_of(p, context([p])).base
    cancelled = dict(DOCUMENTS)
    cancelled[("ata", ATA)] = (*DOCUMENTS[("ata", ATA)], True)
    out = decide(p, context([p], [decision(key)], documents=cancelled))
    assert (out.stage, out.status, out.reason) == ("capas", PriceState.RETIDO, "documento_cancelado")
    assert out.row is None


def test_linha_do_pdf_na_exclusao_tira_o_preco_mesmo_com_decisao_de_outra_linha():
    """Fase 8: a decisao automatica vale por descricao e pode ter sido tomada olhando outra
    linha; a linha do PDF deste preco, se cai na exclusao da categoria, tira o preco. A
    decisao do pacote (revista item a item) manda."""
    p = price()
    trator = [match(pdf="TRATOR agricola 75 cv, tracao 4x4")]
    key = keys_of(p, context([p], matches=trator)).base
    for decisions in ([decision(key, decided_by=BY_AUTOMATIC)], []):
        out = decide(p, context([p], decisions, matches=trator))
        assert (out.stage, out.status, out.reason) == ("codificar", PriceState.RETIDO, "fora_escopo:outro")
        assert out.detail.startswith("linha do PDF na exclusao") and out.row is None
    assert decide(p, context([p], [decision(key)], matches=trator)).status == PriceState.PUBLICADO


def test_documento_do_proprio_fornecedor_vale_antes_do_de_outro():
    p = price()
    both = [
        match(method="fornecedor_outro+preco+numero+descricao"),
        match(tipo="contrato", doc=CONTRATO, url="https://pncp.gov.br/contrato/9", index=0),
    ]
    assert resolve(p, context([p], matches=both)).best[3] == "contrato"
    assert resolve(p, context([p], matches=both[:1])).best[3] == "ata"


def test_ata_cancelada_cede_o_lugar_ao_contrato_que_tambem_casou():
    p = price()
    both = [match(), match(tipo="contrato", doc=CONTRATO, url="https://pncp.gov.br/contrato/9", index=0)]
    cancelled = dict(DOCUMENTS)
    cancelled[("ata", ATA)] = (*DOCUMENTS[("ata", ATA)], True)
    cancelled[("contrato", CONTRATO)] = (*DOCUMENTS[("contrato", CONTRATO)], False)
    ctx = context([p], matches=both, documents=cancelled)
    found = resolve(p, ctx)
    assert found.best[3] == "contrato"
    out = decide(p, context([p], [decision(found.keys.base)], matches=both, documents=cancelled))
    assert out.status == PriceState.PUBLICADO
    assert out.row["documento_tipo"] == "contrato" and out.row["outros_pdfs"] in ("", None, [])


def test_filtro_de_preco_tira_o_que_esta_longe_da_mediana_da_classe():
    prices = [price(item=n, valor="100000") for n in range(1, 6)] + [price(item=6, valor="3000000"), price(item=7, valor="4000")]
    matches = [match(item=n) for n in range(1, 8)]
    ctx = context(prices, matches=matches)
    key = keys_of(prices[0], ctx).base
    outcomes = decide_all(prices, context(prices, [decision(key)], matches=matches))
    by_item = {o.price.numero_item: o for o in outcomes}
    assert [by_item[n].status for n in range(1, 6)] == [PriceState.PUBLICADO] * 5
    for n in (6, 7):
        assert (by_item[n].status, by_item[n].reason, by_item[n].row) == (PriceState.RETIDO, "preco_fora_da_faixa", None)
        assert "mediana" in by_item[n].detail


def test_filtro_de_preco_so_vale_em_classe_com_cinco_precos_e_tira_zerado_e_unidade_de_medida():
    prices = [price(item=1, valor="100000"), price(item=2, valor="3000000"), price(item=3, valor="0")]
    matches = [match(item=n) for n in (1, 2, 3)]
    key = keys_of(prices[0], context(prices, matches=matches)).base
    outcomes = decide_all(prices, context(prices, [decision(key)], matches=matches))
    assert [o.status for o in outcomes] == [PriceState.PUBLICADO, PriceState.PUBLICADO, PriceState.RETIDO]
    assert outcomes[2].detail == "preco zerado"
    noted = decide_all(prices[:1], context(prices[:1], [decision(key, note="preço por unidade de medida (g)")], matches=matches))
    assert noted[0].reason == "preco_fora_da_faixa" and "unidade de medida" in noted[0].detail


def test_virgula_deslocada_vale_o_lado_mais_perto_do_estimado():
    """Fase 8: F130 (PNCP 421.971.650, PDF e estimado 421.971,65) fica com o PDF; F133
    (PDF 1.612 lido de "161.200,00", PNCP e estimado perto de 161 mil) fica com o PNCP."""
    from decimal import Decimal as D

    from pncp_collector.publish_rules import M_PDF_UNIT, M_PRICE_CHECK, Price, comma_pdf_wins

    def best(pdf_unit, check="virgula_deslocada"):
        row = [None] * 16
        row[M_PRICE_CHECK], row[M_PDF_UNIT] = check, pdf_unit
        return row

    def offer(valor, estimado):
        return Price("c", 1, 1, "viatura", valor=D(valor), estimado=D(estimado) if estimado else None)

    assert comma_pdf_wins(offer("421971650", "421971.65"), best(421971.65))
    assert not comma_pdf_wins(offer("161200", "254530"), best(1612.0))
    assert not comma_pdf_wins(offer("161200", None), best(1612.0))  # sem estimado: o do PNCP
    assert not comma_pdf_wins(offer("421971650", "421971.65"), best(421971.65, check="diverge"))
