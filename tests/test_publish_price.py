"""Fase 5 do plano: o que a publicacao faz com a conferencia de preco e a confianca que o
casamento gravou em cada ligacao. Regras puras, sem banco."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from pncp_collector.match_rules import FRACO, WHY_ATTRIBUTE, WHY_OBJECT, WHY_PRICE
from pncp_collector.models import PriceState
from pncp_collector.publish_rules import CASAR, PRECOS, PUBLICAR, best_link, decide

from test_publish_rules import ATA, COMPRA, CONTRATO, DOCUMENTS, LINK, SCOPE_RULES, context, decision, keys_of, match, price

BANDS = {"viatura": (20000, 2000000)}


def graded(confidence="forte", check="igual", quantity="igual", pdf_unit=None, **fields):
    """Uma ligacao com os quatro campos da fase 5 no fim."""
    return (*match(**fields), confidence, check, quantity, pdf_unit)


def published(p, links, **changes):
    ctx = context([p], matches=links, **changes)
    key = keys_of(p, ctx).base
    return decide(p, context([p], [decision(key)], matches=links, **changes))


def test_documento_e_escolhido_por_confianca_depois_preco_igual_depois_a_ordem_antiga():
    ata = graded("media", "sem_preco_no_pdf")
    contrato = graded("forte", "igual", tipo="contrato", doc=CONTRATO)
    assert best_link([ata, contrato], DOCUMENTS)[4] == CONTRATO  # confianca vale antes de "ata primeiro"
    assert best_link([graded("media", "igual"), replace_doc(graded("media", "sem_preco_no_pdf"))], DOCUMENTS)[4] == ATA
    same = [graded("forte", "igual"), graded("forte", "igual", tipo="contrato", doc=CONTRATO)]
    assert best_link(same, DOCUMENTS)[4] == ATA  # empate: ata antes de contrato, como na entrega de 29/11
    assert best_link([match(), match(tipo="contrato", doc=CONTRATO)], DOCUMENTS)[4] == ATA  # ligacao sem os campos novos


def replace_doc(link):
    return (*link[:3], "contrato", CONTRATO, *link[5:])


def test_linha_publicada_leva_a_confianca_a_conferencia_e_os_avisos():
    p = replace(price(unidade="LOTE", descricao="Veiculo Pick-up 4x4 placa ABC1D23"), criterio="Maior desconto")
    out = published(p, [graded("media", "sem_preco_no_pdf", "diferente")], today=date(2028, 1, 1))
    assert out.status == PriceState.PUBLICADO
    assert (out.row["match_confidence"], out.row["price_check"]) == ("media", "sem_preco_no_pdf")
    assert out.row["warnings"] == [
        "sem_preco_no_pdf",
        "quantidade_diferente_do_pdf",
        "vigencia_encerrada",
        "unidade_incomum",
        "bem_identificado",
        "desconto_percentual",
    ]
    clean = published(price(), [graded()], today=date(2026, 12, 8))
    assert clean.row["warnings"] == [] and clean.row["match_confidence"] == "forte"


def test_total_como_unitario_publica_o_unitario_e_a_quantidade_do_pdf_com_aviso():
    p = replace(price(valor="5001010"), quantidade=Decimal("1"))
    link = (*match()[:10], 250000.5, 20.0, "media", "total_como_unitario", "diferente", Decimal("250000.5"))
    out = published(p, [link], price_bands=BANDS)
    assert out.status == PriceState.PUBLICADO  # 5 milhoes no PNCP, mas conferido e corrigido pelo PDF
    assert (out.row["valor_homologado"], out.row["quantidade"]) == (Decimal("250000.5"), Decimal("20"))
    assert "unitario_corrigido_pelo_pdf" in out.row["warnings"]


def test_valor_mensal_no_pdf_vira_locacao_salvo_na_categoria_que_quer_locacao():
    p = price(valor="36000")
    out = published(p, [graded("media", "mensal_x_n")], scope_rules=SCOPE_RULES)
    assert (out.stage, out.status, out.reason) == (CASAR, PriceState.RETIDO, "fora_escopo:locacao")
    # basta UMA ligacao dizer que e mensal, mesmo que a escolhida seja outra
    both = [graded("forte", "igual"), graded("media", "mensal_x_n", tipo="contrato", doc=CONTRATO)]
    assert published(p, both, scope_rules=SCOPE_RULES).reason == "fora_escopo:locacao"
    camera = price(category="camera_corporal", valor="36000")
    assert published(camera, [graded("media", "mensal_x_n")], scope_rules=SCOPE_RULES).reason != "fora_escopo:locacao"


def test_preco_fora_da_faixa_so_sai_se_foi_conferido_contra_o_pdf():
    cheap, dear = price(valor="18490"), price(valor="2240000")
    for p in (cheap, dear):
        held = published(p, [graded("media", "sem_preco_no_pdf")], price_bands=BANDS)
        assert (held.stage, held.status, held.reason) == (PUBLICAR, PriceState.RETIDO, "preco_fora_da_faixa")
        assert published(p, [graded("forte", "igual")], price_bands=BANDS).status == PriceState.PUBLICADO
    inside = published(price(), [graded("media", "sem_preco_no_pdf")], price_bands=BANDS)
    assert inside.status == PriceState.PUBLICADO
    other = published(price(category="arma_nao_letal", valor="40"), [graded("media", "sem_preco_no_pdf")], price_bands=BANDS)
    assert other.reason != "preco_fora_da_faixa"  # a faixa e da categoria


def test_resultado_de_fornecedor_que_nao_venceu_nao_e_publicado():
    loser = replace(price(), is_winner=False)
    out = published(loser, [graded()])
    assert (out.stage, out.status, out.reason) == (PRECOS, PriceState.RETIDO, "nao_vencedor")


def test_ligacao_fraca_fica_retida_com_o_motivo_dela():
    p = price(status=FRACO)
    cases = [
        ([WHY_PRICE, WHY_OBJECT], "preco_diverge"),
        ([WHY_OBJECT], "documento_nao_descreve_item"),
        ([WHY_ATTRIBUTE], "casamento_fraco"),
        ([], "casamento_fraco"),
    ]
    for reasons, expected in cases:
        out = decide(p, context([p], matches=[], weak={(COMPRA, 1, 1): reasons}))
        assert (out.stage, out.status, out.reason) == (CASAR, PriceState.RETIDO, expected), reasons
    # enquanto o modelo ainda vai olhar, o preco esta andando
    waiting = decide(p, context([p], matches=[], weak={(COMPRA, 1, 1): [WHY_PRICE]}, open_for_model=frozenset({(COMPRA, 1, 1)})))
    assert waiting.status == PriceState.ANDANDO and LINK


def test_texto_do_pdf_relido_herda_a_decisao_da_mesma_descricao():
    # a releitura do documento muda um pouco o texto da linha, e com ele a chave da
    # decisao; o item e o mesmo, entao vale a decisao de texto quase igual
    p = price()
    old = decision("chave-antiga", descricao_especifica="PICK-UP cabine dupla 4x4 diesel")
    reread = [graded(pdf="Pick-up, cabine dupla, 4x4, diesel, cor branca")]
    ctx = context([p], [old], matches=reread)
    assert decide(p, ctx).status == PriceState.ANDANDO  # sem o indice por descricao, espera o codigo
    from pncp_collector.publish_rules import decisions_by_description

    index = decisions_by_description([old])
    out = decide(p, context([p], [old], matches=reread, by_description=index))
    assert (out.status, out.description_key) == (PriceState.PUBLICADO, "chave-antiga")
    # texto que fala de outra coisa nao herda
    other = [graded(pdf="Caminhao basculante 6x4")]
    assert decide(p, context([p], [old], matches=other, by_description=index)).status == PriceState.ANDANDO
