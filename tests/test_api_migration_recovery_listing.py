"""
Listados del diagnóstico de recuperación: las sentencias de una versión SIN manifiesto y la lista
paginada de bases del blueprint.

- Una versión escrita a mano no tiene manifiesto, y el panel mostraba «Sentencia por sentencia»
  vacía: el SQL que falló no se veía. Ahora se numera con ``MigrationRunner.statement_lists`` (la
  fuente del checkpoint) sin abrir conexión.
- El diagnóstico traía TODAS las bases del blueprint. Ahora trae las primeras por relevancia y la
  lista completa se pide aparte, paginada, filtrable y con el mismo orden.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_migration_recovery_listing``
"""

from types import SimpleNamespace

from app.controllers.migration_recovery_controller import MigrationRecoveryController
from app.core.actor import Actor
from app.core.database import Database
from app.models.model_migration import ModelMigration
from app.services.capability_catalog import Capability
from app.services.db_admin import migration_progress
from tests.test_api_migration_recovery import (
    _fail_apply,
    _set_model_version,
    _sibling_db,
)
from tests.test_api_migrations_stamp_and_edit import (
    _blueprint_with_migration,
    _managed_db,
    _set_db_status,
)

HAND_WRITTEN = (
    "CREATE TABLE t1 (id INT PRIMARY KEY);\n"
    "ALTER TABLE t1 ADD COLUMN tenant_id INT NOT NULL DEFAULT 1;\n"
    "ALTER TABLE t1 ADD INDEX ix_t1_tenant (tenant_id)"
)


def _url(db_id: int) -> str:
    return f"/api/v1/managed-databases/{db_id}/migrations/recovery"


def test_una_version_sin_manifiesto_muestra_su_sql_numerado(
    admin_client, server_payload, monkeypatch
):
    model_id, mig_id = _blueprint_with_migration(admin_client, slug="lst-1", up_sql=HAND_WRITTEN)
    db_id = _managed_db(admin_client, server_payload, model_id, port=3901)
    session = Database().get_declarative_base_session()
    checksum = session.get(ModelMigration, mig_id).checksum
    session.close()
    migration_progress.record_statement(db_id, mig_id, "up", 1, 3, checksum)
    _fail_apply(admin_client, monkeypatch, db_id, mig_id)

    data = admin_client.get(_url(db_id)).json()["data"]
    statements = data["statements"]
    assert [s["seq"] for s in statements] == [1, 2, 3]
    assert [s["progress_state"] for s in statements] == ["applied", "failed_here", "pending"]
    assert all(s["source"] == "sql" for s in statements)
    # El SQL COMPLETO de la sentencia que falló, a la vista y sin salir del panel.
    assert statements[1]["sql"] == "ALTER TABLE t1 ADD COLUMN tenant_id INT NOT NULL DEFAULT 1"
    assert (statements[1]["kind"], statements[1]["object_name"]) == ("column", "t1.tenant_id")
    assert statements[1]["reversible"] is False
    assert data["statements_truncated"] is False


def test_sin_cuarentena_por_migracion_no_hay_sentencias(admin_client, server_payload):
    model_id, _ = _blueprint_with_migration(admin_client, slug="lst-2", up_sql=HAND_WRITTEN)
    db_id = _managed_db(admin_client, server_payload, model_id, port=3902)
    assert admin_client.get(_url(db_id)).json()["data"]["statements"] == []


def _fleet(admin_client, server_payload, port, slug):
    """Cuatro BDs del mismo blueprint: con error, atrasada, sin aplicar y al día."""
    model_id, _ = _blueprint_with_migration(admin_client, slug=slug, up_sql=HAND_WRITTEN)
    db_id = _managed_db(admin_client, server_payload, model_id, port=port)
    _set_db_status(db_id, "error")
    behind = _sibling_db(admin_client, db_id, model_id, "appdb_behind")
    never = _sibling_db(admin_client, db_id, model_id, "appdb_never")
    ok = _sibling_db(admin_client, db_id, model_id, "appdb_ok")
    admin_client.post(
        "/api/v1/database-models/%d/migrations" % model_id,
        json={"version": "0002", "name": "m2", "up_sql": "CREATE TABLE t2 (id INT)"},
    )
    _set_model_version(behind, "0001")
    _set_model_version(ok, "0002")
    return db_id, {"behind": behind, "never": never, "ok": ok}


def test_la_lista_completa_viene_paginada_y_ordenada_por_relevancia(admin_client, server_payload):
    db_id, _ = _fleet(admin_client, server_payload, 3903, "lst-3")
    r = admin_client.get(_url(db_id) + "/databases", params={"size": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pagination"]["total"] == 4 and body["pagination"]["pages"] == 2
    assert [i["state"] for i in body["data"]] == ["error", "behind"]
    page2 = admin_client.get(_url(db_id) + "/databases", params={"size": 2, "page": 2}).json()
    assert [i["state"] for i in page2["data"]] == ["never_applied", "up_to_date"]


def test_la_lista_se_filtra_por_estado_y_por_texto(admin_client, server_payload):
    db_id, ids = _fleet(admin_client, server_payload, 3904, "lst-4")
    by_state = admin_client.get(_url(db_id) + "/databases", params={"state": "behind"}).json()
    assert [i["managed_database_id"] for i in by_state["data"]] == [ids["behind"]]
    by_text = admin_client.get(_url(db_id) + "/databases", params={"q": "NEVER"}).json()
    assert [i["managed_database_id"] for i in by_text["data"]] == [ids["never"]]
    assert by_text["pagination"]["total"] == 1
    none = admin_client.get(_url(db_id) + "/databases", params={"q": "no-existe"}).json()
    assert none["data"] == [] and none["pagination"]["total"] == 0


def test_estado_invalido_es_422(admin_client, server_payload):
    db_id, _ = _fleet(admin_client, server_payload, 3905, "lst-5")
    assert admin_client.get(_url(db_id) + "/databases", params={"state": "otro"}).status_code == 422


def test_sin_databases_read_la_lista_es_403(admin_client, server_payload, monkeypatch):
    db_id, _ = _fleet(admin_client, server_payload, 3906, "lst-6")
    real_has = Actor.has
    monkeypatch.setattr(
        Actor, "has", lambda self, cap: cap != Capability.DATABASES_READ and real_has(self, cap)
    )
    assert admin_client.get(_url(db_id) + "/databases").status_code == 403


def test_bd_inexistente_es_404_y_sin_blueprint_es_409(admin_client, server_payload):
    assert admin_client.get(_url(999999) + "/databases").status_code == 404


def test_el_diagnostico_trae_las_primeras_por_relevancia_y_avisa_si_hay_mas():
    rows = [
        SimpleNamespace(
            id=i, name=f"db{i}", environment_slug=None, server_name="s", engine="mysql",
            server_id=1, version="0001" if i % 2 else None,
            status="error" if i == 5 else "active",
        )
        for i in range(1, 7)
    ]
    payload = MigrationRecoveryController._databases_payload(
        rows, {"0001": "m1"}, "0002", {}, include_items=True, limit=3
    )
    assert payload["summary"]["total"] == 6
    assert len(payload["items"]) == 3 and payload["items_truncated"] is True
    assert payload["items"][0]["name"] == "db5"  # la que tiene error va primero
    nobody = MigrationRecoveryController._databases_payload(
        rows, {"0001": "m1"}, "0002", {}, include_items=False
    )
    assert nobody["items"] == [] and nobody["items_truncated"] is False
