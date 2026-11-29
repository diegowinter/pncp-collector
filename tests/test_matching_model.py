import json
from contextlib import contextmanager

from rich.console import Console

from pncp_collector.config import Settings
from pncp_collector.gemini import BatchState, GeminiResult
from pncp_collector.match_prompt import MATCH_PROMPT, build_requests, parse_answer
from pncp_collector.match_rules import FRACO, PENDENTE, UNIQUE, WEAK, Document, Offer
from pncp_collector.matching import ModelMatcher
from pncp_collector.models import ExtractionStatus

COMPRA = "00394429000100-1-000001/2025"
FORD, FIAT = "11111111000191", "22222222000191"


def offer(n, supplier=FORD, desc="Bieleta veiculo"):
    return Offer(COMPRA, n, 1, supplier, 2.0, 50.0, 100.0, desc)


def contrato(n, supplier=FORD, items=(), subject="Pecas para o veiculo Onix"):
    return Document("contrato", f"c{n}", 1, None, items, supplier, 900.0, None, subject)


OFFERS = [offer(18), offer(19, desc="Pivo veiculo")]
DOCS = [
    contrato(1, items=[{"desc": "Pecas conforme itens 18 e 19 do processo", "vt": 900.0}]),
    contrato(2, supplier=FIAT, items=[{"desc": "Bieleta veiculo", "vu": 50.0}]),
]
STATUS = {o.key: FRACO for o in OFFERS}


def test_pedido_so_leva_documento_de_fornecedor_compativel():
    (request,) = build_requests(COMPRA, OFFERS, DOCS, STATUS)
    body = request.prompt[len(MATCH_PROMPT) :]
    assert '"o": "o2"' in body and '"d": "d1"' in body and '"d": "d2"' not in body
    assert request.request_map == {"offers": [[18, 1], [19, 1]], "docs": [["contrato", "c1", 1]]}
    assert build_requests(COMPRA, OFFERS, [DOCS[1]], STATUS) == []  # nada a mostrar: nao envia


def test_ata_de_outro_fornecedor_so_vai_se_a_linha_parece_muito():
    ata = Document("ata", "a1", 1, FIAT, [{"desc": "Granada", "vu": 9.0}, {"desc": "Bieleta", "vu": 50.0}])
    (request,) = build_requests(COMPRA, OFFERS[:1], [ata], STATUS)
    assert '"i": 1' in request.prompt and '"i": 0' not in request.prompt.split("DOCUMENTOS:")[1]


def test_resposta_do_modelo_e_conferida():
    (request,) = build_requests(COMPRA, OFFERS, DOCS, STATUS)
    text = json.dumps(
        {
            "casamentos": [
                {"o": "o1", "d": "d1", "i": 0, "c": "alta"},
                {"o": "o1", "d": "d1", "i": 0, "c": "alta"},  # repetida
                {"o": "o2", "d": "d1", "i": None, "c": "baixa"},
                {"o": "o1", "d": "d1", "i": 7, "c": "alta"},  # linha que nao existe
                {"o": "o9", "d": "d1", "i": 0, "c": "alta"},  # preco que nao foi enviado
                {"o": "o1", "d": "d5", "i": 0, "c": "alta"},  # documento que nao foi enviado
            ],
            "sem_par": [{"o": "o2", "motivo": "nao_consta"}, {"o": "o1", "motivo": "nao_consta"}],
        }
    )
    answer = parse_answer(text, COMPRA, request.request_map, OFFERS, DOCS)
    # a linha cita "itens 18 e 19", mas nada objetivo confirma: fica fraco apesar do "alta"
    assert [(m.offer[1], m.extracted_index, m.method, m.kind) for m in answer.matches] == [
        (18, 0, "modelo:alta", WEAK),
        (19, None, "modelo:baixa", WEAK),
    ]
    # quem ficou com ligacao, mesmo fraca, nao entra em "nao consta"
    assert answer.confirmed == set() and answer.not_there == set() and answer.rejected == 3


def test_modelo_so_confirma_com_sinal_objetivo():
    docs = [contrato(1, items=[{"desc": "Bieleta dianteira", "vu": 50.0}, {"desc": "Bieleta veiculo", "vu": 71.0}])]
    request_map = {"offers": [[18, 1]], "docs": [["contrato", "c1", 1]]}

    def kinds(index):
        doc = docs
        text = json.dumps({"casamentos": [{"o": "o1", "d": "d1", "i": index, "c": "alta"}], "sem_par": []})
        return [(m.method, m.kind) for m in parse_answer(text, COMPRA, request_map, OFFERS, doc).matches]

    assert kinds(0) == [("modelo:alta+preco", UNIQUE)]
    assert kinds(1) == [("modelo:alta", WEAK)]  # preco 42% maior e descricao generica
    assert kinds(None) == [("modelo:alta", WEAK)]  # valor global nao confirma
    # preco igual sem outro sinal (linha de outro item do mesmo fornecedor) nao confirma
    docs = [contrato(1, items=[{"desc": "Argolas de acrilico", "vu": 50.0}])]
    assert kinds(0) == [("modelo:alta", WEAK)]


def test_modelo_nao_liga_contrato_de_outro_fornecedor():
    request_map = {"offers": [[18, 1]], "docs": [["contrato", "c2", 1]]}
    text = json.dumps({"casamentos": [{"o": "o1", "d": "d1", "i": 0, "c": "alta"}], "sem_par": []})
    answer = parse_answer(text, COMPRA, request_map, OFFERS, DOCS)
    assert answer.matches == [] and answer.rejected == 1


# --- a etapa, com banco e Gemini de mentira ----------------------------------------


class Repo:
    def __init__(self):
        self.requests, self.matches, self.status, self.runs = {}, [], dict(STATUS), []
        self.status[OFFERS[1].key] = PENDENTE

    def start_run(self, dataset):
        self.runs.append({})
        return 0

    def finish_run(self, run_id, stats):
        self.runs[run_id] = stats

    def commit(self):
        pass

    def rollback(self):
        pass

    def open_match_offers(self, compra_keys=None, max_attempts=None):
        sent = {key for (key, _), row in self.requests.items() if row["status"] != ExtractionStatus.ERRO}
        return {} if COMPRA in sent else {COMPRA: dict(self.status)}

    def match_inputs(self, min_interest, keys):
        return {COMPRA: OFFERS}, {COMPRA: DOCS}

    def match_request_attempts(self, keys):
        return {key: row["attempts"] for key, row in self.requests.items()}

    def upsert_match_requests(self, rows):
        for row in rows:
            key = (row["compra_key"], row["part"])
            self.requests[key] = self.requests.get(key, {}) | row

    def pending_match_batches(self):
        out = {}
        for key, row in self.requests.items():
            if row["status"] == ExtractionStatus.ENVIADO:
                out.setdefault(row["batch_name"], {})[key] = row["request_map"]
        return out

    def apply_model_matches(self, stage, matches, confirmed, not_there, final_status, final_reason):
        self.matches.extend(matches)
        for key in confirmed:
            self.status[key] = "casado"
        for key in not_there:
            if self.status[key] == PENDENTE:
                self.status[key] = final_status


class Gemini:
    def __init__(self, answer):
        self.answer, self.done, self.lines, self.deleted = answer, False, [], []

    def batch_text_request(self, prompt, schema, max_output_tokens=None):
        return {"prompt": prompt}

    def upload_jsonl(self, path, display_name):
        self.lines = [json.loads(line) for line in open(path, encoding="utf-8")]
        return "files/1"

    def create_batch(self, file_name, display_name):
        return "batches/x"

    def get_batch(self, name):
        raw = {"metadata": {"inputConfig": {"fileName": "files/1"}}}
        return BatchState(name, "X", self.done, "files/out" if self.done else None, None, raw)

    def batch_results(self, responses_file):
        for line in self.lines:
            yield line["key"], GeminiResult(self.answer, "m", "STOP", 1000, 100, 0, {}), None

    def delete_file(self, name):
        self.deleted.append(name)


@contextmanager
def _ctx(value):
    yield value


def test_etapa_envia_espera_e_grava(tmp_path):
    answer = json.dumps(
        {"casamentos": [{"o": "o1", "d": "d1", "i": 0, "c": "media"}], "sem_par": [{"o": "o2", "motivo": "nao_consta"}]}
    )
    repo, client = Repo(), Gemini(answer)
    matcher = ModelMatcher(
        Settings(files_dir=str(tmp_path), extraction_batch_poll_seconds=3),
        Console(quiet=True),
        repository_factory=lambda: _ctx(repo),
        client_factory=lambda _config: _ctx(client),
    )
    naps = []

    def sleep(seconds):
        naps.append(seconds)
        client.done = True

    stats = matcher.run(0.5, sleep=sleep)
    assert naps == [3] and client.lines[0]["key"] == f"{COMPRA}|0"
    assert (stats.requests, stats.answered, stats.confirmed, stats.not_there, stats.errors) == (1, 1, 0, 1, 0)
    assert repo.status == {OFFERS[0].key: FRACO, OFFERS[1].key: "sem_par"}
    assert [(m["numero_item"], m["method"], m["kind"]) for m in repo.matches] == [(18, "modelo:media", WEAK)]
    assert repo.requests[(COMPRA, 0)]["status"] == ExtractionStatus.OK and client.deleted == ["files/1"]
    assert matcher.run(0.5, sleep=sleep).requests == 0 and naps == [3]  # nada em aberto: nao envia de novo
