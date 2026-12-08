"""Escopo do item (plano do pipeline, fase 3): regras puras, sem banco e sem rede."""

import pytest

from pncp_collector import categories, item_rules, scope_classifier, scope_rules
from pncp_collector.categories import CategoryError
from pncp_collector.scope_classifier import ScopeRow
from pncp_collector.scope_rules import (
    AQUISICAO,
    BY_FLOOR,
    BY_NATURE,
    BY_START,
    BY_TEXT,
    BY_OBJECT,
    BY_UNIT,
    INDEFINIDO,
    LOCACAO,
    NO_SIGNAL,
    OUTRO,
    PECA,
    SEGURO,
    SERVICO,
    ScopeModel,
    accepted_sql,
    accepts,
    build_rules,
    meta_tokens,
    model_scope,
)

GENERAL = {
    "units": {"locacao": ["mes", "meses", "diaria", "km", "hora"], "seguro": ["apolice"]},
    "starts": {"seguro": r"(contratacao de )?(seguros?\y|apolice)", "locacao": r"(servicos? de )?(locac|alugu)", "servico": r"servicos?\y|manutenc"},
}
CATEGORY_SCOPES = {
    "viatura": {
        "nature": "aquisicao",
        "object_nouns": "veiculo",
        "min_estimated_price": 5000,
        "starts": {"peca": r"(pneus?|kit)\y"},
        "contains": {"outro": r"\yplaca\W{0,3}[a-z]{3}\W?[0-9][a-z0-9][0-9]{2}\y"},
    },
    "camera_corporal": {"nature": "ambos"},
    "servico_selecao": {"nature": "servico"},
    "locacao_veiculo": {"nature": "locacao"},
}
RULES = build_rules(GENERAL, CATEGORY_SCOPES)


# --- regras de texto, de unidade e de preco ---------------------------------------------


def test_comeco_da_descricao_diz_a_natureza_mesmo_depois_de_numero_e_acento():
    assert RULES.rule("viatura", "01 - SEGURO total para veículo Gol", "UN", 90000) == (SEGURO, BY_START)
    assert RULES.rule("viatura", "Contratação de seguro de frota", "UN", None) == (SEGURO, BY_START)
    assert RULES.rule("viatura", "LOCAÇÃO de veículo tipo sedan", "UN", 90000) == (LOCACAO, BY_START)
    assert RULES.rule("viatura", "Serviço de locação de veículos", "UN", 90000) == (LOCACAO, BY_START)
    assert RULES.rule("viatura", "Manutenção preventiva de veículos", "UN", 90000) == (SERVICO, BY_START)
    # a regra da categoria vale junto com as gerais
    assert RULES.rule("viatura", "Pneu 175/70 R14 para veículo", "UN", 90000) == (PECA, BY_START)
    assert RULES.rule("outros", "Pneu 175/70 R14 para veículo", "UN", 90000) is None


def test_palavra_no_meio_da_descricao_nao_e_regra_de_comeco():
    # "com seguro incluso" e "sem locacao" no meio de uma compra de verdade nao derrubam
    assert RULES.rule("viatura", "Veículo sedan zero km, com seguro total incluso por 12 meses", "UN", 120000) is None
    assert RULES.rule("viatura", "Veículo novo, vedada a locação", "Unidade", 120000) is None


def test_placa_identifica_bem_que_ja_existe():
    assert RULES.rule("viatura", "Fiat Mobi Like 2021/2022 PLACA: RHS3C18", "UN", 90000) == (OUTRO, BY_TEXT)
    assert RULES.rule("viatura", "Veículo com placa oficial e emplacamento", "UN", 90000) is None
    assert RULES.rule("camera_corporal", "camera placa ABC1D23", "UN", 900) is None


def test_unidade_de_tempo_e_distancia_e_locacao_em_palavra_inteira():
    for unit in ("Mês", "MESES", "Diárias", "valor por km rodado", "HORA", "1,00 MES"):
        assert RULES.rule("viatura", "Veículo tipo van", unit, 90000) == (LOCACAO, BY_UNIT), unit
    for unit in ("UNIDADE", "Mesa", "un", None, "KIT", "Unidades"):
        assert RULES.rule("viatura", "Veículo tipo van", unit, 90000) is None, unit
    assert RULES.rule("viatura", "Veículo tipo van", "APÓLICE", 90000) == (SEGURO, BY_UNIT)
    # o texto mais especifico vale antes da unidade: seguro mensal e seguro
    assert RULES.rule("viatura", "Seguro de veículo", "Mês", 300) == (SEGURO, BY_START)


def test_piso_de_preco_estimado_so_na_categoria_que_tem_piso():
    assert RULES.rule("viatura", "Veículo tipo passeio", "UN", 4999.99) == (OUTRO, BY_FLOOR)
    assert RULES.rule("viatura", "Veículo tipo passeio", "UN", 5000) is None
    # sem preco (orcamento sigiloso) ou zerado: o piso nao fala
    assert RULES.rule("viatura", "Veículo tipo passeio", "UN", None) is None
    assert RULES.rule("viatura", "Veículo tipo passeio", "UN", 0) is None
    assert RULES.rule("camera_corporal", "Câmera corporal", "UN", 900) is None
    assert RULES.below_floor("viatura", 1500.0) and not RULES.below_floor("viatura", 80000.0)
    assert not RULES.below_floor("camera_corporal", 10.0) and not RULES.below_floor("viatura", None)


# --- a decisao inteira ------------------------------------------------------------------

MODEL = ScopeModel("escopo-x", (AQUISICAO, LOCACAO, SEGURO), {"viatura": (0.5, 0.2)})


def test_regra_vale_antes_do_modelo_e_o_modelo_so_onde_cobre():
    proba = (0.9, 0.05, 0.05)
    assert RULES.decide("viatura", "Seguro de veículo", "UN", 90000, proba, MODEL) == (SEGURO, BY_START)
    assert RULES.decide("viatura", "Veículo sedan", "UN", 90000, proba, MODEL) == (AQUISICAO, "modelo:escopo-x")
    # categoria que o modelo nao cobre: sem regra, fica indefinido (e segue para o PDF)
    assert RULES.decide("camera_corporal", "Câmera corporal", "UN", 900, proba, MODEL) == (INDEFINIDO, NO_SIGNAL)
    assert RULES.decide("outros", "Arroz", "KG", 5, None, None) == (INDEFINIDO, NO_SIGNAL)
    # categoria que e servico por natureza
    assert RULES.decide("servico_selecao", "Concurso publico", "UN", 100, None, None) == (SERVICO, BY_NATURE)


def test_modelo_tem_faixa_de_duvida_que_nao_descarta():
    classes = (AQUISICAO, LOCACAO, SEGURO)
    assert model_scope((0.70, 0.20, 0.10), classes, 0.5, 0.2) == AQUISICAO
    assert model_scope((0.35, 0.60, 0.05), classes, 0.5, 0.2) == INDEFINIDO
    assert model_scope((0.10, 0.25, 0.65), classes, 0.5, 0.2) == SEGURO
    assert model_scope((0.10, 0.65, 0.25), classes, 0.5, 0.2) == LOCACAO


def test_categoria_diz_a_natureza_que_quer_e_nada_e_descartado_na_duvida():
    assert accepts("aquisicao", AQUISICAO) and not accepts("aquisicao", LOCACAO)
    assert accepts("locacao", LOCACAO) and not accepts("locacao", AQUISICAO)
    assert accepts("ambos", LOCACAO) and accepts("ambos", AQUISICAO) and not accepts("ambos", SEGURO)
    assert all(accepts("servico", scope) for scope in scope_rules.SCOPES)
    for nature in scope_rules.NATURES:
        assert accepts(nature, INDEFINIDO) and accepts(nature, None)


def test_filtro_em_sql_diz_o_mesmo_que_o_de_python():
    natures = {name: RULES.nature(name) for name in CATEGORY_SCOPES}
    sql = accepted_sql("i", natures)
    assert "i.predicted_scope is null" in sql and "i.predicted_scope = 'indefinido'" in sql
    assert "i.predicted_category in ('servico_selecao')" in sql
    assert "(i.predicted_scope = 'aquisicao' and i.predicted_category not in ('locacao_veiculo'))" in sql
    assert "(i.predicted_scope = 'locacao' and i.predicted_category in ('camera_corporal', 'locacao_veiculo'))" in sql
    # sem categoria de locacao nem de servico, sobra o caso comum
    assert accepted_sql("itens", {"viatura": "aquisicao"}) == (
        "(itens.predicted_scope is null or itens.predicted_scope = 'indefinido' or itens.predicted_scope = 'aquisicao')"
    )


def test_campos_viram_palavras_para_o_modelo():
    assert meta_tokens("viatura", "Mês", 3500.0, "S") == "cat_viatura un_mes ms_s preco_1k_5k"
    assert meta_tokens("viatura", None, None, None) == "cat_viatura un_vazia ms_x preco_sem"
    assert meta_tokens(None, "UNIDADE (UN)", 250000, "M") == "cat_nenhuma un_unidade un_un ms_m preco_ge200k"


def test_arquivo_invalido_e_recusado_com_o_nome_do_campo():
    with pytest.raises(ValueError, match="escopo desconhecido"):
        build_rules({"units": {"aquisicao": ["un"]}}, {})
    with pytest.raises(ValueError, match="nature"):
        build_rules({}, {"x": {"nature": "compra"}})
    with pytest.raises(ValueError, match="campos desconhecidos"):
        build_rules({}, {"x": {"rental_units": ["mes"]}})
    with pytest.raises(ValueError, match="regex invalida"):
        build_rules({}, {"x": {"starts": {"peca": "pneu("}}})
    with pytest.raises(ValueError, match="min_estimated_price"):
        build_rules({}, {"x": {"min_estimated_price": -1}})
    assert build_rules(GENERAL, CATEGORY_SCOPES).signature == RULES.signature
    assert build_rules(GENERAL, CATEGORY_SCOPES | {"viatura": {"nature": "ambos"}}).signature != RULES.signature


# --- os arquivos de verdade ---------------------------------------------------------------


def test_regras_dos_arquivos_de_categoria_carregam_e_marcam_sem_descartar():
    rules = categories.scope()
    assert rules.nature("viatura") == "aquisicao" and rules.nature("camera_corporal") == "ambos"
    assert rules.nature("servico_selecao") == "servico" and rules.nature("outros") == "aquisicao"
    assert rules.rule("viatura", "Locação de veículo com motorista", "Mês", 9000) == (LOCACAO, BY_START)
    assert rules.rule("viatura", "Veículo tipo picape cabine dupla", "Diária", 450) == (LOCACAO, BY_UNIT)
    assert rules.rule("viatura", "VEÍCULO VW GOL 1.0 PLACA:BEX1F43", "(SERVIÇO)", 2295.85) == (OUTRO, BY_TEXT)
    assert rules.rule("viatura", "Veículo sedan zero km, flex, 4 portas", "UN", 117858.33) is None
    assert rules.rule("viatura", "Serviço de transporte escolar", "km", 9.5) == (SERVICO, BY_START)
    assert rules.rule("arma_nao_letal", "Porta tonfa em polímero", "UN", 35.0) == (PECA, BY_START)
    assert rules.rule("arma_nao_letal", "Espargidor de agente OC, 70 g", "UN", 35.0) is None
    # a unidade "servico" nao e regra: onibus de 940 mil veio com ela preenchida errado
    assert rules.rule("viatura", "Ônibus, 47 lugares", "SERVIÇO (SV)", 940259.6) is None


def test_objeto_da_compra_so_decide_quando_o_item_nao_diz_nada_e_nao_ha_compra_no_texto():
    rules = categories.scope()
    rental = "Registro de preços para futura contratação de empresa especializada na locação de veículos para as secretarias"
    assert rules.rule("viatura", "Veículo pick-up cabine dupla", "UN", 162000, rental) == (LOCACAO, BY_OBJECT)
    assert rules.rule("viatura", "Caminhão", "Unidade", 943999.92, "CONTRATAÇÃO DE JURÍDICA PARA PRESTAÇÃO DE SERVIÇO DE LOCAÇÃO DE VEÍCULOS PESADOS") == (
        LOCACAO,
        BY_OBJECT,
    )
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, "Contratação de seguro veicular para a frota") == (SEGURO, BY_OBJECT)
    # vale para qualquer categoria: a regra e geral
    assert rules.rule("drone_rpas", "Drone com câmera térmica", "UN", 90000, "Locação de drones para monitoramento") == (LOCACAO, BY_OBJECT)
    # so vale a locacao DO BEM da categoria; categoria sem `object_nouns` nao usa a regra
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, "Locação de imóvel para a sede da secretaria") is None
    assert rules.rule("vestuario_operacional", "Calça tática 6 bolsos", "UN", 173, "Locação de imóvel para servir como estadia") is None
    assert rules.rule("municao", "Munição 9mm para treinamento", "UN", 7.7, "Locação de estande para práticas de disparos") is None
    assert rules.rule("equip_ti", "Impressora multifuncional laser", "UN", 450, "Serviços de locação de impressoras para o legislativo") == (LOCACAO, BY_OBJECT)
    assert rules.rule("equip_ti", "Notebook", "UN", 5938, "Locação de espaço para sessão solene") is None
    # o item fala antes do objeto
    assert rules.rule("viatura", "Seguro total do veículo", "UN", 90000, rental) == (SEGURO, BY_START)
    # compra mista ou objeto de compra: a regra nao vale
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, "Locação e aquisição de veículos para a frota municipal") is None
    assert rules.rule("viatura", "Aquisição de veículo sedan", "UN", 90000, rental) is None
    # so o comeco do objeto conta
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, "Fornecimento de veículos zero km, vedada a locação") is None
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, "Veículos novos com seguro total incluso") is None
    assert rules.rule("viatura", "Veículo sedan", "UN", 90000, None) is None
    assert rules.decide("viatura", "Veículo sedan", "UN", 90000, objeto=rental) == (LOCACAO, BY_OBJECT)


def test_unidade_de_tempo_so_marca_locacao_em_categoria_que_pode_ser_alugada():
    rules = categories.scope()
    assert rules.rule("viatura", "Veículo tipo van", "Mês", 9000) == (LOCACAO, BY_UNIT)
    assert rules.rule("equip_ti", "Impressora multifuncional", "Mês", 300) == (LOCACAO, BY_UNIT)
    # balaclava com unidade "KM" e espargidor com unidade "MES": erro de preenchimento
    assert rules.rule("vestuario_operacional", "Balaclava de combate a incêndio", "KM", 214.17) is None
    assert rules.rule("arma_nao_letal", "Espargidor defensivo", "MES", 552.22) is None


def test_modelo_nao_tira_item_de_compra_cujo_objeto_e_aquisicao_do_bem():
    rules = categories.scope()
    model = ScopeModel("escopo-x", ("aquisicao", "locacao"), {"viatura": (0.5, 0.5)})
    out = (0.1, 0.9)
    buy = "Registro de preços para futura e eventual aquisição de veículos tipo ônibus e micro ônibus"
    assert rules.decide("viatura", "Ônibus fretamento 47 lugares", "UND", 1090566.67, out, model, buy) == (INDEFINIDO, "modelo:escopo-x")
    assert rules.decide("viatura", "Ônibus fretamento 47 lugares", "UND", 1090566.67, out, model, "Serviços diversos") == (LOCACAO, "modelo:escopo-x")
    assert rules.decide("viatura", "Ônibus", "UND", 1090566.67, out, model, "Aquisição de seguro para veículos da frota") == (LOCACAO, "modelo:escopo-x")
    assert rules.decide("viatura", "Ônibus", "UND", 1090566.67, (0.9, 0.1), model, buy) == (AQUISICAO, "modelo:escopo-x")


def test_exclusao_de_viatura_pega_maquina_depois_da_formula_de_abertura():
    for descricao in (
        "Aquisição de 01 (um) rolo compactador",
        "Viatura tipo quadriciclo",
        "Veículo - Tipo: Quadriciclo; Tração: 4 x 4",
        "(ID-145046) Trator agrícola, zero quilômetro",
        "Equipamento rodoviário tipo retroescavadeira",
        "Aquisição de 01 (uma) pá carregadeira 0 (zero) hora",
        "Tanque",
        "Carro maca simples",
        "Aeronave - tipo: helicóptero",
    ):
        assert item_rules.excluded("viatura", descricao), descricao
    for descricao in (
        "Caminhão trator 6x4",
        "Caminhão tanque pipa 10.000 litros",
        "Aquisição de 01 (um) veículo tipo sedan",
        "Viatura tipo SUV caracterizada",
        "Veículo tipo caminhão com caçamba basculante",
        "Motocicleta 160 cc",
        "Caçamba Volkswagen 24.280",
    ):
        assert not item_rules.excluded("viatura", descricao), descricao


def test_arquivo_de_escopo_invalido_e_recusado(tmp_path):
    import shutil

    folder = tmp_path / "categories"
    shutil.copytree(categories.default_dir(), folder)
    (folder / "_scope.toml").write_text("[units]\ncompra = ['un']\n", encoding="utf-8")
    with pytest.raises(CategoryError, match="_scope.toml"):
        categories.scope(folder)
    path = folder / "viatura.toml"
    path.write_text(path.read_text(encoding="utf-8").replace('nature = "aquisicao"', 'nature = "venda"'), encoding="utf-8")
    with pytest.raises(CategoryError, match="viatura.toml.*nature"):
        categories.load(folder)


def test_exclusao_por_texto_tira_da_categoria_so_o_que_abre_a_descricao():
    assert item_rules.excluded("viatura", "TRATOR agrícola 4x4 75 cv")
    assert item_rules.excluded("viatura", "Item 03 - Retroescavadeira nova")
    assert item_rules.excluded("viatura", "Reboque tipo carretinha")
    assert item_rules.excluded("viatura", "Triciclo elétrico de carga")
    assert not item_rules.excluded("viatura", "Caminhão trator 6x4, zero km")
    assert not item_rules.excluded("viatura", "Caminhão guincho plataforma com reboque")
    assert not item_rules.excluded("viatura", "Veículo tipo sedan")
    assert item_rules.excluded("arma_nao_letal", "Simulacro de pistola para treinamento")
    assert item_rules.excluded("arma_nao_letal", "SPRAY de silicone 300 ml")
    assert not item_rules.excluded("arma_nao_letal", "Spray de pimenta (OC) 50 g")
    # o nome de classe generico nao e excluido: so o PDF diz o que e
    assert not item_rules.excluded("arma_nao_letal", "Arma não letal")
    assert not item_rules.excluded("equip_ti", "Trator de dados")


def test_previsao_aplica_a_exclusao_e_o_interesse_por_texto():
    from pncp_collector.item_classifier import decide_prediction

    classes = ["arma_fogo", "outros", "viatura"]
    # o modelo escolheu viatura para um trator: vai para `outros`, sem interesse
    assert decide_prediction("trator agricola 75 cv", [0.02, 0.18, 0.80], classes, 1) == ("outros", 0.18, 0.0)
    # sem exclusao, vale o modelo
    category, confidence, interest = decide_prediction("veiculo tipo sedan", [0.02, 0.18, 0.80], classes, 1)
    assert (category, confidence) == ("viatura", 0.80) and interest == pytest.approx(0.82)
    # o projetil de borracha fica em `outros`, mas ganha interesse para chegar a ser alvo
    assert decide_prediction("projetil nao letal, corpo de borracha", [0.05, 0.90, 0.05], classes, 1) == ("outros", 0.90, 1.0)
    assert decide_prediction("lancador de granadas calibre 40 mm", [0.85, 0.10, 0.05], classes, 1) == ("arma_fogo", 0.85, 1.0)


# --- treino e medida ---------------------------------------------------------------------


def _row(label, split="treino", descricao="veiculo sedan", category="viatura", unidade="UN", estimado=90000.0):
    return ScopeRow(category, label, split, descricao, "aquisicao de veiculos", unidade, estimado, "M")


def test_treino_nao_usa_teste_nem_descricao_que_aparece_no_teste_nem_rotulo_sem_classe():
    rows = [
        _row("aquisicao", descricao="veiculo sedan"),
        _row("locacao", descricao="veiculo sedan mensal"),
        _row("aquisicao", split="teste", descricao="Veículo  PICAPE"),
        _row("aquisicao", descricao="veiculo picape"),  # a mesma descricao do teste
        _row("preco_baixo", descricao="veiculo barato"),
        _row("duvidoso", descricao="veiculo estranho"),
        _row("vago", descricao="veiculo"),
        _row("outro_bem", descricao="trator"),
    ]
    kept = scope_classifier.drop_unsafe_train(rows)
    assert [r.descricao for r in kept] == ["veiculo sedan", "veiculo sedan mensal", "veiculo", "trator"]
    # o modelo responde so a natureza: descricao vaga e trator sao compra
    assert {scope_classifier.LABEL_CLASS[r.label] for r in kept} == {AQUISICAO, LOCACAO}


def test_limiar_respeita_o_limite_de_compras_derrubadas():
    # 100 compras com nota de 0,01 a 1,00 e 50 nao-compras com nota baixa
    inside = [n / 100 for n in range(1, 101)] + [0.02] * 50
    is_true = [True] * 100 + [False] * 50
    in_model = [True] * 150
    none = [False] * 150
    threshold, caught = scope_classifier.choose_threshold(inside, is_true, in_model, none, max_false_drop=0.03)
    assert threshold == pytest.approx(0.04)  # derruba as 3 compras de nota 0,01 a 0,03
    assert sum(1 for p, t in zip(inside, is_true) if t and p < threshold) == 3 and caught == 1.0
    # as compras que as regras ja derrubaram gastam o mesmo limite
    by_rule = [True, True] + [False] * 148
    in_model = [False, False] + [True] * 148
    threshold, _ = scope_classifier.choose_threshold(inside, is_true, in_model, by_rule, max_false_drop=0.03)
    assert sum(1 for p, t, m in zip(inside, is_true, in_model) if t and m and p < threshold) == 1
    # limite ja estourado pelas regras: o modelo nao derruba nada
    by_rule = [True] * 5 + [False] * 145
    assert scope_classifier.choose_threshold(inside, is_true, [not r for r in by_rule], by_rule, 0.03) == (0.0, 0.0)
    # o limiar nunca passa de 0,5: acima disso o proprio modelo diz que e compra
    easy = [0.9] * 100 + [0.1] * 50
    assert scope_classifier.choose_threshold(easy, is_true, [True] * 150, none, 0.03)[0] == 0.5


def test_medida_conta_compra_entre_os_que_passam_e_compra_derrubada():
    outcomes = (
        [("viatura", "aquisicao", True)] * 90
        + [("viatura", "aquisicao", False)] * 2
        + [("viatura", "locacao", False)] * 60
        + [("viatura", "seguro", True)] * 10
        + [("viatura", "duvidoso", True)] * 5  # fica fora das duas contas
    )
    report = scope_classifier.scope_report(outcomes)["viatura"]
    assert report["n"] == 162 and report["kept"] == 100
    assert report["before_share"] == pytest.approx(92 / 162, abs=1e-4)
    assert report["purchase_share"] == 0.9
    assert (report["true"], report["true_dropped"], report["false_drop"]) == (92, 2, pytest.approx(0.0217, abs=1e-4))
    assert report["dropped_by_label"] == {"aquisicao": 2, "locacao": 60}


def test_cascata_marca_a_locacao_e_a_exclusao_tira_da_categoria():
    rules = categories.scope()
    rows = [
        _row("aquisicao", descricao="Veículo sedan zero km"),
        _row("locacao", descricao="Veículo sedan", unidade="Mês", estimado=6000.0),
        _row("outro_bem", descricao="Trator agrícola"),
        _row("preco_baixo", descricao="Veículo", estimado=900.0),
    ]
    items = [(r.category, r.descricao, r.objeto, r.unidade, r.estimado, r.material_ou_servico) for r in rows]
    assert [scope for scope, _ in scope_classifier.scopes_for(items, rules, None)] == [INDEFINIDO, LOCACAO, INDEFINIDO, OUTRO]
    assert [o[2] for o in scope_classifier.cascade(rows, rules, None, item_rules.excluded)] == [True, False, False, False]


def test_treino_pequeno_fecha_o_ciclo_e_mede_no_teste():
    """Treino de ponta a ponta num conjunto pequeno: as classes saem, o teste e medido."""
    rules = build_rules({}, {"viatura": {"nature": "aquisicao"}})
    buy = [f"veiculo {kind} zero km modelo {n}" for n in range(40) for kind in ("sedan", "picape", "van")]
    rent = [f"veiculo {kind} com motorista franquia mensal {n}" for n in range(40) for kind in ("sedan", "picape", "van")]
    rows = [_row("aquisicao", descricao=d) for d in buy[:100]] + [_row("locacao", descricao=d, estimado=7000.0) for d in rent[:100]]
    rows += [_row("aquisicao", "teste", d) for d in buy[100:]] + [_row("locacao", "teste", d, estimado=7000.0) for d in rent[100:]]
    model, stats = scope_classifier.train_scope(rows, rules, lambda *_: False, max_false_drop=0.02, folds=3)
    assert stats.labels_train == {AQUISICAO: 100, LOCACAO: 100} and stats.rows_test == 40
    # com 100 de cada lado a categoria nao e coberta (minimo 300): so as regras valem
    assert stats.thresholds == {} and "viatura" in stats.not_covered
    assert stats.test["viatura"]["purchase_share"] == 0.5 and stats.test["viatura"]["true_dropped"] == 0
    loaded = scope_classifier.as_scope_model(model, stats.model_id, {"viatura": {"accept_at": 0.5, "drop_below": 0.5}})
    report = scope_classifier.scope_report(scope_classifier.cascade([r for r in rows if r.split == "teste"], rules, loaded, lambda *_: False))
    assert report["viatura"]["purchase_share"] == 1.0 and report["viatura"]["true_dropped"] == 0


def test_contexto_exigido_marca_outro_quando_nem_item_nem_objeto_falam_de_seguranca():
    rules = categories.scope()
    by_context = (OUTRO, scope_rules.BY_CONTEXT)
    # bicicleta de premio escolar: nada no item nem no objeto
    assert rules.rule("bicicleta", "Bicicleta aro 26, 21 marchas", "UN", 900, "Aquisição de brindes para gincana escolar") == by_context
    # o objeto da compra traz o contexto
    assert rules.rule("bicicleta", "Bicicleta aro 29", "UN", 3500, "Aquisição de bicicletas para a Guarda Civil Municipal") is None
    # o proprio item traz o contexto
    assert rules.rule("bicicleta", "Bicicleta para ciclopatrulhamento, aro 29", "UN", 3500, "Aquisição de materiais") is None
    # `when`: em protecao balistica so o capacete precisa de contexto
    assert rules.rule("protecao_balistica", "Capacete aba frontal classe B", "UN", 40, "Aquisição de EPI") == by_context
    assert rules.rule("protecao_balistica", "Capacete anti tumulto com viseira", "UN", 900, "Aquisição de EPI") is None
    assert rules.rule("protecao_balistica", "Colete nível III-A", "UN", 2500, "Aquisição de EPI") is None
    # a regra do proprio item vale antes do contexto
    assert rules.rule("bicicleta", "Pneu para bicicleta aro 29", "UN", 80, "Aquisição de brindes") == (PECA, BY_START)


def test_contexto_mal_escrito_no_arquivo_da_erro():
    with pytest.raises(ValueError):
        build_rules(GENERAL, {"bicicleta": {"context": {"when": "bicicleta"}}})
    with pytest.raises(ValueError):
        build_rules(GENERAL, {"bicicleta": {"context": {"requires": "guarda", "outro": "x"}}})


def test_peca_e_servico_das_outras_classes_ficam_marcados():
    rules = categories.scope()
    assert rules.rule("drone_rpas", "BATERIA PARA DRONE DJI MINI 2", "UN", 1725, None) == (PECA, BY_START)
    assert rules.rule("drone_rpas", "Mapeamento com drone (etapa 02)", "SERVIÇO", 153.41, None) == (SERVICO, BY_START)
    assert rules.rule("drone_rpas", "Curso de operador de drone 40h", "UN", 12000, None) == (SERVICO, BY_START)
    assert rules.rule("drone_rpas", "Aeronave não tripulada (drone)", "UN", 30000, None) is None
    assert rules.rule("arma_fogo", "MOLA PARA ARMAS DE FOGO - ARMA: ESPINGARDA", "UN", 9.65, None) == (PECA, BY_START)
    assert rules.rule("arma_fogo", "Pistola calibre 9mm", "UN", 5000, None) is None
    assert rules.rule("municao", "PROJETIL .380 OGIVAL PINTADO 100 GRAINS", "UN", 0.37, None) == (PECA, BY_START)
    # nome de classe do catalogo usado para a municao completa: passa
    assert rules.rule("municao", "Projétil Munição Arma Fogo material: latão, calibre: .308", "UN", 12, None) is None
    assert item_rules.excluded("arma_fogo", "Pistola de pintura")
    assert item_rules.excluded("equip_ti", "Monitor computador")
    assert not item_rules.excluded("equip_ti", "Computador com monitor de 24 polegadas")
