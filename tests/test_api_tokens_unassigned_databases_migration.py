"""
Migración ``b9d1f3a5c7e0``: ``api_tokens.can_read_unassigned_databases`` y baja de
``project_managed_databases``.

Corre sobre SQLite en memoria con el ``Operations`` de Alembic. Fija: la columna nace en false y
coincide con el modelo; la tabla vacía se borra; con filas el upgrade ABORTA y no pierde datos
(la asignación directa nunca debió usarse, y si alguien lo hizo se decide a mano); es
idempotente; el downgrade deja el esquema anterior.
"""

import importlib.util
import pathlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.api_token import ApiToken

_PATH = next(
    pathlib.Path(__file__).resolve().parents[1].glob(
        "alembic/versions/*_b9d1f3a5c7e0_api_tokens_unassigned_databases.py"
    )
)
_DIRECT_TABLE = "project_managed_databases"


def _load():
    spec = importlib.util.spec_from_file_location("mig_b9d1f3a5c7e0", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mig = _load()


@pytest.fixture
def conn():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(sa.text("CREATE TABLE projects (id INTEGER PRIMARY KEY)"))
        c.execute(sa.text("CREATE TABLE managed_databases (id INTEGER PRIMARY KEY)"))
        c.execute(
            sa.text(
                "CREATE TABLE api_tokens (id INTEGER PRIMARY KEY, token_id VARCHAR(24), "
                "scopes VARCHAR(255))"
            )
        )
        c.execute(sa.text("INSERT INTO api_tokens VALUES (1, 'abc', 'blueprints.read')"))
        c.execute(
            sa.text(
                f"CREATE TABLE {_DIRECT_TABLE} (id INTEGER PRIMARY KEY, project_id INTEGER, "
                "managed_database_id INTEGER)"
            )
        )
        yield c


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _columns(conn, table):
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def _tables(conn):
    return set(sa.inspect(conn).get_table_names())


def test_revision_chain():
    assert mig.revision == "b9d1f3a5c7e0"
    assert mig.down_revision == "a8c0e2f4b6d9"


def test_upgrade_adds_the_column_false_by_default_and_drops_the_empty_table(conn):
    _run(conn, mig.upgrade)

    assert "can_read_unassigned_databases" in _columns(conn, "api_tokens")
    assert "can_read_unassigned_databases" in {c.name for c in ApiToken.__table__.columns}
    # Los tokens que ya existían ven exactamente lo mismo que antes: false.
    value = conn.execute(sa.text("SELECT can_read_unassigned_databases FROM api_tokens")).scalar()
    assert not value
    assert _DIRECT_TABLE not in _tables(conn)


def test_upgrade_aborts_without_deleting_when_the_table_has_rows(conn):
    conn.execute(sa.text(f"INSERT INTO {_DIRECT_TABLE} VALUES (1, 1, 1)"))

    with pytest.raises(RuntimeError, match=_DIRECT_TABLE):
        _run(conn, mig.upgrade)

    assert conn.execute(sa.text(f"SELECT COUNT(*) FROM {_DIRECT_TABLE}")).scalar() == 1


def test_upgrade_is_idempotent(conn):
    _run(conn, mig.upgrade)
    _run(conn, mig.upgrade)

    assert "can_read_unassigned_databases" in _columns(conn, "api_tokens")
    assert _DIRECT_TABLE not in _tables(conn)


def test_upgrade_can_be_retried_after_the_rows_are_cleared(conn):
    conn.execute(sa.text(f"INSERT INTO {_DIRECT_TABLE} VALUES (1, 1, 1)"))
    with pytest.raises(RuntimeError):
        _run(conn, mig.upgrade)

    conn.execute(sa.text(f"DELETE FROM {_DIRECT_TABLE}"))
    _run(conn, mig.upgrade)

    assert _DIRECT_TABLE not in _tables(conn)


def test_downgrade_restores_the_previous_schema_and_is_idempotent(conn):
    _run(conn, mig.upgrade)

    _run(conn, mig.downgrade)
    _run(conn, mig.downgrade)

    assert "can_read_unassigned_databases" not in _columns(conn, "api_tokens")
    assert _DIRECT_TABLE in _tables(conn)
    assert {"id", "project_id", "managed_database_id", "created_by"} <= _columns(
        conn, _DIRECT_TABLE
    )
    unique_columns = [
        u["column_names"] for u in sa.inspect(conn).get_unique_constraints(_DIRECT_TABLE)
    ]
    assert ["managed_database_id"] in unique_columns
