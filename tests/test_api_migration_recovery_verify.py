"""
``POST /managed-databases/{db_id}/migrations/recovery/verify``: comprobación de las sentencias de
una versión contra el esquema REAL de la BD.

El motor remoto no existe en los tests: ``database_connection`` se reemplaza por una conexión
simulada que responde las dos consultas de ``INFORMATION_SCHEMA`` con el esquema que cada test
arma. Lo que se prueba es el contrato y la integración (sentencias numeradas como el checkpoint,
auditoría, capacidad, errores), no el motor.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_migration_recovery_verify``
"""

from contextlib import contextmanager

import pytest

from app.core.database import Database
from app.models.audit_log import AuditLog
from app.services import migration_recovery_catalog as codes
from app.services.db_admin import migration_progress
from tests.test_api_migrations_stamp_and_edit import _blueprint_with_migration, _managed_db

UP_SQL = (
    "CREATE TABLE t1 (id INT PRIMARY KEY);\n"
    "ALTER TABLE t1 ADD COLUMN tenant_id INT NOT NULL DEFAULT 1;\n"
    "ALTER TABLE t1 MODIFY COLUMN kind enum('a','b') NOT NULL"
)


def _url(db_id: int) -> str:
    return f"/api/v1/managed-databases/{db_id}/migrations/recovery/verify"


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _SchemaConn:
    """Conexión simulada: ``columns[tabla] = [(nombre, tipo, nulable, default, collation, comentario)]``."""

    def __init__(self, columns):
        self.columns = columns
        self.statements: list[str] = []

    def exec_driver_sql(self, sql, *a, **k):
        self.statements.append(sql)

    def execute(self, statement, params=None):
        text = str(statement)
        self.statements.append(text)
        if "INFORMATION_SCHEMA.COLUMNS" in text:
            return _Result(self.columns.get((params or {}).get("table"), []))
        return _Result([])


@pytest.fixture()
def schema(monkeypatch):
    """Instala la conexión simulada y devuelve un manejador para armar el esquema."""
    import app.controllers.migration_recovery_controller as ctrl

    state = {"conn": _SchemaConn({}), "opened": 0, "raise": None}

    @contextmanager
    def fake_connection(target, database, **kwargs):
        state["opened"] += 1
        if state["raise"] is not None:
            raise state["raise"]
        yield state["conn"]

    monkeypatch.setattr(ctrl, "database_connection", fake_connection)
    return state


def _setup(admin_client, server_payload, port, up_sql=UP_SQL):
    model_id, mig_id = _blueprint_with_migration(admin_client, slug=f"vf-{port}", up_sql=up_sql)
    db_id = _managed_db(admin_client, server_payload, model_id, port=port)
    return model_id, mig_id, db_id


def test_verifica_las_tres_sentencias_numeradas_como_el_checkpoint(
    admin_client, server_payload, schema
):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3701)
    schema["conn"] = _SchemaConn(
        {
            "t1": [
                ("id", "int(11)", "NO", None, None, ""),
                ("tenant_id", "int(11)", "NO", "1", None, ""),
                ("kind", "enum('a')", "NO", None, None, ""),
            ]
        }
    )
    r = admin_client.post(_url(db_id), json={"version": "0001"})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["version"] == "0001" and data["engine"] in ("mysql", "mariadb")
    assert [s["seq"] for s in data["statements"]] == [1, 2, 3]
    assert [s["verification"] for s in data["statements"]] == [
        codes.VERIFY_PRESENT_SAME,
        codes.VERIFY_PRESENT_SAME,
        codes.VERIFY_PRESENT_DIFFERENT,  # el ENUM del esquema real todavía no trae el valor 'b'
    ]
    assert data["all_present_same"] is False
    assert data["summary"] == {
        "total": 3, "present_same": 2, "present_different": 1, "missing": 0, "not_verifiable": 0,
    }
    third = data["statements"][2]
    assert third["differences"][0]["field"] == "type"
    assert "position" in data["statements"][1]["not_compared"]


def test_todo_presente_marca_all_present_same(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3702)
    schema["conn"] = _SchemaConn(
        {
            "t1": [
                ("id", "int(11)", "NO", None, None, ""),
                ("tenant_id", "int(11)", "NO", "1", None, ""),
                ("kind", "enum('a','b')", "NO", None, None, ""),
            ]
        }
    )
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    assert data["all_present_same"] is True


def test_tabla_inexistente_es_missing(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3703)
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    assert [s["verification"] for s in data["statements"]] == [codes.VERIFY_MISSING] * 3
    assert data["all_present_same"] is False


def test_marca_cuales_sentencias_ya_estan_en_el_checkpoint(admin_client, server_payload, schema):
    _model, mig_id, db_id = _setup(admin_client, server_payload, 3704)
    from app.core.database import Database
    from app.models.model_migration import ModelMigration

    session = Database().get_declarative_base_session()
    checksum = session.get(ModelMigration, mig_id).checksum
    session.close()
    migration_progress.record_statement(db_id, mig_id, "up", 1, 3, checksum)
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    assert [s["checkpoint_applied"] for s in data["statements"]] == [True, False, False]


def test_sin_checkpoint_no_afirma_nada_del_avance(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3705)
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    assert all(s["checkpoint_applied"] is None for s in data["statements"])


def test_solo_ejecuta_select_y_abre_una_sola_conexion(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3706)
    admin_client.post(_url(db_id), json={"version": "0001"})
    assert schema["opened"] == 1
    for statement in schema["conn"].statements:
        assert statement.lstrip().upper().startswith(("SELECT", "SET SESSION TRANSACTION READ ONLY"))


def test_queda_auditado_como_lectura_que_toco_el_motor(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3707)
    admin_client.post(_url(db_id), json={"version": "0001"})
    session = Database().get_declarative_base_session()
    try:
        row = (
            session.query(AuditLog)
            .filter(AuditLog.action == "migration.recovery_verify")
            .order_by(AuditLog.id.desc())
            .first()
        )
    finally:
        session.close()
    assert row is not None and row.target_id == db_id
    assert row.touched_engine is True


def test_version_inexistente_es_404(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3708)
    r = admin_client.post(_url(db_id), json={"version": "0099"})
    assert r.status_code == 404, r.text
    assert schema["opened"] == 0  # no se abre conexión por una versión que no existe


def test_version_con_formato_invalido_es_422(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3709)
    assert admin_client.post(_url(db_id), json={"version": "x'; DROP"}).status_code == 422
    assert admin_client.post(_url(db_id), json={}).status_code == 422


def test_bd_sin_blueprint_es_409_con_codigo(admin_client, server_payload, schema):
    from tests.test_api_migration_recovery import _sibling_db  # noqa: F401  (molde de BD hermana)

    model_id, _mig, db_id = _setup(admin_client, server_payload, 3710)
    session = Database().get_declarative_base_session()
    from app.models.managed_database import ManagedDatabase

    session.get(ManagedDatabase, db_id).model_id = None
    session.commit()
    session.close()
    r = admin_client.post(_url(db_id), json={"version": "0001"})
    assert r.status_code == 409, r.text
    assert (r.json().get("detail") or {}).get("public_context", {}).get("code") == codes.CODE_RECOVERY_NO_BLUEPRINT


def test_error_de_conexion_se_traduce_sin_volcar_el_error_del_motor(
    admin_client, server_payload, schema
):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3711)
    schema["raise"] = RuntimeError("(2003, \"Can't connect to server on '10.9.9.9:3306' password=secreto\")")
    r = admin_client.post(_url(db_id), json={"version": "0001"})
    assert r.status_code >= 500 or r.status_code == 502, r.text
    assert "secreto" not in r.text and "10.9.9.9" not in r.text


def test_no_existe_la_bd(admin_client, schema):
    assert admin_client.post(_url(999999), json={"version": "0001"}).status_code == 404


def test_sin_la_capacidad_de_aplicar_responde_403_y_no_abre_conexion(
    admin_client, server_payload, schema, so_client
):
    """``blueprints.apply``: la verificación usa la credencial privilegiada del gateway, así que
    una cuenta que solo ve (un viewer con política) no puede dispararla."""
    _model, _mig, db_id = _setup(admin_client, server_payload, 3712)
    r = so_client.post(_url(db_id), json={"version": "0001"})
    assert r.status_code == 403, r.text
    assert schema["opened"] == 0


def test_avisa_cuando_el_avance_guardado_va_atrasado(admin_client, server_payload, schema):
    """El checkpoint dice 1, pero la sentencia 3 ya está en la base: un intento previo ejecutó más
    de lo que registró (el DDL de MySQL/MariaDB no es transaccional)."""
    _model, mig_id, db_id = _setup(admin_client, server_payload, 3720)
    from app.models.model_migration import ModelMigration

    session = Database().get_declarative_base_session()
    checksum = session.get(ModelMigration, mig_id).checksum
    session.close()
    migration_progress.record_statement(db_id, mig_id, "up", 1, 3, checksum)
    schema["conn"] = _SchemaConn(
        {
            "t1": [
                ("id", "int(11)", "NO", None, None, ""),
                ("tenant_id", "int(11)", "NO", "1", None, ""),
                ("kind", "enum('a','b')", "NO", None, None, ""),
            ]
        }
    )
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    # La 2 es la que toca (el avance está en 1); la 3 ya está presente: va más allá del avance.
    assert data["beyond_checkpoint"] == [3]


def test_sin_checkpoint_no_hay_atraso_que_avisar(admin_client, server_payload, schema):
    _model, _mig, db_id = _setup(admin_client, server_payload, 3721)
    data = admin_client.post(_url(db_id), json={"version": "0001"}).json()["data"]
    assert data["beyond_checkpoint"] == []

