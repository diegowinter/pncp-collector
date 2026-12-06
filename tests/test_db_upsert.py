"""upsert em lotes: uma compra com milhares de itens nao pode estourar os 65535 parametros."""

from __future__ import annotations

from pncp_collector import db
from pncp_collector.models import Item


class FakeSession:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)


def _rows(n):
    return [
        {"compra_key": "k", "numero_item": i, "descricao": f"item {i}", "quantidade": 1, "raw": {}}
        for i in range(n)
    ]


def test_upsert_divide_em_lotes_abaixo_do_limite_de_parametros(monkeypatch):
    columns = len(Item.__table__.columns)
    monkeypatch.setattr(db, "MAX_BIND_PARAMS", columns * 20)  # 20 linhas por comando
    session = FakeSession()
    assert db.upsert(session, Item, _rows(55)) == 55
    assert len(session.statements) == 3
    sizes = [len(s.compile().params) for s in session.statements]
    # 20 + 20 + 15 linhas, 5 colunas enviadas cada
    assert sizes == [100, 100, 75]


def test_upsert_conta_as_colunas_com_default_que_nao_vieram(monkeypatch):
    """O SQLAlchemy poe um parametro por linha para a coluna com default em Python que
    nao veio (`arquivos.download_attempts`): o lote se mede pelo total de colunas."""
    from pncp_collector.models import Arquivo

    limit = 400
    monkeypatch.setattr(db, "MAX_BIND_PARAMS", limit)
    rows = [
        {"documento_tipo": "ata", "documento_id": "A-1", "sequencial_documento": i, "url": "u", "raw": {}}
        for i in range(300)
    ]
    session = FakeSession()
    db.upsert(session, Arquivo, rows)
    assert max(len(s.compile().params) for s in session.statements) <= limit


def test_upsert_pequeno_vai_num_comando_so_e_vazio_nao_executa():
    session = FakeSession()
    assert db.upsert(session, Item, _rows(3)) == 3
    assert len(session.statements) == 1
    assert db.upsert(session, Item, []) == 0
    assert len(session.statements) == 1
