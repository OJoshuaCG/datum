"""
Migración ``e6a8c0d2f4b7``: ``failed_statement_index``, ``engine_version`` y ``applied_name`` en
``database_migration_history``.

Corre sobre SQLite en memoria con el mismo ``Operations`` de Alembic que usa el arranque: prueba el
DDL real (columnas nulas, idempotencia del upgrade y del downgrade, reanudación tras un intento a
medias) sin tocar una base real. NO prueba MySQL/MariaDB/PostgreSQL: eso queda para CI.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_migration_history_recovery_fields_migration``
"""

import importlib.util
import pathlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.database_migration_history import DatabaseMigrationHistory

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_PATH = next(_ROOT.glob("alembic/versions/*_e6a8c0d2f4b7_migration_history_recovery_fields.py"))
_NEW = ("failed_statement_index", "engine_version", "applied_name")


def _load_path(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mig = _load_path("mig_e6a8c0d2f4b7", _PATH)


@pytest.fixture
def conn():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(
            sa.text(
                "CREATE TABLE database_migration_history "
                "(id INTEGER PRIMARY KEY, managed_database_id INTEGER, status VARCHAR(20))"
            )
        )
        c.execute(sa.text("INSERT INTO database_migration_history VALUES (1, 7, 'failed')"))
        yield c


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _columnas(conn) -> dict:
    return {c["name"]: c for c in sa.inspect(conn).get_columns("database_migration_history")}


def test_revision_chain():
    assert mig.revision == "e6a8c0d2f4b7"
    assert mig.down_revision == "d5f7b9c1e3a5"


def test_upgrade_adds_three_nullable_columns_matching_the_model(conn):
    _run(conn, mig.upgrade)
    columnas = _columnas(conn)
    tabla = DatabaseMigrationHistory.__table__.columns
    for nombre in _NEW:
        assert columnas[nombre]["nullable"] is True
        assert tabla[nombre].nullable is True
    assert tabla["engine_version"].type.length == 40
    assert tabla["applied_name"].type.length == 255


def test_existing_rows_stay_null(conn):
    """No hay dato histórico que inventar: las filas previas quedan en NULL."""
    _run(conn, mig.upgrade)
    fila = conn.execute(
        sa.text(
            "SELECT failed_statement_index, engine_version, applied_name "
            "FROM database_migration_history WHERE id = 1"
        )
    ).one()
    assert tuple(fila) == (None, None, None)


def test_upgrade_twice_is_a_noop(conn):
    _run(conn, mig.upgrade)
    _run(conn, mig.upgrade)
    assert set(_NEW) <= set(_columnas(conn))


def test_upgrade_resumes_after_a_partial_run(conn):
    """MySQL/MariaDB no tienen DDL transaccional: una columna pudo quedar y alembic_version no."""
    conn.execute(sa.text("ALTER TABLE database_migration_history ADD COLUMN engine_version VARCHAR(40)"))
    _run(conn, mig.upgrade)
    assert set(_NEW) <= set(_columnas(conn))


def test_downgrade_drops_the_columns_and_is_idempotent(conn):
    _run(conn, mig.upgrade)
    _run(conn, mig.downgrade)
    assert not set(_NEW) & set(_columnas(conn))
    _run(conn, mig.downgrade)  # segunda vez: no-op
    _run(conn, mig.upgrade)  # y el ciclo se puede repetir
    assert set(_NEW) <= set(_columnas(conn))


def test_every_step_checks_the_schema_and_never_names_a_constraint():
    fuente = _PATH.read_text()
    assert "_columnas(bind)" in fuente
    assert "op.drop_constraint" not in fuente


def test_the_migration_graph_has_a_single_head_and_ours_is_a_valid_link():
    script = _load_path("check_migration_graph_mod_recovery", _ROOT / "scripts" / "check_migration_graph.py")
    assert script.main() == 0
    parents = {}
    for path in (_ROOT / "alembic" / "versions").glob("*.py"):
        if path.name == "__init__.py":
            continue
        rev, down = script._parse_migration(path)
        parents[rev] = down
    # No se afirma que sea EL head: la próxima migración lo dejaría de ser y este test no debe
    # romperse por eso. ``main() == 0`` ya garantiza que hay uno solo.
    assert parents["e6a8c0d2f4b7"] == ("d5f7b9c1e3a5",)
