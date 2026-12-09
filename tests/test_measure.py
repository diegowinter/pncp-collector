"""`medir`: as taxas da auditoria B e os quatro casos de uma linha depois de uma mudanca
(docs/plano_pipeline/GABARITO.md, secao 4). Sem banco."""

import pytest

from pncp_collector.measure import QUESITOS, Verdict, b_rates, b_report

ALL_OK = {q: "ok" for q in QUESITOS}


def verdict(n, weight=1.0, **answers):
    return Verdict(("compra", n, 1), weight, ALL_OK | answers, documento_id=f"doc{n}", extracted_index=n, codigo="150070")


def row(n, **changes):
    return {"documento_id": f"doc{n}", "extracted_index": n, "codigo_catalogo": 150070} | changes


VERDICTS = [
    verdict(1, weight=10),
    verdict(2, weight=10, codigo="atributo_contraditorio"),
    verdict(3, weight=1, preco="diverge"),
    verdict(4, weight=1, casamento="errado", linha="suja"),
]


def test_taxas_sao_ponderadas_pelo_peso_do_estrato():
    rates = b_rates(VERDICTS)
    assert rates["sem_apontamento"] == pytest.approx(100 * 10 / 22)
    assert rates["sem_apontamento_bruto"] == pytest.approx(25.0)
    assert rates["essencial_ok"] == pytest.approx(100 * 20 / 22)
    assert rates["essencial_ok_bruto"] == pytest.approx(50.0)
    assert rates["preco_errado"] == pytest.approx(100 * 1 / 22)
    assert rates["codigo_contraditorio"] == pytest.approx(100 * 10 / 22)
    assert rates["casamento_errado"] == pytest.approx(100 * 1 / 22)
    assert b_rates([])["sem_apontamento"] is None


def test_tudo_publicado_e_igual_repete_o_ponto_de_partida():
    report = b_report(VERDICTS, {v.key: row(v.key[1]) for v in VERDICTS})
    assert (report.total, report.kept, report.changed, report.removed_right, report.removed_with_issue) == (4, 4, 0, 0, 0)
    assert report.rates == b_rates(VERDICTS)


def test_os_quatro_casos_depois_de_uma_mudanca():
    published = {
        VERDICTS[0].key: row(1),  # certa e igual: continua na conta
        VERDICTS[1].key: row(2, codigo_catalogo=999),  # so o codigo mudou: vale para casamento e preco, nao para codigo
        # VERDICTS[2] (preco diverge) saiu: problema resolvido
        VERDICTS[3].key: row(4),  # tinha problema e continua igual: continua
    }
    report = b_report(VERDICTS, published)
    assert (report.kept, report.changed, report.code_changed) == (3, 0, 1)
    assert (report.removed_with_issue, report.removed_right) == (1, 0)
    assert report.rates["casamento_errado"] == pytest.approx(100 * 1 / 21)
    assert report.rates["codigo_contraditorio"] == 0  # contada so nas 2 que mantiveram o codigo
    assert report.rates["sem_apontamento"] == pytest.approx(100 * 10 / 11)


def test_linha_certa_que_sai_conta_como_derrubada():
    published = {v.key: row(v.key[1]) for v in VERDICTS[2:]}
    report = b_report(VERDICTS, published)
    assert report.essential_right == 2  # as duas primeiras (codigo nao e essencial)
    assert report.removed_right == 2 and report.removed_with_issue == 0


def test_outra_linha_do_pdf_ou_outro_documento_e_mudanca():
    v = VERDICTS[0]
    assert b_report([v], {v.key: row(1, extracted_index=5)}).changed == 1
    assert b_report([v], {v.key: row(1, documento_id="outro")}).changed == 1
    other_code = b_report([v], {v.key: row(1, codigo_catalogo=None)})
    assert (other_code.changed, other_code.code_changed, other_code.kept) == (0, 1, 1)


def test_preco_corrigido_pelo_pdf_tambem_e_mudanca():
    # fase 5: a linha publicada com o unitario do PDF no lugar do preco do PNCP nao pode
    # herdar o veredito antigo de preco: vai para "a conferir"
    v = VERDICTS[2]
    assert b_report([v], {v.key: row(3, warnings=["unitario_corrigido_pelo_pdf"])}).changed == 1
    assert b_report([v], {v.key: row(3, warnings=["sem_uf"])}).kept == 1


def test_linha_de_b_que_mudou_sai_de_a_conferir_quando_ha_veredito_novo():
    from pncp_collector.measure import still_to_check

    published = {v.key: row(v.key[1]) for v in VERDICTS}
    published[("compra", 2, 1)] = row(2, extracted_index=99)  # outra linha do PDF
    published[("compra", 3, 1)] = row(3, documento_id="outro")  # outro documento
    del published[("compra", 4, 1)]  # saiu: nao conta como mudada
    assert still_to_check(VERDICTS, published, set()) == (2, 2)
    assert still_to_check(VERDICTS, published, {("compra", 2, 1)}) == (2, 1)
