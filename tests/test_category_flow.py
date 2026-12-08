"""Fase 7 do plano: o comando `categoria`, com banco de mentira. Sem rede."""

import io
from contextlib import contextmanager
from types import SimpleNamespace

from rich.console import Console

from pncp_collector import categories, category_flow
from pncp_collector.category_flow import CategoryFlow


class FakeRepo:
    def __init__(self):
        self.rows = {}
        self.verdicts = []
        self.sieve = [("drone x", "Drone X", 3, True), ("drone y", "Drone Y", 1, False)]

    def category_row(self, name, create=False):
        if name not in self.rows and create:
            self.rows[name] = SimpleNamespace(name=name, status="rascunho", progress={}, config_hash=None)
        return self.rows.get(name)

    def save_category(self, name, status=None, step=None, data=None, config_hash=None):
        row = self.category_row(name, create=True)
        if status is not None:
            row.status = status
        if step is not None:
            row.progress = {**row.progress, step: {**row.progress.get(step, {}), **(data or {})}}
        if config_hash is not None:
            row.config_hash = config_hash
        return row

    def sieve_descriptions(self, pattern):
        return self.sieve

    def labels_without_category(self, pattern, name, count_only=True):
        return 0

    def pending_labels(self, pattern):
        return 0

    def label_unit_cost(self, default):
        return default

    def category_labels(self, name, pattern, near=0.2):
        return [("drone x", "Drone X", "Aquisicao de drone", name, 0.97, "jev"), ("drone y", "Drone Y", "", "outros", 0.4, "jev")]

    def correct_labels(self, corrections, model):
        self.corrections = dict(corrections)
        return len(corrections)

    def label_state(self):
        return 100, None, {"radio_tatico": 60}

    def pilot_verdicts(self, name):
        return self.verdicts

    def save_pilot_verdicts(self, rows):
        self.verdicts = [dict(r) for r in rows]
        return len(rows)


def make(tmp_path, name="radio_tatico"):
    folder = tmp_path / "categories"
    folder.mkdir(exist_ok=True)
    for file in ("outros.toml", "_cover_groups.toml", "_scope.toml", "drone_rpas.toml"):
        (folder / file).write_bytes((categories.default_dir() / file).read_bytes())
    repo = FakeRepo()

    @contextmanager
    def factory():
        yield repo

    output = io.StringIO()
    context = SimpleNamespace(console=Console(file=output, width=200), config=SimpleNamespace(export_dir=str(tmp_path / "export"), item_interest_threshold=0.5, openrouter_api_key=None), repository_factory=factory)
    return CategoryFlow(name, context, directory=folder), repo, output


def test_criar_gera_o_arquivo_e_so_fecha_com_criterio_e_peneira(tmp_path):
    flow, repo, output = make(tmp_path)
    assert flow.run("rotular") == 1 and "criar" in output.getvalue()  # sem arquivo, nao rotula
    assert flow.run("criar") == 2 and "--grupo" in output.getvalue()
    assert flow.run("criar", grupo="ti_comunicacao") == 0
    loaded = categories.load(flow.directory)
    assert loaded["radio_tatico"].order == 1 and list(loaded)[-1] == "outros"
    assert repo.rows["radio_tatico"].status == "rascunho"
    assert flow.run("criar") == 0 and "falta preencher" in output.getvalue()
    assert "criar" not in repo.rows["radio_tatico"].progress
    text = flow.path.read_text(encoding="utf-8").replace("PREENCHER: o que entra na categoria", "Radio portatil digital").replace("patterns = [\n]", "patterns = ['r[aá]dios? port']")
    flow.path.write_text(text, encoding="utf-8")
    assert flow.run("criar") == 0
    closed = repo.rows["radio_tatico"].progress["criar"]
    assert closed["sieve_items"] == 4 and closed["sieve_descriptions"] == 2
    assert (flow.out_dir / "peneira_exemplos.csv").exists()


def test_criar_empurra_o_outros_quando_a_posicao_livre_e_a_dele(tmp_path):
    flow, _, _ = make(tmp_path)
    outros = flow.directory / "outros.toml"
    outros.write_text(outros.read_text(encoding="utf-8").replace("order = 16", "order = 1"), encoding="utf-8")
    drone = flow.directory / "drone_rpas.toml"
    drone.write_text(drone.read_text(encoding="utf-8").replace("order = 10", "order = 0"), encoding="utf-8")
    assert flow.run("criar", grupo="ti_comunicacao") == 0
    loaded = categories.load(flow.directory)
    assert loaded["radio_tatico"].order == 1 and loaded["outros"].order == 2


def test_rotular_mostra_a_estimativa_grava_o_csv_e_le_as_correcoes(tmp_path):
    flow, repo, output = make(tmp_path, "drone_rpas")
    repo.rows["drone_rpas"] = SimpleNamespace(name="drone_rpas", status="rascunho", progress={"criar": {"closed_at": "x"}}, config_hash=None)
    assert flow.run("rotular") == 0  # 1 descricao nova: mostra o custo e nao envia
    assert "Nada foi enviado" in output.getvalue() and not (flow.out_dir / "rotulos.csv").exists()
    repo.sieve = [row[:3] + (True,) for row in repo.sieve]
    assert flow.run("rotular") == 0
    path = flow.out_dir / "rotulos.csv"
    path.write_text(path.read_text(encoding="utf-8-sig").replace("outros;0.40;jev;", "outros;0.40;jev;drone_rpas"), encoding="utf-8-sig")
    assert flow.run("rotular", ler=True) == 0
    assert repo.corrections == {"drone y": "drone_rpas"} and repo.rows["drone_rpas"].status == "rotulada"
    path.write_text(path.read_text(encoding="utf-8-sig").replace(";drone_rpas\n", ";nao_existe\n", 1), encoding="utf-8-sig")
    assert flow.run("rotular", ler=True) == 2


def test_piloto_le_a_conferencia_e_ativar_respeita_a_meta(tmp_path):
    flow, repo, output = make(tmp_path, "drone_rpas")
    repo.rows["drone_rpas"] = SimpleNamespace(name="drone_rpas", status="piloto", progress={"catalogo": {"confirmed_at": "x"}}, config_hash=None)
    assert flow.run("ativar") == 1 and "nao foram conferidas" in output.getvalue()
    header = "id;compra_key;numero_item;sequencial_resultado;escopo;casamento;preco;codigo;enriquecida;linha;obs\n"
    flow.out_dir.mkdir(parents=True)
    (flow.out_dir / "linhas_conferencia.csv").write_text(header + "".join(f"P{n:03d};c{n};1;1;ok;{'ok' if n else 'errado'};ok;;;;\n" for n in range(5)), encoding="utf-8")
    assert flow.run("piloto", ler=True) == 0
    assert repo.rows["drone_rpas"].progress["piloto"]["essential"] == 0.8
    assert flow.run("ativar") == 1 and "80%" in output.getvalue()
    assert flow.run("ativar", sem_conferencia=True) == 0 and repo.rows["drone_rpas"].status == "ativa"
    assert flow.run("ativar") == 0 and "ja esta ativa" in output.getvalue()


def test_estimativa_do_piloto_e_votos_de_classe():
    state = {"unit_file": 0.002, "download": 100, "extract_weight": 15.0, "extract": 1, "sent_files": 0, "unit_request": 0.01, "open": 2, "unit_description": 0.001, "classify": 10}
    assert round(category_flow.pilot_estimate(state, 200, 100), 3) == round(0.002 * 115 + 0.01 * 52 + 0.001 * 60, 3)
    done = state | {"download": 0, "extract": 0, "extract_weight": 0.0}
    assert round(category_flow.pilot_estimate(done, 200, 100), 3) == round(0.01 * 2 + 0.001 * 10, 3)
    items = [("material", 1, 10, "VEICULO TELEGUIADO DRONE MULTIRROTOR CAMERA"), ("material", 2, 20, "CANETA ESFEROGRAFICA AZUL"), ("servico", 3, 30, "SERVICO DE FILMAGEM COM DRONE")]
    votes, examples = category_flow.class_votes(["Drone multirrotor com câmera 4K", "Parafuso sextavado"], items, {"material"})
    assert votes == [("material", 10), None] and examples[("material", 10)] == ["Drone multirrotor com câmera 4K"]
    desc, item = category_flow.attribute_shares(["Veiculo 1.0 flex 75 cv", "Veiculo"], ["AUTOMOVEL, POTENCIA: 75 CV"])
    assert desc["potencia"] == 0.5 and item["potencia"] == 1.0
