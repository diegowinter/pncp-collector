"""Migracoes do banco: arquivos `migrations/NNN_nome.sql`, aplicados em ordem pelo `init-db`.

Como funciona:

- `models.py` e sempre o esquema atual: em banco novo o `create_all` ja cria tudo, e as
  migracoes rodam em seguida sem ter o que mudar (sao idempotentes), so para deixar as
  sementes (`settings`, `categories`) e o registro em `schema_migrations`.
- Em banco que ja tem controle (`schema_migrations`), roda so o que falta, cada arquivo
  numa transacao junto com o registro dele.
- Banco antigo, de antes do controle: as migracoes ate `LEGACY_BASELINE` foram aplicadas
  a mao (eram os `docs/MIGRACAO_*.sql`). Se a ultima alteracao delas esta la, sao
  registradas como `base` SEM rodar de novo (algumas reescrevem linhas em massa); se nao
  esta, o `init-db` para e pede que sejam aplicadas a mao, porque nao da para saber quais
  faltam.

Tabela nova nao precisa de migracao (o `create_all` cria). Migracao e para alterar
tabela que ja existe ou semear dado. Sempre idempotente.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import inspect, select
from sqlalchemy.engine import Engine

from .models import Base, SchemaMigration

__all__ = [
    "LEGACY_BASELINE",
    "Migration",
    "MigrationError",
    "MigrationPlan",
    "apply_migrations",
    "default_dir",
    "describe",
    "discover",
    "init_database",
    "plan",
]

#: ultima migracao aplicada a mao antes de existir `schema_migrations`
LEGACY_BASELINE = 13
#: a ultima alteracao feita pelas migracoes ate LEGACY_BASELINE: (tabela, coluna)
LEGACY_SENTINEL = ("catalog_classes", "category_source")
#: tabela que existe em todo banco ja usado
ANCHOR_TABLE = "atas"

HOW_APPLIED = "aplicada"
HOW_BASELINE = "base"

_FILE = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path


@dataclass
class MigrationPlan:
    """O que fazer: `baseline` so registra, `run` executa e registra."""

    baseline: list[Migration] = field(default_factory=list)
    run: list[Migration] = field(default_factory=list)


def default_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "migrations"


def discover(directory: Path | str | None = None) -> list[Migration]:
    """Os arquivos de migracao, em ordem. Numeracao tem de ser 1, 2, 3... sem buraco."""
    folder = Path(directory) if directory else default_dir()
    found = []
    for path in sorted(folder.glob("*.sql")):
        match = _FILE.match(path.name)
        if not match:
            raise MigrationError(f"{path.name}: o nome tem de ser NNN_nome_em_minusculas.sql")
        found.append(Migration(int(match.group(1)), match.group(2), path))
    versions = [m.version for m in found]
    if versions != list(range(1, len(found) + 1)):
        raise MigrationError(f"{folder}: numeracao com buraco ou repetida: {versions}")
    return found


def plan(
    migrations: list[Migration],
    applied: set[int],
    *,
    has_control: bool,
    fresh: bool,
    has_sentinel: bool,
) -> MigrationPlan:
    """Puro. `has_control`: `schema_migrations` ja tinha registro. `fresh`: o banco estava
    vazio antes do `create_all`. `has_sentinel`: a ultima alteracao das migracoes antigas
    esta la."""
    if has_control or fresh:
        return MigrationPlan(run=[m for m in migrations if m.version not in applied])
    if not has_sentinel:
        raise MigrationError(
            "Banco anterior ao controle de migracoes e sem a coluna "
            f"{LEGACY_SENTINEL[0]}.{LEGACY_SENTINEL[1]}: aplique a mao, em ordem, as migracoes "
            f"001 a {LEGACY_BASELINE:03d} de migrations/ que faltarem (psql -f) e rode init-db de novo."
        )
    return MigrationPlan(
        baseline=[m for m in migrations if m.version <= LEGACY_BASELINE],
        run=[m for m in migrations if m.version > LEGACY_BASELINE],
    )


def apply_migrations(
    engine: Engine, directory: Path | str | None = None, *, fresh: bool
) -> MigrationPlan:
    """Executa o plano. `schema_migrations` ja tem de existir (o `create_all` cria).

    Controle = tabela COM registro. So existir nao basta: qualquer comando da CLI chama o
    `create_all` e deixa a tabela vazia num banco antigo; trata-la como controle faria as
    migracoes antigas rodarem de novo."""
    migrations = discover(directory)
    inspector = inspect(engine)
    table, column = LEGACY_SENTINEL
    has_sentinel = inspector.has_table(table) and any(
        c["name"] == column for c in inspector.get_columns(table)
    )
    with engine.connect() as conn:
        applied = set(conn.scalars(select(SchemaMigration.version)))
    todo = plan(
        migrations, applied, has_control=bool(applied), fresh=fresh, has_sentinel=has_sentinel
    )

    insert = SchemaMigration.__table__.insert()
    if todo.baseline:
        with engine.begin() as conn:
            conn.execute(
                insert, [{"version": m.version, "name": m.name, "how": HOW_BASELINE} for m in todo.baseline]
            )
    for migration in todo.run:
        sql = migration.path.read_text(encoding="utf-8")
        with engine.begin() as conn:
            # Direto no cursor do psycopg e SEM parametros: assim ele nao le `%` como
            # marcador e usa o protocolo simples, que aceita o arquivo inteiro de uma vez.
            with conn.connection.cursor() as cursor:
                cursor.execute(sql)
            conn.execute(insert, {"version": migration.version, "name": migration.name, "how": HOW_APPLIED})
    return todo


def init_database(engine: Engine, directory: Path | str | None = None) -> MigrationPlan:
    """O que o `init-db` faz: cria as tabelas que faltam e aplica as migracoes pendentes."""
    inspector = inspect(engine)
    fresh = not inspector.has_table(ANCHOR_TABLE)
    Base.metadata.create_all(engine)
    return apply_migrations(engine, directory, fresh=fresh)


def describe(todo: MigrationPlan) -> str:
    parts = []
    if todo.baseline:
        parts.append(f"{len(todo.baseline)} migracoes antigas registradas como ja aplicadas")
    if todo.run:
        parts.append("aplicadas: " + ", ".join(f"{m.version:03d}_{m.name}" for m in todo.run))
    return "; ".join(parts) or "nenhuma migracao pendente"

