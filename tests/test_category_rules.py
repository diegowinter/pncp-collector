"""Fase 7 do plano: as regras puras do comando `categoria`. Sem rede e sem banco."""

import tomllib
from types import SimpleNamespace

import pytest

from pncp_collector import categories, category_rules as rules


def test_um_passo_nao_roda_se_o_anterior_nao_fechou():
    assert rules.blocked("criar", None, None, has_file=False) is None
    assert "criar" in rules.blocked("rotular", None, None, has_file=False)
    assert "criar" in rules.blocked("rotular", "rascunho", {}, has_file=True)
    assert rules.blocked("rotular", "rascunho", {"criar": {"closed_at": "x"}}) is None
    assert "rotular" in rules.blocked("treinar", "rascunho", {"criar": {"closed_at": "x"}})
    assert rules.blocked("treinar", "rotulada", {}) is None
    assert "treinar" in rules.blocked("catalogo", "rotulada", {})
    assert "catalogo" in rules.blocked("piloto", "treinada", {})
    assert rules.blocked("piloto", "treinada", {"catalogo": {"confirmed_at": "x"}}) is None
    assert "piloto" in rules.blocked("ativar", "treinada", {"catalogo": {"confirmed_at": "x"}})
    assert rules.blocked("ativar", "piloto", {}) is None
    assert "desconhecido" in rules.blocked("apagar", "ativa", {})


def test_o_estado_nunca_volta_atras_e_o_status_diz_o_proximo_passo():
    assert rules.advanced("rascunho", "rotular") == "rotulada"
    assert rules.advanced("ativa", "rotular") == "ativa"  # refazer um passo nao desativa
    assert rules.advanced("treinada", "catalogo") == "treinada"
    assert rules.advanced("treinada", "piloto") == "piloto"
    assert [rules.next_step(s, p) for s, p in (
        ("rascunho", {}),
        ("rascunho", {"criar": {"closed_at": "x"}}),
        ("rotulada", {}),
        ("treinada", {}),
        ("treinada", {"catalogo": {"confirmed_at": "x"}}),
        ("piloto", {}),
        ("ativa", {}),
    )] == ["criar", "rotular", "treinar", "catalogo", "piloto", "ativar", None]  # fmt: skip


def test_arquivo_modelo_passa_na_conferencia_mas_nao_fecha_o_criar(tmp_path):
    for name in ("outros.toml", "_cover_groups.toml", "_scope.toml"):
        (tmp_path / name).write_bytes((categories.default_dir() / name).read_bytes())
    (tmp_path / "radio_tatico.toml").write_text(rules.template("radio_tatico", 3, "ti_comunicacao"), encoding="utf-8")
    category = categories.load(tmp_path)["radio_tatico"]
    assert category.order == 3 and category.nature == "aquisicao" and category.rule is None
    assert len(rules.unfilled(category.includes, category.sieve)) == 2
    assert rules.unfilled("Radio portatil digital", ["radios? port"]) == []
    assert rules.valid_name("radio_tatico") and not rules.valid_name("Rádio") and not rules.valid_name("ab")
    assert rules.next_order({"a": 1, "b": 2, "c": 4, "outros": 16}) == 3
    assert rules.next_order({"a": 1, "outros": 2}) == 2  # quem cria empurra `outros`


def test_categoria_pequena_e_decidida_pela_regra_de_texto():
    assert rules.decider(20, has_rule=True).by == "regra"
    assert rules.decider(20, has_rule=False).by == "falta_regra"
    assert rules.decider(237, has_rule=False).by == "modelo"
    assert rules.decider(237, has_rule=True).by == "regra"  # o arquivo manda; a nota avisa que ja da para tirar


def test_modelo_novo_so_entra_se_nada_piora():
    before = ["viatura"] * 200 + ["outros"] * 50 + ["drone_rpas"] * 10
    same = rules.train_gate(before, list(before), ["viatura"], 0.9567, 0.9567)
    assert same.ok and same.moves["viatura"] == (200, 0, 0)
    after = ["viatura"] * 197 + ["outros"] * 3 + ["outros"] * 45 + ["radio"] * 5 + ["drone_rpas"] * 10
    lost = rules.train_gate(before, after, ["viatura"], 0.9567, 0.9600)
    assert not lost.ok and "viatura" in lost.reasons[0]  # 3 de 200 = 1,5%
    assert lost.moves["radio"] == (0, 0, 5) and lost.moves["outros"] == (50, 5, 3)
    assert rules.train_gate(before, after, ["drone_rpas"], 0.9567, 0.9600).ok  # so as ativas travam
    worse = rules.train_gate(before, list(before), ["viatura"], 0.9567, 0.95)
    assert not worse.ok and "conferencia humana" in worse.reasons[0]


def test_proposta_de_classes_atributos_e_tipos():
    votes = [("material", 16741)] * 80 + [("material", 99)] * 12 + [("material", 7)] * 3 + [None] * 5
    ranked = rules.rank_classes(votes, {("material", 16741): "VEÍCULOS TELEGUIADOS", ("material", 99): "CÂMERA"}, {("material", 99): ["a", "b", "c", "d"]})
    assert [(v.class_code, round(v.share, 2)) for v in ranked] == [(16741, 0.8), (99, 0.12)]
    assert ranked[1].examples == ("a", "b", "c")
    assert rules.propose_attributes({"potencia": 0.4, "lugares": 0.3, "cambio": 0.02}, {"potencia": 0.5, "lugares": 0.01}) == ["potencia"]
    assert rules.propose_types("drone_rpas", [(16741, "VEÍCULOS TELEGUIADOS")]) == ([{"name": "drone_rpas", "label": "Drone rpas"}], "drone_rpas")
    types, fallback = rules.propose_types("protecao_balistica", [(4452, "CAPACETE MILITAR"), (1431, "COLETE PROVA TIRO")])
    assert [t["name"] for t in types] == ["capacete_militar", "colete_prova_tiro", "protecao_balistica_outro"]
    assert fallback == "protecao_balistica_outro" and types[0]["classes"] == [4452]


TOML = '''name = "drone_rpas"
order = 10

[criterion]
includes = "Drone"

[catalog]
# classes avaliadas em 2026-11-29
classes = [
    { tipo = "material", class_code = 16741, confidence = "media" },
]

[scope]
nature = "aquisicao"
'''


def test_proposta_entra_no_arquivo_sem_mexer_no_que_ja_esta_escrito():
    types, fallback = rules.propose_types("drone_rpas", [(16741, "VEÍCULOS TELEGUIADOS")])
    out = rules.catalog_toml(TOML, [{"tipo": "material", "class_code": 5, "name": "X"}], ["potencia"], types, fallback, "2026-12-08")
    data = tomllib.loads(out)
    assert data["catalog"]["classes"] == [{"tipo": "material", "class_code": 16741, "confidence": "media"}]  # ja havia: fica
    assert data["catalog"]["attributes"] == ["potencia"] and data["catalog"]["comparison_fallback"] == "drone_rpas"
    assert data["comparison_types"] == [{"name": "drone_rpas", "label": "Drone rpas"}]
    assert data["scope"] == {"nature": "aquisicao"} and out.startswith(TOML[: TOML.index("[catalog]")])
    assert rules.catalog_toml(out, [], ["cambio"], types, fallback, "2026-12-09") == out  # nada falta: nada muda
    bare = rules.catalog_toml('name = "x"\norder = 1\n', [{"tipo": "material", "class_code": 5, "name": "CINTO"}], [], *rules.propose_types("x", [(5, "CINTO")]), "2026-12-08")
    assert tomllib.loads(bare)["catalog"] == {"classes": [{"tipo": "material", "class_code": 5, "confidence": "proposta"}], "comparison_fallback": "x"}


def _row(n, **extra):
    return {"compra_key": f"c{n}", "numero_item": n, "sequencial_resultado": 1, "descricao_especifica": f"Drone {n}", "warnings": ["a", "b"], **extra}


def test_sorteio_do_piloto_e_estavel_e_o_arquivo_de_conferencia_volta():
    keys = [f"c{n}" for n in range(500)]
    assert rules.pick(keys, 200) == rules.pick(reversed(keys), 200) and len(rules.pick(keys, 200)) == 200
    assert rules.pick(keys[:30], 200) == sorted(keys[:30])
    lines = rules.pilot_lines([_row(n, descricao_pncp="Drone") for n in range(150)])
    assert len(lines) == 100 and lines[0]["id"] == "P001" and lines[0]["avisos"] == "a, b" and lines[0]["escopo"] == ""
    text = rules.write_csv(lines, rules.PILOT_COLUMNS)
    assert rules.read_verdicts(text, "drone_rpas") == ([], [])  # nada conferido ainda
    for n, line in enumerate(lines[:10]):
        line.update(escopo="OK", casamento="ok", preco="ok" if n else "total_como_unitario", obs="um; dois")
    lines[10].update(escopo="ok")  # incompleta
    verdicts, problems = rules.read_verdicts("﻿" + rules.write_csv(lines, rules.PILOT_COLUMNS), "drone_rpas")
    assert len(verdicts) == 10 and len(problems) == 1 and "P011" in problems[0]
    first = verdicts[0]
    assert first["audit"] == "piloto:drone_rpas" and first["escopo"] == "ok" and first["preco"] == "total_como_unitario"
    assert first["codigo"] is None and first["obs"] == "um; dois" and isinstance(first["numero_item"], int)
    rates = rules.pilot_rates(verdicts)
    assert rates["total"] == 10 and rates["essential"] == pytest.approx(0.9) and rates["by"]["preco"] == pytest.approx(0.9)


def test_ativar_pede_as_linhas_conferidas():
    none = rules.pilot_rates([])
    assert "nao foram conferidas" in rules.activation_block("piloto", {}, none)
    assert rules.activation_block("piloto", {}, none, unchecked=True) is None
    assert rules.activation_block("ativa", {}, none) is None
    low = rules.pilot_rates([{"escopo": "ok", "casamento": "errado", "preco": "ok"}] * 2 + [{"escopo": "ok", "casamento": "ok", "preco": "ok"}] * 8)
    assert "80%" in rules.activation_block("piloto", {}, low)
    good = rules.pilot_rates([{"escopo": "ok", "casamento": "ok", "preco": "ok"}] * 9 + [{"escopo": "fora", "casamento": "ok", "preco": "ok"}])
    assert rules.activation_block("piloto", {}, good) is None


def test_funil_do_piloto_conta_por_etapa_situacao_e_motivo():
    outcomes = [SimpleNamespace(stage="publicar", status="publicado", reason=None)] * 3 + [SimpleNamespace(stage="casar", status="retido", reason="nao_casou")]
    assert rules.funnel(outcomes) == [("publicar", "publicado", "", 3), ("casar", "retido", "nao_casou", 1)]
