"""Migracoes: descoberta dos arquivos e o plano do que rodar. Sem banco."""

from pathlib import Path

import pytest

from pncp_collector.migrations import (
    LEGACY_BASELINE,
    Migration,
    MigrationError,
    discover,
    plan,
)


def _fake(n: int) -> list[Migration]:
    return [Migration(v, f"m{v}", Path(f"{v:03d}_m{v}.sql")) for v in range(1, n + 1)]


def test_arquivos_do_repositorio_estao_numerados_sem_buraco():
    found = discover()
    assert [m.version for m in found] == list(range(1, len(found) + 1))
    assert len(found) > LEGACY_BASELINE
    assert found[0].name == "detalhe"


def test_nome_fora_do_padrao_e_buraco_na_numeracao_param(tmp_path):
    (tmp_path / "001_a.sql").write_text("select 1", encoding="utf-8")
    (tmp_path / "003_c.sql").write_text("select 1", encoding="utf-8")
    with pytest.raises(MigrationError, match="buraco"):
        discover(tmp_path)
    (tmp_path / "002_b.sql").write_text("select 1", encoding="utf-8")
    assert len(discover(tmp_path)) == 3
    (tmp_path / "MIGRACAO_X.sql").write_text("select 1", encoding="utf-8")
    with pytest.raises(MigrationError, match="NNN_nome"):
        discover(tmp_path)


def test_banco_novo_roda_todas():
    todo = plan(_fake(15), set(), has_control=False, fresh=True, has_sentinel=True)
    assert not todo.baseline
    assert [m.version for m in todo.run] == list(range(1, 16))


def test_banco_com_controle_roda_so_o_que_falta():
    applied = set(range(1, 15))
    todo = plan(_fake(16), applied, has_control=True, fresh=False, has_sentinel=True)
    assert not todo.baseline
    assert [m.version for m in todo.run] == [15, 16]


def test_banco_antigo_registra_as_antigas_sem_rodar():
    todo = plan(_fake(15), set(), has_control=False, fresh=False, has_sentinel=True)
    assert [m.version for m in todo.baseline] == list(range(1, LEGACY_BASELINE + 1))
    assert [m.version for m in todo.run] == [14, 15]


def test_banco_antigo_sem_a_ultima_alteracao_para_e_avisa():
    with pytest.raises(MigrationError, match="aplique a mao"):
        plan(_fake(15), set(), has_control=False, fresh=False, has_sentinel=False)
