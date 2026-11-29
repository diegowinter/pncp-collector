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

    def select_files_to_extract(self, *, tipo=None, max_attempts=None, limit=None, refresh=False, sample=False):
        rows = []
        for key, r in self.files.items():
            if r.download_status != DownloadStatus.OK or r.file_ext != "pdf":
                continue
            done = self.extractions.get(key)
            if done and not refresh:
                if done["status"] != ExtractionStatus.ERRO:
                    continue
                if max_attempts is not None and done["attempts"] >= max_attempts:
                    continue
            rows.append(replace(r, extraction_attempts=done["attempts"] if done else 0))
        return rows[:limit] if limit is not None else rows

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
    repo = MemoryRepo([downloaded(tmp_path, 1), downloaded(tmp_path, 2, ext="docx"), row(3)])
    client = FakeGemini(ITENS)
    stats = build(ItemExtractor, repo, client, tmp_path).run()

    assert client.seen == [(PDF, EXTRACTION_PROMPT, EXTRACTION_SCHEMA)]  # so o PDF baixado
    assert (stats.selected, stats.extracted, stats.items, stats.errors) == (1, 1, 1, 0)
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
    assert (sent.selected, sent.sent, sent.batches) == (2, 2, ["batches/abc"])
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
    client = FakeBatchGemini(answers={keys[0]: RuntimeError("recitation"), keys[1]: None, keys[2]: "cortado"})
    extractor = build(ItemExtractor, repo, client, tmp_path)
    extractor.submit_batches()
    stats = extractor.collect_batches()
    assert (stats.extracted, stats.errors) == (0, 3)
    assert "recitation" in repo.extractions[row(1).key]["error"]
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
