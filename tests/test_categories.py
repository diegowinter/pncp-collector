"""Carga das categorias de `categories/*.toml`. Sem banco."""

import csv
import re
import shutil
from pathlib import Path

import pytest

from pncp_collector import categories
from pncp_collector.categories import OUTROS, CategoryError

ROOT = Path(__file__).resolve().parents[1]


def test_carrega_todas_com_outros_por_ultimo():
    loaded = categories.load()
    assert len(loaded) == 16
    assert list(loaded)[-1] == OUTROS
    assert [c.order for c in loaded.values()] == sorted(c.order for c in loaded.values())
    for name, category in loaded.items():
        assert category.name == name
        assert len(category.config_hash) == 32


def test_criterio_junta_entra_e_nao_entra():
    loaded = categories.load()
    viatura = loaded["viatura"].criterion
    assert viatura.startswith("Veiculo motorizado completo")
    assert " NAO ENTRA: bicicleta" in viatura
    assert "NAO ENTRA" not in loaded[OUTROS].criterion
    assert categories.criteria() == {n: c.criterion for n, c in loaded.items()}


def test_peneira_e_a_uniao_dos_termos_das_categorias():
    pattern = categories.sieve_pattern()
    rx = re.compile(pattern.replace(r"\y", r"\b"), re.IGNORECASE)
    for texto in ("viatura policial", "pistola 9mm", "cameras corporais", "notebook i5", "drone"):
        assert rx.search(texto), texto
    assert not rx.search("arroz tipo 1")
    assert not categories.load()[OUTROS].sieve


def test_so_categoria_pequena_tem_regra_de_texto():
    assert set(categories.category_rules()) == {"camera_corporal"}
    name, accessory, generic = categories.category_rules()["camera_corporal"]
    assert name and accessory.startswith("^") and generic.startswith("^")


def test_grupos_da_capa_cobrem_todas_as_categorias_menos_outros():
    groups = categories.cover_groups()
    assert list(groups) == [
        "armamento", "vestuario_operacional", "viaturas", "ti_comunicacao", "drone_bicicleta", "servicos",
    ]
    cobertas = [c for meta in groups.values() for c in meta["categorias"]]
    assert sorted(cobertas) == sorted(set(categories.load()) - {OUTROS})
    assert groups["armamento"]["categorias"] == [
        "arma_fogo", "arma_nao_letal", "municao", "protecao_balistica",
    ]
    assert groups["viaturas"]["entra"] and groups["viaturas"]["nao_entra"]


def test_escopo_e_grupo_de_exportacao_das_ativas():
    loaded = categories.load()
    assert loaded["viatura"].export_group == "Viatura"
    assert loaded["viatura"].scope["min_estimated_price"] == 5000
    assert loaded["arma_nao_letal"].secondary_groups == ("Munição não letal",)
    assert loaded["camera_corporal"].nature == "ambos"
    assert loaded["servico_selecao"].nature == "servico"
    assert loaded["arma_fogo"].nature == "aquisicao"


def test_classes_do_catalogo_batem_com_o_csv_de_origem():
    """O TOML e a fonte; o CSV de docs/ e o registro de 29/11, com o nome das classes.
    Enquanto os dois existirem, nao podem divergir."""
    rows = categories.catalog_class_rows()
    do_toml = {(r["tipo"], r["class_code"]): (r["category"], r["confidence"]) for r in rows}
    assert len(do_toml) == len(rows), "classe repetida em duas categorias"
    with (ROOT / "docs" / "catalogo_classes_categorias.csv").open(encoding="utf-8") as handle:
        do_csv = {
            (r["tipo"], int(r["class_code"])): (r["category"], r["confidence"])
            for r in csv.DictReader(handle)
        }
    assert do_toml == do_csv


def _copia(tmp_path: Path) -> Path:
    target = tmp_path / "categories"
    shutil.copytree(categories.default_dir(), target)
    return target


def test_alvo_extra_so_na_arma_nao_letal():
    loaded = categories.load()
    target = loaded["arma_nao_letal"].target
    assert re.search(target["extra_pattern"].replace(r"\y", r"\b"), "Dispositivo SPARK", re.IGNORECASE)
    assert list(target["from_categories"]) == ["municao", "arma_fogo", "outros"]
    # fase 3: o lancador de 40 mm e o projetil de borracha ganham interesse pelo texto
    from pncp_collector import item_rules

    assert target["interest_pattern"]
    assert item_rules.forces_interest("Projétil não letal, corpo de borracha")
    assert item_rules.forces_interest("Lançador de granadas calibre 40mm")
    assert not item_rules.forces_interest("Projetor multimídia")
    assert all(not c.target for name, c in loaded.items() if name != "arma_nao_letal")


def test_alvo_invalido_e_recusado(tmp_path):
    folder = _copia(tmp_path)
    path = folder / "viatura.toml"
    original = path.read_text(encoding="utf-8")
    path.write_text(original + "\n[target]\nextra_pattern = 'viatura('\n", encoding="utf-8")
    with pytest.raises(CategoryError, match="viatura.toml.*regex invalida"):
        categories.load(folder)
    path.write_text(original + "\n[target]\noutra_coisa = 1\n", encoding="utf-8")
    with pytest.raises(CategoryError, match=r"\[target\]: campos desconhecidos"):
        categories.load(folder)


def test_arquivo_invalido_diz_qual_e_o_que(tmp_path):
    folder = _copia(tmp_path)
    path = folder / "viatura.toml"
    original = path.read_text(encoding="utf-8")

    path.write_text(original.replace('name = "viatura"', 'name = "viaturas"'), encoding="utf-8")
    with pytest.raises(CategoryError, match="viatura.toml.*difere do nome"):
        categories.load(folder)

    path.write_text(original.replace('cover_group = "viaturas"', 'cover_group = "frota"'), encoding="utf-8")
    with pytest.raises(CategoryError, match="cover_group 'frota'"):
        categories.load(folder)

    path.write_text("campo_novo = 1\n" + original, encoding="utf-8")
    with pytest.raises(CategoryError, match="campos desconhecidos"):
        categories.load(folder)

    path.write_text(original.replace("'viatura',", "'viatura(',"), encoding="utf-8")
    with pytest.raises(CategoryError, match="regex invalida"):
        categories.load(folder)


def test_categoria_nova_entra_so_com_o_arquivo(tmp_path):
    folder = _copia(tmp_path)
    (folder / "algema.toml").write_text(
        'name = "algema"\norder = 16\ncover_group = "armamento"\n\n'
        '[criterion]\nincludes = "Algema de aco."\nexcludes = "Chave avulsa."\n\n'
        "[sieve]\npatterns = ['algema']\n",
        encoding="utf-8",
    )
    outros = folder / "outros.toml"
    outros.write_text(outros.read_text(encoding="utf-8").replace("order = 16", "order = 17"), encoding="utf-8")
    loaded = categories.load(folder)
    assert list(loaded)[-2:] == ["algema", OUTROS]
    assert loaded["algema"].criterion == "Algema de aco. NAO ENTRA: Chave avulsa."
    assert "algema" in categories.sieve_pattern(folder).split("|")
    assert "algema" in categories.cover_groups(folder)["armamento"]["categorias"]


def test_regras_de_casamento_da_categoria(tmp_path):
    # fase 5: atributos que tem de bater (vale tambem para as categorias de onde a
    # categoria traz itens-alvo) e a faixa fora da qual o preco so sai conferido
    agree = categories.must_agree()
    assert agree["viatura"] == ("lugares",)
    assert agree["arma_nao_letal"] == agree["municao"] == ("calibre", "agente", "ativo_inerte", "capacidade")
    assert "camera_corporal" not in agree
    assert categories.price_bands() == {"viatura": (20000, 2000000)}
    folder = _copia(tmp_path)
    path = folder / "camera_corporal.toml"
    original = path.read_text(encoding="utf-8")
    path.write_text(original + "\n[matching]\nmust_agree = ['cor']\n", encoding="utf-8")
    with pytest.raises(CategoryError, match=r"must_agree: atributos desconhecidos"):
        categories.load(folder)
    path.write_text(original + "\n[matching]\nconfirm_below = 'dez'\n", encoding="utf-8")
    with pytest.raises(CategoryError, match=r"confirm_below: precisa ser numero"):
        categories.load(folder)
    path.write_text(original + "\n[matching]\noutra = 1\n", encoding="utf-8")
    with pytest.raises(CategoryError, match=r"\[matching\]: campos desconhecidos"):
        categories.load(folder)
