import json
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from rich.console import Console

from pncp_collector.config import Settings
from pncp_collector.db import FileRow, sample_order
from pncp_collector.file_rules import EXTRACTION_PROMPT, EXTRACTION_SCHEMA
from pncp_collector.files import Fetched, FileDownloader, ItemExtractor, local_path
from pncp_collector.gemini import BatchState, GeminiClient, GeminiError, GeminiResult, generate_result
from pncp_collector.models import DownloadStatus, ExtractionStatus

PDF = b"%PDF-1.4 conteudo"


class MemoryRepo:
    """So o que a fase 6 usa do repositorio."""

    def __init__(self, rows):
        self.files = {r.key: r for r in rows}
        self.extractions = {}
        self.runs = []
        self.commits = 0

    def start_run(self, dataset):
        self.runs.append({"dataset": dataset})
        return len(self.runs) - 1

    def finish_run(self, run_id, stats):
        self.runs[run_id]["stats"] = stats

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks = getattr(self, "rollbacks", 0) + 1

    def select_files_to_download(
        self, min_interest, *, tipo=None, max_attempts=None, limit=None, refresh=False, sample=False, compra_keys=None
    ):
        self.compra_keys = compra_keys
        rows = [
            r
            for r in self.files.values()
            if (tipo is None or r.documento_tipo == tipo)
            and (
                refresh
                or r.download_status is None
                or (r.download_status == DownloadStatus.ERRO and (max_attempts is None or r.download_attempts < max_attempts))
            )
        ]
        if sample:
            rows.sort(key=sample_order)
        return rows[:limit] if limit is not None else rows

    def update_files(self, updates):
        for u in updates:
            key = (u["documento_tipo"], u["documento_id"], u["sequencial_documento"])
            fields = {k: v for k, v in u.items() if k in FileRow.__dataclass_fields__}
            self.files[key] = replace(self.files[key], **fields)
            self.last = getattr(self, "last", {}) | {key: u}

    def select_files_to_extract(self, *, tipo=None, max_attempts=None, limit=None, refresh=False, sample=False, only=None):
        """Como o repositorio de verdade: quem decide e `FileRow.route`."""
        rows = []
        for key, r in self.files.items():
            if r.download_status != DownloadStatus.OK or (only is not None and key not in only):
                continue
            done = self.extractions.get(key) or {}
            row = replace(
                r,
                extraction_attempts=done.get("attempts", 0),
                extraction_status=None if refresh else done.get("status"),
                extraction_error=done.get("error"),
                checks=done.get("checks"),
                size_bytes=r.size_bytes,
            )
            if row.route(max_attempts) is not None:
                rows.append(row)
        return rows[:limit] if limit is not None else rows

    def extraction_checks(self, keys):
        return {key: self.extractions[key]["checks"] for key in keys if self.extractions.get(key, {}).get("checks")}

    def upsert_file_extractions(self, records):
        for rec in records:
            key = (rec["documento_tipo"], rec["documento_id"], rec["sequencial_documento"])
            self.extractions[key] = self.extractions.get(key, {}) | rec

    def pending_batches(self):
        batches = {}
        for key, rec in self.extractions.items():
            if rec["status"] == ExtractionStatus.ENVIADO:
                batches.setdefault(rec["batch_name"], []).append(key)
        return batches


def row(n, tipo="contrato", **extra):
    return FileRow(tipo, f"0039442900010{n}-2-00000{n}/2025", 1, "Contrato", f"https://pncp/{n}", **extra)


@contextmanager
def _ctx(value):
    yield value


def build(cls, repo, client, tmp_path, **config):
    defaults = {"files_dir": str(tmp_path), "detail_concurrency": 2, "extraction_concurrency": 2}
    cfg = Settings(**(defaults | config))
    return cls(
        cfg,
        Console(quiet=True),
        repository_factory=lambda: _ctx(repo),
        client_factory=lambda _config: _ctx(client),
    )


# --- download -------------------------------------------------------------------


def test_download_grava_no_disco_e_guarda_a_chave_relativa(tmp_path):
    repo = MemoryRepo([row(1), row(2, tipo="ata")])
    answers = {
        "https://pncp/1": Fetched(PDF, "application/octet-stream", None),
        "https://pncp/2": Fetched(b"PK\x03\x04docx", None, 'attachment; filename="a.docx"'),
    }
    stats = build(FileDownloader, repo, answers.__getitem__, tmp_path).run(0.5)

    assert (stats.selected, stats.downloaded, stats.errors) == (2, 2, 0)
    assert stats.by_ext == {"pdf": 1, "docx": 1} and stats.bytes == len(PDF) + 8
    saved = repo.files[row(1).key]
    assert saved.download_status == DownloadStatus.OK and saved.file_ext == "pdf"
    assert saved.storage_key == "contrato/00394429000101/2-000001_2025/0001.pdf"
    assert not Path(saved.storage_key).is_absolute()
    assert (tmp_path / saved.storage_key).read_bytes() == PDF
    assert not list(tmp_path.rglob("*.part"))
    update = repo.last[row(1).key]
    assert update["size_bytes"] == len(PDF) and len(update["sha256"]) == 64
    assert repo.runs[0]["stats"]["downloaded"] == 2
    assert repo.compra_keys is None  # sem fatia: a base toda


def test_download_repassa_a_fatia_de_compras(tmp_path):
    repo = MemoryRepo([row(1)])
    fetch = {"https://pncp/1": Fetched(PDF, "application/pdf", None)}.__getitem__
    build(FileDownloader, repo, fetch, tmp_path).run(0.5, compra_keys=["00394429000101-1-000001/2025"])
    assert repo.compra_keys == ["00394429000101-1-000001/2025"]


def test_download_com_erro_registra_e_e_retomado_ate_o_limite(tmp_path):
    repo = MemoryRepo([row(1)])
    calls = []

    def fetch(url):
        calls.append(url)
        raise httpx.ConnectError("fora do ar")

    downloader = build(FileDownloader, repo, fetch, tmp_path, download_max_attempts=2)
    assert downloader.run(0.5).errors == 1
    saved = repo.files[row(1).key]
    assert saved.download_status == DownloadStatus.ERRO and saved.download_attempts == 1
    assert "ConnectError" in repo.last[row(1).key]["download_error"]

    downloader.run(0.5)
    assert downloader.run(0.5).selected == 0  # passou do limite de tentativas
    assert len(calls) == 2


def test_download_nao_repete_o_que_ja_baixou(tmp_path):
    repo = MemoryRepo([row(1)])
    calls = []

    def fetch(url):
        calls.append(url)
        return Fetched(PDF)

    downloader = build(FileDownloader, repo, fetch, tmp_path)
    downloader.run(0.5)
    assert downloader.run(0.5).selected == 0
    downloader.run(0.5, refresh=True)
    assert len(calls) == 2


# --- extracao -------------------------------------------------------------------


class FakeGemini:
    def __init__(self, answers):
        self.answers = answers
        self.seen = []

    def read_pdf(self, pdf, prompt, schema, max_output_tokens=None):
        self.caps = getattr(self, "caps", []) + [max_output_tokens]
        self.seen.append((pdf, prompt, schema))
        answer = self.answers[len(self.seen) - 1] if isinstance(self.answers, list) else self.answers
        if isinstance(answer, Exception):
            raise answer
        return GeminiResult(answer, "gemini-3.5-flash-lite", "completed", 1000, 200, 50, {"steps": []})


def downloaded(tmp_path, n, ext="pdf"):
    r = row(n, download_status=DownloadStatus.OK, file_ext=ext, storage_key=f"contrato/x/{n}/0001.{ext}")
    path = tmp_path / r.storage_key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PDF)
    return r


ITENS = json.dumps({"fornecedor": "11222333000181", "itens": [{"n": "1", "desc": "Colete", "vu": 10.5}]})


def test_extracao_grava_itens_tokens_e_custo(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2, ext="rar"), row(3)])
    client = FakeGemini(ITENS)
    stats = build(ItemExtractor, repo, client, tmp_path).run()

    assert client.seen == [(PDF, EXTRACTION_PROMPT, EXTRACTION_SCHEMA)]  # so o PDF baixado
    # o RAR nao vai ao Gemini: fica registrado como ilegivel, uma vez, sem custo
    assert (stats.selected, stats.extracted, stats.items, stats.errors) == (2, 2, 1, 0)
    unreadable = repo.extractions[row(2).key]
    assert (unreadable["status"], unreadable["empty_reason"], unreadable["item_count"]) == (ExtractionStatus.OK, "ilegivel", 0)
    assert unreadable["checks"]["unreadable"] == "formato_rar" and "input_tokens" not in unreadable
    assert build(ItemExtractor, repo, client, tmp_path).run().selected == 0
    assert (stats.input_tokens, stats.output_tokens, stats.thought_tokens) == (1000, 200, 50)
    assert stats.cost_usd == pytest.approx((1000 * 0.30 + 250 * 2.5) / 1e6)
    rec = repo.extractions[row(1).key]
    assert rec["status"] == ExtractionStatus.OK and rec["supplier_ni"] == "11222333000181"
    assert rec["items"][0]["desc"] == "Colete" and rec["item_count"] == 1
    assert rec["raw"] == {"steps": []} and rec["model"] == "gemini-3.5-flash-lite"


def test_extracao_resposta_ruim_vira_erro_mas_conta_o_custo(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1)])
    extractor = build(ItemExtractor, repo, FakeGemini("nao e json"), tmp_path, extraction_max_attempts=2)
    stats = extractor.run()
    rec = repo.extractions[row(1).key]
    assert stats.errors == 1 and stats.cost_usd > 0
    assert rec["status"] == ExtractionStatus.ERRO and rec["input_tokens"] == 1000 and rec["attempts"] == 1

    extractor.run()
    assert repo.extractions[row(1).key]["attempts"] == 2
    assert extractor.run().selected == 0


def test_extracao_falha_da_api_e_documento_sem_itens(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2)])
    vazio = '{"itens": [], "sem_itens": "so_valor_global", "valor_global": 686000}'
    client = FakeGemini([GeminiError(400, "pdf invalido"), vazio])
    stats = build(ItemExtractor, repo, client, tmp_path, extraction_concurrency=1).run()
    assert (stats.errors, stats.extracted, stats.without_items) == (1, 1, 1)
    assert stats.empty_reasons == {"so_valor_global": 1}
    assert repo.extractions[row(2).key]["empty_reason"] == "so_valor_global"
    assert repo.extractions[row(2).key]["global_value"] == Decimal("686000.00")
    assert "input_tokens" not in repo.extractions[row(1).key]
    assert repo.extractions[row(2).key]["item_count"] == 0


def test_extracao_para_no_teto_de_gasto(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, n) for n in range(1, 6)])
    client = FakeGemini(ITENS)
    stats = build(
        ItemExtractor, repo, client, tmp_path, extraction_concurrency=1, extraction_max_cost_usd=0.001
    ).run()
    assert stats.cost_cap_reached and 0 < len(client.seen) < 5
    assert repo.runs[0]["stats"]["cost_cap_reached"] is True


def test_local_path_junta_a_raiz_com_a_chave(tmp_path):
    cfg = Settings(files_dir=str(tmp_path))
    assert local_path(cfg, "ata/1/2/0001.pdf") == tmp_path / "ata" / "1" / "2" / "0001.pdf"


# --- cliente do Gemini ----------------------------------------------------------


def test_gemini_monta_o_pedido_e_le_a_resposta():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "steps": [
                    {"type": "thought", "content": [{"type": "text", "text": "pensando"}]},
                    {"type": "model_output", "content": [{"type": "text", "text": '{"itens": []}'}]},
                ],
                "usage": {"total_input_tokens": 1500, "total_output_tokens": 8, "total_thought_tokens": 3},
            },
        )

    with GeminiClient("chave", resolution="low", transport=httpx.MockTransport(handler)) as client:
        result = client.read_pdf(PDF, "liste", {"type": "object"})

    assert seen["url"].endswith("/v1beta/interactions")
    assert seen["headers"]["x-goog-api-key"] == "chave"
    body = seen["body"]
    assert body["model"] == "gemini-3.5-flash-lite" and body["store"] is False
    assert body["input"][0]["type"] == "document" and body["input"][0]["resolution"] == "low"
    assert body["input"][0]["mime_type"] == "application/pdf"
    assert body["input"][1] == {"type": "text", "text": "liste"}
    assert body["response_format"]["schema"] == {"type": "object"}
    assert body["generation_config"]["thinking_level"] == "minimal"
    assert result.text == '{"itens": []}'
    assert (result.input_tokens, result.output_tokens, result.thought_tokens) == (1500, 8, 3)


def test_gemini_erro_definitivo_e_sem_chave():
    with pytest.raises(GeminiError):
        GeminiClient("")
    transport = httpx.MockTransport(lambda request: httpx.Response(400, text="pdf ruim"))
    with GeminiClient("chave", transport=transport) as client:
        with pytest.raises(GeminiError) as info:
            client.read_pdf(PDF, "x", {})
    assert info.value.status_code == 400


def test_gemini_upload_que_cai_recomeca_em_sessao_nova(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/upload/v1beta/files":
            n = calls.count("/upload/v1beta/files")
            return httpx.Response(200, headers={"x-goog-upload-url": f"https://up.test/sessao{n}"})
        if request.url.path == "/sessao1":
            raise httpx.WriteError("conexao caiu")
        return httpx.Response(200, json={"file": {"name": "files/ok"}})

    path = tmp_path / "pedidos.jsonl"
    path.write_text("{}", encoding="utf-8")
    with GeminiClient("chave", transport=httpx.MockTransport(handler)) as client:
        client._sleep = lambda attempt: None
        assert client.upload_jsonl(path, "x") == "files/ok"
    assert calls == ["/upload/v1beta/files", "/sessao1", "/upload/v1beta/files", "/sessao2"]


# --- modo de lote ---------------------------------------------------------------


class FakeBatchGemini:
    """Guarda o JSONL enviado e devolve as respostas que o teste mandar."""

    def __init__(self, done=True, answers=None, state_error=None):
        self.done, self.answers, self.state_error = done, answers or {}, state_error
        self.lines, self.caps = [], []

    def batch_request(self, pdf, prompt, schema, max_output_tokens=None):
        self.caps.append(max_output_tokens)
        return {"pdf": len(pdf)}

    def upload_jsonl(self, path, display_name):
        self.lines = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
        return "files/1"

    def create_batch(self, file_name, display_name):
        self.remote = {file_name: display_name}
        return "batches/abc"

    def get_batch(self, name):
        ok = self.done and not self.state_error
        raw = {"metadata": {"inputConfig": {"fileName": "files/1"}}}
        return BatchState(name, "X", self.done, "files/out" if ok else None, self.state_error, raw)

    def list_files(self):
        return [{"name": name, "displayName": display} for name, display in getattr(self, "remote", {}).items()]

    def delete_file(self, name):
        self.remote.pop(name, None)
        self.deleted = getattr(self, "deleted", []) + [name]

    def batch_results(self, responses_file):
        for line in self.lines:
            answer = self.answers.get(line["key"], ITENS)
            if answer is None:
                continue  # o lote nao devolveu este arquivo
            if isinstance(answer, Exception):
                yield line["key"], None, str(answer)
            else:
                yield line["key"], GeminiResult(answer, "m", "STOP", 1000, 200, 0, {"candidates": []}), None


def test_lote_envia_marca_enviado_e_coleta_pela_metade_do_preco(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2), downloaded(tmp_path, 3, ext="docx")])
    client = FakeBatchGemini(done=False)
    extractor = build(ItemExtractor, repo, client, tmp_path)

    sent = extractor.submit_batches()
    assert (sent.selected, sent.sent, sent.unreadable, sent.batches) == (3, 2, 1, ["batches/abc"])  # o DOCX falso nao abre
    assert sent.routes == {"pdf": 2} and sent.requests == 2
    assert [line["key"] for line in client.lines] == ["contrato|00394429000101-2-000001/2025|1", "contrato|00394429000102-2-000002/2025|1"]
    rec = repo.extractions[row(1).key]
    assert rec["status"] == ExtractionStatus.ENVIADO and rec["batch_name"] == "batches/abc" and rec["attempts"] == 1
    assert not list((tmp_path / "_lotes").iterdir())  # o JSONL temporario some
    assert extractor.submit_batches().selected == 0  # enviado nao e reenviado

    waiting = extractor.collect_batches()  # lote ainda rodando: nada muda
    assert (waiting.pending_batches, waiting.pending_files, waiting.selected) == (1, 2, 0)
    client.remote["files/alheio"] = "outro-projeto"
    assert extractor.clean_remote_files(client, repo) == 0 and "files/1" in client.remote  # lote ainda le
    assert repo.extractions[row(1).key]["status"] == ExtractionStatus.ENVIADO

    client.done = True
    stats = extractor.collect_batches()
    assert (stats.selected, stats.extracted, stats.items, stats.errors) == (2, 2, 2, 0)
    assert stats.cost_usd == pytest.approx(2 * (1000 * 0.30 + 200 * 2.5) / 1e6 / 2)
    rec = repo.extractions[row(1).key]
    assert rec["status"] == ExtractionStatus.OK and rec["items"][0]["desc"] == "Colete" and rec["attempts"] == 1
    assert extractor.collect_batches().selected == 0
    assert client.deleted == ["files/1"] and list(client.remote) == ["files/alheio"]  # coletado: pedidos apagados
    client.remote["files/velho"] = "pncp-itens-pedidos-antigo"
    assert extractor.clean_remote_files(client, repo) == 1 and list(client.remote) == ["files/alheio"]


def test_acompanhar_lotes_pergunta_ate_todos_voltarem(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2)])
    client = FakeBatchGemini(done=False)
    extractor = build(ItemExtractor, repo, client, tmp_path, extraction_batch_poll_seconds=7)
    extractor.submit_batches()
    naps = []

    def sleep(seconds):  # o lote termina depois da segunda espera
        naps.append(seconds)
        client.done = len(naps) >= 2

    stats = extractor.watch_batches(sleep=sleep)

    assert naps == [7, 7]
    assert (stats.selected, stats.extracted, stats.items) == (2, 2, 2)
    assert (stats.pending_batches, stats.pending_files) == (0, 0)
    assert repo.extractions[row(1).key]["status"] == ExtractionStatus.OK
    assert extractor.watch_batches(sleep=sleep).selected == 0 and naps == [7, 7]  # nada pendente: nao espera


def test_lote_numero_infinito_do_modelo_vira_vazio(tmp_path):
    # preco com centenas de digitos: o Python le como infinito e o Postgres recusa no JSONB
    repo = MemoryRepo([downloaded(tmp_path, 1)])
    absurdo = '{"fornecedor": null, "itens": [{"desc": "Viatura", "qtd": 2, "vu": 1e999, "vt": NaN}]}'
    client = FakeBatchGemini(answers={"contrato|00394429000101-2-000001/2025|1": absurdo})
    extractor = build(ItemExtractor, repo, client, tmp_path)
    extractor.submit_batches()
    stats = extractor.collect_batches()
    item = repo.extractions[row(1).key]["items"][0]
    assert (stats.extracted, stats.items) == (1, 1)
    assert (item["qtd"], item["vu"], item["vt"]) == (2.0, None, None)
    json.dumps(repo.extractions[row(1).key]["items"], allow_nan=False)  # nada nao finito sobra


def test_lote_linha_recusada_pelo_banco_nao_derruba_as_outras(tmp_path):
    class Picky(MemoryRepo):
        def upsert_file_extractions(self, records):
            if any(r.get("raw") == {"ruim": True} for r in records):
                raise RuntimeError("banco recusou")
            super().upsert_file_extractions(records)

    repo = Picky([downloaded(tmp_path, 1), downloaded(tmp_path, 2)])
    client = FakeBatchGemini()
    results = client.batch_results

    def with_bad_row(responses_file):  # o primeiro arquivo volta com algo que o banco recusa
        for n, (key, result, error) in enumerate(results(responses_file)):
            yield key, replace(result, raw={"ruim": True}) if n == 0 else result, error

    client.batch_results = with_bad_row
    extractor = build(ItemExtractor, repo, client, tmp_path)
    extractor.submit_batches()
    stats = extractor.watch_batches(sleep=lambda seconds: None)
    assert (stats.selected, stats.extracted, stats.errors) == (2, 1, 1)
    bad, good = repo.extractions[row(1).key], repo.extractions[row(2).key]
    assert bad["status"] == ExtractionStatus.ERRO and "banco recusou" in bad["error"] and bad["raw"] is None
    assert good["status"] == ExtractionStatus.OK
    assert repo.rollbacks >= 2 and "stats" in repo.runs[-1]  # desfez a falha e registrou o fim


def test_lote_erro_por_arquivo_sem_resposta_e_lote_que_falhou(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2), downloaded(tmp_path, 3)])
    keys = [f"contrato|0039442900010{n}-2-00000{n}/2025|1" for n in (1, 2, 3)]
    client = FakeBatchGemini(answers={keys[0]: RuntimeError("fora do ar"), keys[1]: None, keys[2]: "cortado"})
    extractor = build(ItemExtractor, repo, client, tmp_path)
    extractor.submit_batches()
    stats = extractor.collect_batches()
    assert (stats.extracted, stats.errors) == (0, 3)
    assert "fora do ar" in repo.extractions[row(1).key]["error"]
    assert "sem resposta no lote" in repo.extractions[row(2).key]["error"]
    assert repo.extractions[row(3).key]["input_tokens"] == 1000  # cortado, mas pago

    # nova tentativa: teto de saida dobra; o lote inteiro falha -> todos em erro
    client.state_error, client.caps = "expirou", []
    extractor.submit_batches()
    assert client.caps == [32000, 32000, 32000]
    assert extractor.collect_batches().errors == 3
    assert "expirou" in repo.extractions[row(1).key]["error"] and repo.extractions[row(1).key]["attempts"] == 2


def test_gemini_formato_do_lote():
    client = GeminiClient("k", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    body = client.batch_request(PDF, "p", {"type": "object"}, 32000)
    assert body["contents"][0]["parts"][0]["inline_data"]["mime_type"] == "application/pdf"
    assert body["generationConfig"]["maxOutputTokens"] == 32000
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}
    result = generate_result(
        {
            "candidates": [{"content": {"parts": [{"text": "{}"}]}, "finishReason": "MAX_TOKENS"}],
            "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3},
        },
        "m",
    )
    assert (result.text, result.status, result.input_tokens, result.output_tokens) == ("{}", "MAX_TOKENS", 7, 3)


def test_caractere_nul_da_resposta_nao_vai_para_o_banco(tmp_path):
    repo = MemoryRepo([downloaded(tmp_path, 1)])
    answer = json.dumps({"itens": [{"desc": "Colete\x00 balistico"}]})
    build(ItemExtractor, repo, FakeGemini(answer), tmp_path).run()
    assert repo.extractions[row(1).key]["items"][0]["desc"] == "Colete balistico"


# --- fase 4 do plano: blocos, texto, releitura e conferencia ------------------------

from pncp_collector.files import ExtractionChecker, checked, sent_checks  # noqa: E402
from pncp_collector.file_rules import PROMPT_VERSION, Route  # noqa: E402
from pncp_collector.pdf_tools import PopplerMissing, docx_text, zip_members  # noqa: E402

CUT = "ValueError: resposta nao e JSON: Unterminated string [MAX_TOKENS]"


class FakePoppler:
    """12 paginas; cada bloco vira um PDF de mentira com a faixa no conteudo."""

    available = True

    def __init__(self, pages=12, text="ITEM 1 | Colete balistico | 10,50\f" + "x" * 300):
        self._pages, self._text = pages, text

    def pages(self, path):
        return self._pages

    def split(self, path, blocks):
        return [f"%PDF bloco {first}-{last}".encode() for first, last in blocks]

    def text(self, path):
        return self._text


def chunked(tmp_path, repo, client, poppler=None, **config):
    extractor = build(ItemExtractor, repo, client, tmp_path, **config)
    extractor._poppler = poppler or FakePoppler()
    return extractor


def with_error(repo, r, error, attempts=3, checks=None):
    repo.extractions[r.key] = {"status": ExtractionStatus.ERRO, "error": error, "attempts": attempts, "checks": checks}


def test_resposta_cortada_e_reenviada_em_blocos_e_as_listas_sao_juntadas(tmp_path):
    r = downloaded(tmp_path, 1)
    repo = MemoryRepo([r])
    with_error(repo, r, CUT)  # tentativas comuns esgotadas: antes, o documento era descartado
    client = FakeBatchGemini()
    client.batch_request = lambda pdf, prompt, schema, cap=None: client.caps.append(cap) or {"pdf": pdf.decode(), "prompt": prompt}
    key = "contrato|00394429000101-2-000001/2025|1"
    client.answers = {
        f"{key}#1/3": json.dumps({"fornecedor": "11222333000181", "tipo": "ata", "itens": [{"n": "1", "desc": "Colete"}]}),
        f"{key}#2/3": json.dumps({"itens": [{"n": "2", "desc": "Capacete"}, {"n": "3", "desc": "Escudo"}]}),
        f"{key}#3/3": json.dumps({"itens": []}),
    }
    extractor = chunked(tmp_path, repo, client)

    sent = extractor.submit_batches()
    assert (sent.sent, sent.requests, sent.routes) == (1, 3, {"pdf:5": 1})
    assert [line["key"] for line in client.lines] == [f"{key}#1/3", f"{key}#2/3", f"{key}#3/3"]
    assert [line["request"]["pdf"] for line in client.lines] == ["%PDF bloco 1-5", "%PDF bloco 5-10", "%PDF bloco 10-12"]
    assert "PARTE 2 de 3" in client.lines[1]["request"]["prompt"] and client.caps == [32000] * 3
    waiting = repo.extractions[r.key]
    assert waiting["status"] == ExtractionStatus.ENVIADO and waiting["attempts"] == 4
    assert waiting["checks"] == {"prompt": PROMPT_VERSION, "route": "pdf:5", "route_tries": 1, "chunks": 3}

    stats = extractor.collect_batches()
    rec = repo.extractions[r.key]
    assert (stats.extracted, stats.items, stats.errors) == (1, 3, 0)
    assert [i["desc"] for i in rec["items"]] == ["Colete", "Capacete", "Escudo"] and rec["supplier_ni"] == "11222333000181"
    assert rec["checks"] == {"prompt": PROMPT_VERSION, "route": "pdf:5", "route_tries": 1, "chunks": 3, "real_type": "ata"}
    assert rec["input_tokens"] == 3000 and len(rec["raw"]["parts"]) == 3  # os tres blocos foram pagos


def test_bloco_cortado_de_novo_nao_grava_documento_pela_metade(tmp_path):
    r = downloaded(tmp_path, 1)
    repo = MemoryRepo([r])
    with_error(repo, r, CUT)
    client = FakeBatchGemini()
    key = "contrato|00394429000101-2-000001/2025|1"
    results = client.batch_results

    def second_block_cut(responses_file):
        for text_key, result, error in results(responses_file):
            yield text_key, replace(result, text='{"itens": [{"desc": "Col', status="MAX_TOKENS") if text_key == f"{key}#2/3" else result, error

    client.batch_results = second_block_cut
    extractor = chunked(tmp_path, repo, client)
    extractor.submit_batches()
    assert extractor.collect_batches().errors == 1
    rec = repo.extractions[r.key]
    assert rec["status"] == ExtractionStatus.ERRO and rec["items"] is None
    assert "parte 2/3" in rec["error"] and "[MAX_TOKENS]" in rec["error"] and rec["input_tokens"] == 3000
    # proxima rodada: blocos de 2 paginas; depois disso nao ha mais caminho
    assert extractor.submit_batches().routes == {"pdf:2": 1}
    assert len(client.lines) == 6 and client.lines[1]["key"].endswith("#2/6")
    extractor.collect_batches()
    assert extractor.submit_batches().selected == 0


def test_bloqueado_vai_como_texto_e_sem_texto_fica_ilegivel(tmp_path):
    r = downloaded(tmp_path, 1)
    repo = MemoryRepo([r])
    with_error(repo, r, "ValueError: resposta nao e JSON: Expecting value [RECITATION]")
    client = FakeBatchGemini()
    client.batch_text_request = lambda prompt, schema, cap=None: {"texto": prompt}
    extractor = chunked(tmp_path, repo, client)
    sent = extractor.submit_batches()
    assert sent.routes == {"texto": 1} and "ITEM 1 | Colete balistico" in client.lines[0]["request"]["texto"]
    assert extractor.collect_batches().extracted == 1 and repo.extractions[r.key]["checks"]["route"] == "texto"

    scan = downloaded(tmp_path, 2)  # PDF so de imagem: o texto extraido e vazio
    repo2 = MemoryRepo([scan])
    with_error(repo2, scan, "ValueError: resposta nao e JSON [RECITATION]")
    sent = chunked(tmp_path, repo2, FakeBatchGemini(), FakePoppler(text=" \f ")).submit_batches()
    rec = repo2.extractions[scan.key]
    assert (sent.sent, sent.unreadable) == (0, 1)
    assert (rec["status"], rec["empty_reason"], rec["checks"]["unreadable"]) == (ExtractionStatus.OK, "ilegivel", "sem_texto")


def test_sem_poppler_o_arquivo_espera_sem_gastar_tentativa(tmp_path):
    class Missing(FakePoppler):
        def pages(self, path):
            raise PopplerMissing("poppler nao encontrado")

    r = downloaded(tmp_path, 1)
    repo = MemoryRepo([r])
    with_error(repo, r, CUT)
    sent = chunked(tmp_path, repo, FakeBatchGemini(), Missing()).submit_batches()
    assert (sent.sent, sent.without_poppler, sent.errors) == (0, 1, 0)
    assert repo.extractions[r.key]["attempts"] == 3 and repo.extractions[r.key]["status"] == ExtractionStatus.ERRO


def test_arquivo_grande_vai_inteiro_pela_files_api(tmp_path):
    r = replace(downloaded(tmp_path, 1), size_bytes=30 * 1024 * 1024)
    small = downloaded(tmp_path, 2)
    repo = MemoryRepo([r, small])
    client = FakeBatchGemini()
    client.uploads = []

    def upload_file(data, mime_type, display_name):
        client.uploads.append((len(data), mime_type, display_name))
        return "files/pdf1", "https://gemini.test/v1beta/files/pdf1"

    client.upload_file = upload_file
    client.batch_file_request = lambda uri, prompt, schema, cap=None: {"arquivo": uri}
    extractor = build(ItemExtractor, repo, client, tmp_path)
    sent = extractor.submit_batches()
    client.remote["files/pdf1"] = client.uploads[0][2]  # o que a Files API passou a guardar
    assert sent.routes == {"pdf:arquivo": 1, "pdf": 1} and sent.requests == 2
    assert client.uploads[0][1] == "application/pdf" and client.uploads[0][2].startswith("pncp-pdf-")
    assert client.lines[0]["request"] == {"arquivo": "https://gemini.test/v1beta/files/pdf1"} and "pdf" in client.lines[1]["request"]
    assert repo.extractions[r.key]["checks"]["route"] == "pdf:arquivo"
    # enquanto o lote nao volta, o PDF enviado fica; depois de coletado, a limpeza o apaga
    assert extractor.clean_remote_files(client, repo) == 0 and "files/pdf1" in client.remote
    assert extractor.collect_batches().extracted == 2
    assert extractor.clean_remote_files(client, repo) == 1 and "files/pdf1" not in client.remote

    # upload que falha: so aquele arquivo vira erro, e o caminho fica registrado
    other = replace(downloaded(tmp_path, 3), size_bytes=30 * 1024 * 1024)
    repo2 = MemoryRepo([other, downloaded(tmp_path, 4)])
    client2 = FakeBatchGemini()

    def broken(data, mime_type, display_name):
        raise GeminiError(503, "fora do ar")

    client2.upload_file = broken
    sent = build(ItemExtractor, repo2, client2, tmp_path).submit_batches()
    assert (sent.sent, sent.errors) == (1, 1)
    failed = repo2.extractions[other.key]
    assert failed["status"] == ExtractionStatus.ERRO and failed["checks"]["route"] == "pdf:arquivo"


def test_pdf_com_paginas_que_carregam_o_arquivo_inteiro_nao_e_dividido(tmp_path):
    r = downloaded(tmp_path, 1)
    (tmp_path / r.storage_key).write_bytes(b"%PDF" + b"x" * (5 * 1024 * 1024))
    repo = MemoryRepo([r])
    with_error(repo, r, CUT)

    class Shared(FakePoppler):
        def split(self, path, blocks):  # cada pagina separada sai do tamanho do arquivo
            return [b"%PDF" + b"x" * (5 * 1024 * 1024) for _ in blocks]

    sent = chunked(tmp_path, repo, FakeBatchGemini(), Shared(pages=40)).submit_batches()
    assert (sent.sent, sent.unreadable) == (0, 1)
    assert repo.extractions[r.key]["checks"]["unreadable"] == "paginas_com_recurso_compartilhado"

def test_releitura_que_falha_nao_apaga_a_leitura_antiga(tmp_path):
    r = downloaded(tmp_path, 1)
    repo = MemoryRepo([r])
    old_checks = {"version": 1, "lines": {}, "supplier": "ausente", "reread": "sem_fornecedor"}
    repo.extractions[r.key] = {"status": ExtractionStatus.OK, "attempts": 1, "items": [{"desc": "Colete"}], "item_count": 1, "checks": old_checks}
    key = "contrato|00394429000101-2-000001/2025|1"
    client = FakeBatchGemini(answers={key: RuntimeError("fora do ar")})
    extractor = build(ItemExtractor, repo, client, tmp_path)

    assert extractor.submit_batches().sent == 1
    assert repo.extractions[r.key]["checks"]["rereading"] == "sem_fornecedor" and "reread" not in repo.extractions[r.key]["checks"]
    assert extractor.collect_batches().errors == 1
    rec = repo.extractions[r.key]
    assert rec["status"] == ExtractionStatus.OK and rec["items"] == [{"desc": "Colete"}]  # a leitura antiga ficou
    assert "fora do ar" in rec["checks"]["reread_failed"] and "rereading" not in rec["checks"]
    assert extractor.submit_batches().selected == 0  # nao tenta de novo

    # quando a releitura da certo, a leitura nova substitui e fica com a versao do pedido novo
    repo.extractions[r.key] = {"status": ExtractionStatus.OK, "attempts": 1, "items": [{"desc": "Colete"}], "item_count": 1, "checks": old_checks}
    client.answers = {}
    extractor.submit_batches()
    extractor.collect_batches()
    rec = repo.extractions[r.key]
    assert rec["supplier_ni"] == "11222333000181" and rec["checks"]["prompt"] == PROMPT_VERSION
    assert "version" not in rec["checks"] and extractor.submit_batches().selected == 0


def test_conferidor_preserva_o_envio_e_pede_releitura_uma_vez():
    items = [{"n": "1", "desc": "Colete", "vu": 10.0, "qtd": 2.0, "vt": 20.0}, {"n": "2", "desc": "Item 2"}]
    checks, changed = checked("ata", items, None, None)
    assert changed and checks["lines"] == {"1": ["sem_valor", "nao_e_item"]} and checks["reread"] == "sem_fornecedor"
    again, changed_again = checked("ata", items, None, checks)
    assert not changed_again and again == checks  # rodar de novo nao muda nada
    new = {"prompt": PROMPT_VERSION, "route": "pdf", "route_tries": 1, "chunks": 1, "real_type": "ata"}
    kept, _ = checked("ata", items, None, new)
    assert "reread" not in kept and kept["real_type"] == "ata" and kept["route"] == "pdf"  # ja lido com o pedido novo
    failed, _ = checked("ata", items, None, {"reread_failed": "erro"})
    assert "reread" not in failed


def test_conferencia_grava_e_marca_o_que_o_casamento_precisa_rever(tmp_path):
    class CheckRepo(MemoryRepo):
        def __init__(self):
            super().__init__([])
            self.rows = {
                ("ata", "a-1", 1): ([{"desc": "Item 9"}, {"desc": "Colete", "forn": "11222333000181"}], None, None),
                ("contrato", "c-1", 1): ([{"desc": "Viatura", "vu": 100.0, "qtd": 1.0, "vt": 100.0}], "11222333000181", None),
            }
            self.saved = {}

        def extractions_to_check(self, version, limit):
            return [
                (*key, items, supplier, checks, "11222333000181" if key[0] == "contrato" else None, 100.0 if key[0] == "contrato" else None)
                for key, (items, supplier, checks) in self.rows.items()
                if (checks or {}).get("version") != version
            ][:limit]

        def save_checks(self, updates):
            for key, checks, changed in updates:
                items, supplier, _ = self.rows[key]
                self.rows[key] = (items, supplier, checks)
                self.saved[key] = changed

    repo = CheckRepo()
    stats = build(ExtractionChecker, repo, None, tmp_path).run()
    assert (stats.checked, stats.with_flags, stats.lines_changed) == (2, 1, 1)
    assert stats.flags == {"nao_e_item": 1} and stats.reread == {"sem_fornecedor": 1}
    assert repo.saved == {("ata", "a-1", 1): True, ("contrato", "c-1", 1): False}
    assert repo.rows[("contrato", "c-1", 1)][2]["sum_vs_cover"] == "igual"
    assert build(ExtractionChecker, repo, None, tmp_path).run().checked == 0


def test_envio_registra_o_caminho_e_conta_as_tentativas_dele():
    r = row(1, download_status=DownloadStatus.OK, file_ext="pdf")
    assert sent_checks(r, Route("pdf"), 1) == {"prompt": PROMPT_VERSION, "route": "pdf", "route_tries": 1, "chunks": 1}
    again = replace(r, extraction_status=ExtractionStatus.ERRO, checks={"route": "pdf:5", "route_tries": 1})
    assert sent_checks(again, Route("pdf", 5), 4)["route_tries"] == 2
    assert sent_checks(again, Route("pdf", 2), 9)["route_tries"] == 1


def test_docx_vira_texto_com_as_linhas_da_tabela_e_zip_entrega_o_pdf():
    import io
    import zipfile

    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    cell = lambda text: f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"  # noqa: E731
    xml = (
        f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>CONTRATO 12</w:t></w:r></w:p>'
        f"<w:tbl><w:tr>{cell('1')}{cell('Colete')}{cell('10,50')}</w:tr></w:tbl></w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    assert docx_text(buffer.getvalue()) == "CONTRATO 12\n1 | Colete | 10,50"

    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("contrato.PDF", PDF)
        archive.writestr("leia.txt", "nada")
    assert zip_members(packed.getvalue()) == ([PDF], [])
