"""
``GET /managed-databases/{db_id}/migrations/recovery``: diagnóstico de recuperación de una BD con
migración fallida.

El motor remoto no existe en los tests: el fallo se produce con el apply real del gateway y un
``MigrationRunner`` parcheado (mismo patrón que ``test_api_migrations_stamp_and_edit``); el
checkpoint y el manifiesto se escriben directo en la BD de metadatos. El endpoint no abre
conexión a ningún motor, así que tampoco hace falta parchear nada para leerlo.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_migration_recovery``
"""

from datetime import datetime

from app.core.actor import Actor
from app.core.database import Database
from app.models.managed_database import ManagedDatabase
from app.models.model_migration import ModelMigration
from app.models.model_migration_statement import ModelMigrationStatement
from app.services import migration_recovery_catalog as codes
from app.services.capability_catalog import Capability
from app.services.db_admin import migration_progress
from app.services.db_admin.migrations import MigrationResult, MigrationRunner
from tests.test_api_migrations_stamp_and_edit import (
    _blueprint_with_migration,
    _managed_db,
    _set_db_status,
)

#: Tres sentencias con su tipo de objeto y reverso (la 3 sin reverso: no importa, no se aplicó).
_MANIFEST = [
    ("CREATE TABLE t1 (id INT PRIMARY KEY)", "DROP TABLE t1", "table", "t1"),
    ("ALTER TABLE t1 ADD COLUMN tenant_id INT", "ALTER TABLE t1 DROP COLUMN tenant_id", "column", "t1.tenant_id"),
    ("CREATE INDEX ix_t1_tenant ON t1 (tenant_id)", None, "index", "t1.ix_t1_tenant"),
]


def _url(db_id: int) -> str:
    return f"/api/v1/managed-databases/{db_id}/migrations/recovery"


def _actions(data: dict) -> dict:
    return {a["key"]: (a["available"], a["blocked_reason"]) for a in data["actions"]}


def _pin_manifest(mig_id: int) -> str:
    """
    Escribe el manifiesto de la versión para MySQL y devuelve su checksum. Las sentencias se
    toman del ``up_sql`` YA guardado, para que ``usable_manifest`` reproduzca el texto exacto.
    """
    session = Database().get_declarative_base_session()
    try:
        migration = session.get(ModelMigration, mig_id)
        stored = (migration.up_sql_mysql or migration.up_sql).split(";\n")
        assert len(stored) == len(_MANIFEST), stored
        migration.source_engine = "mysql"
        for seq, (up, (_, down, object_type, object_name)) in enumerate(
            zip(stored, _MANIFEST), start=1
        ):
            session.add(
                ModelMigrationStatement(
                    model_migration_id=mig_id, seq=seq, engine="mysql", up_sql=up,
                    down_sql=down, down_confirmed=down is not None,
                    object_type=object_type, object_name=object_name,
                )
            )
        session.commit()
        return migration.checksum
    finally:
        session.close()


def _fail_apply(admin_client, monkeypatch, db_id: int, mig_id: int) -> None:
    """Apply real del gateway con el runner parcheado: falla en la sentencia 3 de 3."""
    failed = MigrationResult(
        migration_id=mig_id, version="0001", status="failed",
        error="(1061) Duplicate key name 'ix_t1_tenant'", execution_ms=7,
        applied_at=datetime(2026, 11, 27, 9, 0, 0),
        statement_total=3, failed_at_statement_index=3, engine_version="8.0.36",
    )
    monkeypatch.setattr(MigrationRunner, "get_current_version", lambda self, *a, **k: None)
    monkeypatch.setattr(MigrationRunner, "apply", lambda self, *a, **k: [failed])
    # ``leave``: sin esto la auto-reconciliación intentaría deshacer contra un motor inexistente.
    r = admin_client.post(
        f"/api/v1/managed-databases/{db_id}/migrations/apply", params={"on_failure": "leave"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["quarantined"] is True


def _set_model_version(db_id: int, version: str | None) -> None:
    session = Database().get_declarative_base_session()
    try:
        session.get(ManagedDatabase, db_id).model_version = version
        session.commit()
    finally:
        session.close()


def _sibling_db(admin_client, db_id: int, model_id: int, name: str) -> int:
    """Otra BD del MISMO blueprint en el mismo servidor (sin crear servidor ni dueño nuevos)."""
    base = admin_client.get(f"/api/v1/managed-databases/{db_id}").json()["data"]
    r = admin_client.post(
        "/api/v1/managed-databases",
        json={
            "name": name, "server_id": base["server_id"], "owner_id": base["owner_id"],
            "model_id": model_id,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


# --------------------------------------------------------------------------- #
# BD sana                                                                      #
# --------------------------------------------------------------------------- #
def test_healthy_database_has_no_failure_and_can_apply(admin_client, server_payload):
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-healthy")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3601)

    r = admin_client.get(_url(db_id))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["managed_database_id"] == db_id
    assert data["state"] == "healthy"
    assert data["failure"] is None
    assert data["progress"] is None
    assert data["statements"] == []
    assert data["sql_frozen"] is False
    assert data["blueprint"]["latest_version"] == "0001"
    assert data["blueprint"]["latest_version_name"] == "m1"
    assert data["server"]["engine"] == "mysql"
    assert data["server"]["engine_version"] is None
    assert data["current_version"] is None
    assert _actions(data) == {
        "reconcile": (False, codes.REASON_NO_PARTIAL_PROGRESS),
        "edit_version": (True, None),
        "clear_state": (False, codes.REASON_NOT_QUARANTINED),
        "skip_statement": (False, codes.REASON_NOT_QUARANTINED),
        "mark_failed_version": (False, codes.REASON_NOT_QUARANTINED),
        "apply": (True, None),
        "apply_force": (False, codes.REASON_NOT_QUARANTINED),
    }
    bdbs = data["blueprint_databases"]
    assert bdbs["source"] == "inventory"
    assert bdbs["summary"] == {
        "total": 1, "up_to_date": 0, "behind": 0, "never_applied": 1, "error": 0,
    }
    assert [item["managed_database_id"] for item in bdbs["items"]] == [db_id]


# --------------------------------------------------------------------------- #
# Cuarentena por migración, con avance parcial y manifiesto                    #
# --------------------------------------------------------------------------- #
def test_quarantined_by_migration_with_partial_progress_and_manifest(
    admin_client, server_payload, monkeypatch
):
    model_id, mig_id = _blueprint_with_migration(
        admin_client, slug="rec-partial", up_sql=";\n".join(up for up, *_ in _MANIFEST)
    )
    checksum = _pin_manifest(mig_id)
    db_id = _managed_db(admin_client, server_payload, model_id, port=3602)
    # El checkpoint que el runner real habría dejado: 2 de 3 sentencias aplicadas.
    migration_progress.record_statement(db_id, mig_id, "up", 1, 3, checksum)
    migration_progress.record_statement(db_id, mig_id, "up", 2, 3, checksum)
    _fail_apply(admin_client, monkeypatch, db_id, mig_id)

    r = admin_client.get(_url(db_id))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["state"] == "quarantined_by_migration"

    failure = data["failure"]
    assert failure["version"] == "0001"
    assert failure["version_name"] == "m1"
    assert failure["failed_statement_index"] == 3
    assert failure["total_statements"] == 3
    assert failure["engine_version"] == "8.0.36"
    assert failure["applied_checksum"] == checksum
    # El nombre del índice sobrevive al saneado: es metadata del esquema, no un dato.
    assert failure["error"] == "(1061) Duplicate key name 'ix_t1_tenant'"
    assert failure["error_code"]
    assert failure["actor_username"] == "admin"

    assert data["progress"] == {
        "version": "0001", "applied_statements": 2, "total_statements": 3,
        "manifest_available": True, "reconcilable": True, "reconcilable_with_force": False,
        "reason": None,
    }
    # Hay avance parcial: el SQL no se puede editar.
    assert data["sql_frozen"] is True

    statements = data["statements"]
    assert [s["kind"] for s in statements] == ["table", "column", "index"]
    assert [s["progress_state"] for s in statements] == ["applied", "applied", "failed_here"]
    assert [s["reversible"] for s in statements] == [True, True, False]
    assert {s["verification"] for s in statements} == {"not_checked"}
    assert statements[1]["sql_preview"] == "ALTER TABLE t1 ADD COLUMN tenant_id INT"

    assert _actions(data) == {
        "reconcile": (True, None),
        "edit_version": (False, codes.REASON_PARTIAL_PROGRESS_BLOCKS_EDIT),
        # Hay una vía que SÍ deshace: limpiar el estado no deshace nada y queda bloqueado.
        "clear_state": (False, codes.REASON_RECONCILE_FIRST),
        "skip_statement": (False, codes.REASON_LAST_STATEMENT),
        "mark_failed_version": (True, None),
        "apply": (False, codes.REASON_QUARANTINED),
        # El cierre de una reconciliación hecha a mano: retoma y reintenta la sentencia que falló.
        "apply_force": (True, None),
    }

    [attempt] = data["attempts"]
    assert attempt["status"] == "failed"
    assert attempt["direction"] == "up"
    assert attempt["version_name"] == "m1"
    assert attempt["failed_statement_index"] == 3

    assert data["server"]["engine_version"] == "8.0.36"
    assert data["blueprint_databases"]["summary"]["error"] == 1
    assert data["blueprint_databases"]["items"][0]["state"] == "error"
    assert data["blueprint_databases"]["items"][0]["engine_version"] == "8.0.36"

    # El historial expone las columnas nuevas con el MISMO saneado (helper compartido).
    [event] = admin_client.get(f"/api/v1/managed-databases/{db_id}/migrations/history").json()[
        "data"
    ]
    assert event["failed_statement_index"] == 3
    assert event["engine_version"] == "8.0.36"
    assert event["version_name"] == "m1"
    assert event["error"] == failure["error"]


def test_without_checkpoint_the_statements_are_unknown(admin_client, server_payload, monkeypatch):
    """Sin checkpoint no se puede afirmar qué corrió: todas ``unknown``, y no hay qué deshacer."""
    model_id, mig_id = _blueprint_with_migration(
        admin_client, slug="rec-nockpt", up_sql=";\n".join(up for up, *_ in _MANIFEST)
    )
    _pin_manifest(mig_id)
    db_id = _managed_db(admin_client, server_payload, model_id, port=3603)
    _fail_apply(admin_client, monkeypatch, db_id, mig_id)

    data = admin_client.get(_url(db_id)).json()["data"]
    assert data["state"] == "quarantined_by_migration"
    assert data["progress"] is None
    assert {s["progress_state"] for s in data["statements"]} == {"unknown"}
    # Sin checkpoint, el total sale del manifiesto.
    assert data["failure"]["total_statements"] == 3
    assert _actions(data)["reconcile"] == (False, codes.REASON_NO_PARTIAL_PROGRESS)
    assert _actions(data)["edit_version"] == (True, None)
    # Primer fallo de la BD: no hay versión anterior a la cual apuntar el stamp.
    assert _actions(data)["clear_state"] == (False, codes.REASON_NO_PREVIOUS_VERSION)


# --------------------------------------------------------------------------- #
# Cuarentena que NO vino de una migración                                      #
# --------------------------------------------------------------------------- #
def test_quarantined_other_does_not_invent_a_migration_cause(admin_client, server_payload):
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-other")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3604)
    _set_db_status(db_id, "error")

    data = admin_client.get(_url(db_id)).json()["data"]
    assert data["state"] == "quarantined_other"
    assert data["failure"] is None
    assert data["statements"] == []
    assert data["attempts"] == []
    assert _actions(data)["clear_state"] == (False, codes.REASON_NO_PREVIOUS_VERSION)
    assert _actions(data)["apply"] == (False, codes.REASON_QUARANTINED)


# --------------------------------------------------------------------------- #
# BDs del blueprint                                                            #
# --------------------------------------------------------------------------- #
def test_blueprint_databases_are_classified_from_the_inventory(admin_client, server_payload):
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-fleet")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3605)
    sibling = _sibling_db(admin_client, db_id, model_id, "appdb_b")
    _set_model_version(sibling, "0001")

    data = admin_client.get(_url(db_id)).json()["data"]
    summary = data["blueprint_databases"]["summary"]
    assert summary == {"total": 2, "up_to_date": 1, "behind": 0, "never_applied": 1, "error": 0}
    by_id = {item["managed_database_id"]: item for item in data["blueprint_databases"]["items"]}
    assert by_id[sibling]["state"] == "up_to_date"
    assert by_id[sibling]["version_name"] == "m1"
    assert by_id[sibling]["server_name"] == "srv-test"
    assert by_id[db_id]["state"] == "never_applied"


def test_without_databases_read_only_the_summary_travels(
    admin_client, server_payload, monkeypatch
):
    """
    Ningún rol tiene ``blueprints.read`` sin ``databases.read``, pero una capacidad puntual sí
    podría dejarlo así: se simula quitándole solo esa al actor.
    """
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-nodbread")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3606)
    _sibling_db(admin_client, db_id, model_id, "appdb2")
    real_has = Actor.has
    monkeypatch.setattr(
        Actor, "has", lambda self, cap: cap != Capability.DATABASES_READ and real_has(self, cap)
    )

    r = admin_client.get(_url(db_id))
    assert r.status_code == 200, r.text
    bdbs = r.json()["data"]["blueprint_databases"]
    assert bdbs["items"] == []
    assert bdbs["summary"]["total"] == 2


# --------------------------------------------------------------------------- #
# Errores                                                                      #
# --------------------------------------------------------------------------- #
def test_unknown_database_is_404(admin_client):
    r = admin_client.get(_url(999_999))
    assert r.status_code == 404, r.text


def test_database_without_blueprint_is_409_with_code(admin_client, server_payload):
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-nobp")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3608)
    session = Database().get_declarative_base_session()
    try:
        session.get(ManagedDatabase, db_id).model_id = None
        session.commit()
    finally:
        session.close()

    r = admin_client.get(_url(db_id))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["public_context"]["code"] == codes.CODE_RECOVERY_NO_BLUEPRINT


def test_requires_authentication(client):
    assert client.get(_url(1)).status_code == 401


# --------------------------------------------------------------------------- #
# Costo: sin N+1 sobre las BDs del blueprint                                   #
# --------------------------------------------------------------------------- #
def _count_queries(admin_client, db_id: int) -> int:
    from sqlalchemy import event

    engine = Database().engine
    statements: list[str] = []

    def _count(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", _count)
    try:
        r = admin_client.get(_url(db_id))
    finally:
        event.remove(engine, "before_cursor_execute", _count)
    assert r.status_code == 200, r.text
    return len(statements)


def test_query_count_does_not_grow_with_the_blueprint_databases(admin_client, server_payload):
    """
    El costo del diagnóstico es fijo: agregar BDs al blueprint no agrega consultas (una sola
    lectura de las BDs con sus joins y una de la versión del motor por servidor).
    """
    model_id, _ = _blueprint_with_migration(admin_client, slug="rec-cost")
    db_id = _managed_db(admin_client, server_payload, model_id, port=3609)
    with_one = _count_queries(admin_client, db_id)
    assert with_one > 0  # el contador mide algo: un 0 == 0 no probaría nada
    for name in ("cost_b", "cost_c", "cost_d"):
        _sibling_db(admin_client, db_id, model_id, name)
    assert _count_queries(admin_client, db_id) == with_one
