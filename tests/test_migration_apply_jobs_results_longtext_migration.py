"""
Migración ``f7b9d1e3a5c8``: ``migration_apply_jobs.results`` de TEXT a LONGTEXT.

Corre contra SQLite (no-op, igual que PostgreSQL) y genera el SQL de MySQL en modo offline para
comprobar lo que de verdad importa del ``MODIFY``: que sea LONGTEXT y que NO pierda el COMMENT
(MySQL reescribe la columna entera y, sin repetirlo, lo borra). NO prueba un MySQL/MariaDB real:
eso queda para CI.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_migration_apply_jobs_results_longtext_migration``
"""

import importlib.util
import io
import pathlib

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.migration_apply_job import MigrationApplyJob

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_PATH = next(_ROOT.glob("alembic/versions/*_f7b9d1e3a5c8_migration_apply_jobs_results_longtext.py"))


def _load():
    spec = importlib.util.spec_from_file_location("mig_f7b9d1e3a5c8", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mig = _load()


def test_en_sqlite_es_un_no_op():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE migration_apply_jobs (id INTEGER, results TEXT)"))
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.upgrade()
            mig.upgrade()  # idempotente
        cols = {c["name"] for c in sa.inspect(conn).get_columns("migration_apply_jobs")}
    assert cols == {"id", "results"}


def test_el_modify_de_mysql_es_longtext_y_conserva_el_comment():
    buffer = io.StringIO()
    ctx = MigrationContext.configure(
        dialect_name="mysql", opts={"as_sql": True, "output_buffer": buffer}
    )
    with Operations.context(ctx):
        mig._widen()
    sql = buffer.getvalue()
    assert "MODIFY results LONGTEXT NOT NULL" in sql
    assert "COMMENT" in sql and "uno por base terminada" in sql


def test_el_modelo_declara_longtext_en_mysql_y_text_en_el_resto():
    from sqlalchemy.dialects import mysql, postgresql

    column = MigrationApplyJob.__table__.c.results
    assert isinstance(column.type.dialect_impl(mysql.dialect()), mysql.LONGTEXT)
    assert not isinstance(column.type.dialect_impl(postgresql.dialect()), mysql.LONGTEXT)


def test_el_downgrade_no_revierte_el_ensanche():
    # Volver a TEXT truncaría resultados que ya superan 64 KB: no debe tocar nada.
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.downgrade()
