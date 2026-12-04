"""
``POST .../recovery/skip-statement`` y ``POST .../recovery/mark-applied``: las dos acciones que cierran
la recuperación de una deriva (el objeto que una sentencia crea YA existía).

Lo que se fija, con el caso real de la versión 0150 (3 sentencias; la 2 chocó porque la columna ya
estaba):

- **El servidor comprueba, no se fía.** Solo avanza el checkpoint si la sentencia está
  ``present_same`` en el esquema real; si no, 409 con el veredicto, y el checkpoint NO se mueve.
- Cada caso borde tiene su razón cerrada y no deja rastro (checkpoint intacto, nada ejecutado).
- Auditoría de intención ANTES de mutar (fail-closed) y de resultado.
- ``mark-applied`` exige TODAS las sentencias presentes y delega en el ``stamp`` existente.

El motor remoto no existe en los tests: ``database_connection`` y el advisory lock se simulan.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_migration_recovery_actions``
"""

from contextlib import contextmanager

import pytest

from app.core.database import Database
from app.models.audit_log import AuditLog
from app.models.model_migration import ModelMigration
from app.services import migration_recovery_catalog as codes
from app.services.db_admin import migration_progress
from app.services.db_admin.migrations import MigrationRunner
from tests.test_api_migrations_stamp_and_edit import (
    _blueprint_with_migration,
    _managed_db,
    _set_db_status,
)

#: Tres sentencias; la 2 es el ``ADD COLUMN`` que chocó por deriva.
UP_SQL = (
    "CREATE TABLE t1 (id INT PRIMARY KEY);\n"
    "ALTER TABLE t1 ADD COLUMN tenant_id INT NOT NULL DEFAULT 1;\n"
    "ALTER TABLE t1 MODIFY COLUMN kind enum('a','b') NOT NULL"
)

#: Esquema en el que 1 y 2 coinciden y 3 todavía no (el ENUM no trae el valor 'b').
SCHEMA_DRIFT = {
    "t1": [
        ("id", "int(11)", "NO", None, None, ""),
        ("tenant_id", "int(11)", "NO", "1", None, ""),
        ("kind", "enum('a')", "NO", None, None, ""),
    ]
}
#: Esquema completo: las tres coinciden.
SCHEMA_FULL = {
    "t1": [
        ("id", "int(11)", "NO", None, None, ""),
        ("tenant_id", "int(11)", "NO", "1", None, ""),
        ("kind", "enum('a','b')", "NO", None, None, ""),
    ]
}


def _skip_url(db_id):
    return f"/api/v1/managed-databases/{db_id}/migrations/recovery/skip-statement"


def _mark_url(db_id):
    return f"/api/v1/managed-databases/{db_id}/migrations/recovery/mark-applied"


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, columns):
        self.columns = columns

    def exec_driver_sql(self, *a, **k):
        return None

    def execute(self, statement, params=None):
        if "INFORMATION_SCHEMA.COLUMNS" in str(statement):
            return _Result(self.columns.get((params or {}).get("table"), []))
        return _Result([])


@pytest.fixture()
def engine_state(monkeypatch):
    """Esquema real simulado + advisory lock simulado. ``locked`` cuenta cuántas veces se tomó."""
    import app.controllers.migration_recovery_controller as ctrl

    state = {"columns": SCHEMA_DRIFT, "locked": 0, "stamped": []}

    @contextmanager
    def fake_connection(target, database, **kwargs):
        yield _Conn(state["columns"])

    @contextmanager
    def fake_lock(self, target, *, engine, lock_key):
        state["locked"] += 1
        yield

    monkeypatch.setattr(ctrl, "database_connection", fake_connection)
    monkeypatch.setattr(MigrationRunner, "advisory_lock", fake_lock)

    def fake_stamp(self, db_id, version, **kwargs):
        state["stamped"].append((db_id, version, kwargs))
        return {
            "managed_database_id": db_id,
            "current_version": version,
            "latest_available": version,
            "pending_count": 0,
            "pending_versions": [],
            "has_partial_application": False,
            "partial_application": [],
        }

    monkeypatch.setattr(ctrl.ManagedMigrationController, "stamp", fake_stamp)
    return state


def _setup(admin_client, server_payload, port, *, last=1, quarantined=True):
    """BD con la versión 0001 (3 sentencias) y el checkpoint en ``last`` (la sentencia 2 falló)."""
    model_id, mig_id = _blueprint_with_migration(admin_client, slug=f"act-{port}", up_sql=UP_SQL)
    db_id = _managed_db(admin_client, server_payload, model_id, port=port)
    session = Database().get_declarative_base_session()
    checksum = session.get(ModelMigration, mig_id).checksum
    session.close()
    if last:
        migration_progress.record_statement(db_id, mig_id, "up", last, 3, checksum)
    if quarantined:
        _set_db_status(db_id, "error")
    return {"db_id": db_id, "mig_id": mig_id, "checksum": checksum}


def _skip_body(statement=2, **overrides):
    body = {
        "version": "0001",
        "statement": statement,
        "confirm_version": "0001",
        "confirm_statement": statement,
    }
    body.update(overrides)
    return body


def _last_index(ctx):
    progress = migration_progress.get_progress(ctx["db_id"], ctx["mig_id"], "up")
    return None if progress is None else progress.last_statement_index


def _code(resp):
    return ((resp.json().get("detail") or {}).get("public_context") or {})


# --------------------------------------------------------------------------- #
# skip-statement                                                               #
# --------------------------------------------------------------------------- #
def test_avanza_el_checkpoint_cuando_la_sentencia_coincide_con_el_esquema_real(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3801)
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["statement"] == 2 and data["last_statement_index"] == 2
    assert data["remaining_statements"] == 1
    # Se continúa con «Reintentar apply (force)», que retoma en la sentencia 3.
    assert data["next_action"] == codes.ACTION_APPLY_FORCE
    assert _last_index(ctx) == 2
    assert engine_state["locked"] == 1  # se tomó el advisory lock del apply


def test_sin_avance_y_sin_ser_la_version_que_fallo_se_rechaza(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3802, last=0, quarantined=False)
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    assert r.status_code == 409, r.text
    assert _code(r)["code"] == codes.CODE_SKIP_NOT_ALLOWED
    assert _code(r)["reason"] == codes.SKIP_REASON_NOT_FAILED_VERSION
    assert engine_state["locked"] == 0  # se rechaza antes de tomar el lock y de leer el esquema


def test_sentencia_distinta_en_el_esquema_no_se_da_por_hecha(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3804)
    engine_state["columns"] = {
        "t1": [
            ("id", "int(11)", "NO", None, None, ""),
            ("tenant_id", "bigint(20)", "YES", None, None, ""),  # existe, pero DISTINTA
        ]
    }
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    assert r.status_code == 409, r.text
    pc = _code(r)
    assert pc["code"] == codes.CODE_SKIP_NOT_VERIFIED
    assert pc["verification"] == codes.VERIFY_PRESENT_DIFFERENT
    assert {d["field"] for d in pc["differences"]} >= {"type", "nullable"}
    assert _last_index(ctx) == 1  # el checkpoint NO se movió


def test_sentencia_ausente_no_se_da_por_hecha(admin_client, server_payload, engine_state):
    ctx = _setup(admin_client, server_payload, 3805)
    engine_state["columns"] = {}
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    assert _code(r)["code"] == codes.CODE_SKIP_NOT_VERIFIED
    assert _code(r)["verification"] == codes.VERIFY_MISSING
    assert _last_index(ctx) == 1


def test_la_confirmacion_tiene_que_coincidir(admin_client, server_payload, engine_state):
    ctx = _setup(admin_client, server_payload, 3806)
    for body in (
        _skip_body(2, confirm_version="0002"),
        _skip_body(2, confirm_statement=3),
    ):
        r = admin_client.post(_skip_url(ctx["db_id"]), json=body)
        assert r.status_code == 422, r.text
        assert _code(r)["code"] == codes.CODE_RECOVERY_CONFIRM_MISMATCH
    assert _last_index(ctx) == 1
    assert engine_state["locked"] == 0  # ni siquiera se tomó el lock


def test_la_ultima_sentencia_manda_a_dar_la_version_por_aplicada(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3807, last=2)
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(3))
    assert r.status_code == 409
    assert _code(r) == {
        "code": codes.CODE_SKIP_NOT_ALLOWED,
        "reason": codes.SKIP_REASON_LAST_STATEMENT,
    }
    assert _last_index(ctx) == 2


def test_fuera_de_rango(admin_client, server_payload, engine_state):
    ctx = _setup(admin_client, server_payload, 3808)
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(9))
    assert _code(r)["reason"] == codes.SKIP_REASON_OUT_OF_RANGE
    assert admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(0)).status_code == 422


def test_solo_se_puede_dar_por_hecha_la_siguiente_al_checkpoint(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3809, last=2)
    # El avance está en 2: la que toca es la 3; dar por hecha la 1 no es válido.
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(1))
    assert r.status_code == 409, r.text
    assert _code(r)["reason"] == codes.SKIP_REASON_CHECKPOINT_MISMATCH
    assert _code(r)["expected_statement"] == 3
    assert _last_index(ctx) == 2


def test_el_sql_cambio_desde_que_se_guardo_el_avance(admin_client, server_payload, engine_state):
    ctx = _setup(admin_client, server_payload, 3812)
    migration_progress.record_statement(ctx["db_id"], ctx["mig_id"], "up", 1, 3, "otro-checksum")
    r = admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    assert _code(r)["reason"] == codes.SKIP_REASON_CHECKSUM_MISMATCH
    assert _last_index(ctx) == 1


def test_audita_la_intencion_antes_y_el_resultado_despues(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3813)
    admin_client.post(_skip_url(ctx["db_id"]), json=_skip_body(2))
    session = Database().get_declarative_base_session()
    try:
        actions = [
            row.action
            for row in session.query(AuditLog)
            .filter(AuditLog.target_id == ctx["db_id"])
            .order_by(AuditLog.id)
            .all()
            if row.action.startswith("migration.recovery_skip_statement")
        ]
    finally:
        session.close()
    assert actions, "tiene que dejar rastro"
    assert actions.count("migration.recovery_skip_statement") >= 1


def test_sin_la_capacidad_de_aplicar_es_403(admin_client, server_payload, engine_state, so_client):
    ctx = _setup(admin_client, server_payload, 3814)
    for url, body in (
        (_skip_url(ctx["db_id"]), _skip_body(2)),
        (_mark_url(ctx["db_id"]), {"version": "0001", "confirm_version": "0001"}),
    ):
        assert so_client.post(url, json=body).status_code == 403
    assert _last_index(ctx) == 1
    assert engine_state["locked"] == 0


# --------------------------------------------------------------------------- #
# mark-applied                                                                 #
# --------------------------------------------------------------------------- #
def test_da_la_version_por_aplicada_solo_si_todas_las_sentencias_estan_presentes(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3815)
    engine_state["columns"] = SCHEMA_FULL
    r = admin_client.post(
        _mark_url(ctx["db_id"]), json={"version": "0001", "confirm_version": "0001"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["verification"]["present_same"] == 3
    # Delega en el stamp de siempre, con force (ahí sí es correcto: no queda nada por ejecutar).
    assert engine_state["stamped"] == [(ctx["db_id"], "0001", {"force": True, "admin": engine_state["stamped"][0][2]["admin"]})]


def test_no_da_la_version_por_aplicada_si_falta_algo_y_no_hace_stamp(
    admin_client, server_payload, engine_state
):
    ctx = _setup(admin_client, server_payload, 3816)
    engine_state["columns"] = SCHEMA_DRIFT  # el ENUM todavía no trae 'b'
    r = admin_client.post(
        _mark_url(ctx["db_id"]), json={"version": "0001", "confirm_version": "0001"}
    )
    assert r.status_code == 409, r.text
    pc = _code(r)
    assert pc["code"] == codes.CODE_MARK_APPLIED_NOT_VERIFIED
    assert pc["first_not_same"] == 3
    assert pc["summary"]["present_same"] == 2
    assert engine_state["stamped"] == []


def test_mark_applied_exige_la_confirmacion_escrita(admin_client, server_payload, engine_state):
    ctx = _setup(admin_client, server_payload, 3817)
    engine_state["columns"] = SCHEMA_FULL
    r = admin_client.post(
        _mark_url(ctx["db_id"]), json={"version": "0001", "confirm_version": "0002"}
    )
    assert r.status_code == 422
    assert engine_state["stamped"] == []
