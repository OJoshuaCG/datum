"""
Orden y costo del guard que protege el SQL de una versión de blueprint ya aplicada.

Dos propiedades, ambas nacidas de un caso real (una versión aplicada en 10 BDs con un servidor
caído):

1. El avance PARCIAL se revisa ANTES de leer los motores, tanto en el PATCH como en el preview.
   Sale de la BD del gateway: si se revisaba después, el operador esperaba la lectura en vivo
   completa para recibir un 409 que ya se podía responder, y el preview emitía un token que el
   PATCH rechazaba.
2. Un servidor que no responde se paga UNA vez por recorrido: las demás BDs de ese servidor
   quedan ilegibles sin reconectar. El veredicto no cambia (ilegible bloquea, fail-closed);
   solo llega antes.
"""

from datetime import UTC, datetime

import pytest

from app.core.database import Database
from app.exceptions import AppHttpException
from app.models.database_migration_history import DatabaseMigrationHistory
from app.models.enums import MigrationStatus
from app.models.managed_database import ManagedDatabase
from app.services.db_admin import migration_progress

ORIG = "CREATE TABLE users (id INT PRIMARY KEY)"
NUEVO = "CREATE TABLE users (id INT PRIMARY KEY, name VARCHAR(100))"


def _public_context(resp) -> dict:
    return (resp.json().get("detail") or {}).get("public_context") or {}


def _unreachable(code: str = "2003") -> AppHttpException:
    """Lo que ``map_driver_error`` produce cuando el servidor no responde."""
    return AppHttpException(
        message="No se pudo conectar al servidor de base de datos destino.",
        status_code=502,
        context={"remote_error_code": code},
    )


@pytest.fixture()
def blueprint(admin_client, monkeypatch):
    """Blueprint con 0001 aplicada en tres BDs: dos en el servidor 1 y una en el servidor 2.

    ``reads`` registra cada lectura de versión que llega al motor (servidor, base). El
    comportamiento de cada servidor se programa en ``behavior``.
    """
    import app.controllers.model_migration_controller as ctrl_mod
    from app.services.db_admin.migrations import MigrationRunner

    reads: list[tuple[int, str]] = []
    behavior: dict[int, object] = {}  # server_id -> versión (str) o excepción a lanzar

    monkeypatch.setattr(ctrl_mod, "get_server_or_404", lambda s, sid: sid)
    monkeypatch.setattr(ctrl_mod, "build_target", lambda sid: sid)

    def fake_version(self, target, db_name, slug):
        reads.append((target, db_name))
        outcome = behavior.get(target, "0001")
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(MigrationRunner, "get_current_version", fake_version)

    model_id = admin_client.post(
        "/api/v1/database-models", json={"name": "WA", "slug": "wa"}
    ).json()["data"]["id"]
    r = admin_client.post(
        f"/api/v1/database-models/{model_id}/migrations",
        json={"version": "0001", "name": "inicial", "up_sql": ORIG},
    )
    assert r.status_code == 201, r.text
    migration_id = r.json()["data"]["id"]

    session = Database().get_declarative_base_session()
    for name, server_id in (("wa_a", 1), ("wa_b", 1), ("wa_c", 2)):
        session.add(
            ManagedDatabase(
                name=name, server_id=server_id, owner_id=1,
                model_id=model_id, model_version="0001",
            )
        )
    session.flush()
    ids = {row.name: row.id for row in session.query(ManagedDatabase).all()}
    for db_id in ids.values():
        session.add(
            DatabaseMigrationHistory(
                managed_database_id=db_id,
                model_migration_id=migration_id,
                applied_at=datetime.now(UTC),
                status=MigrationStatus.applied,
            )
        )
    session.commit()
    session.close()
    return {
        "model_id": model_id,
        "migration_id": migration_id,
        "db_ids": ids,
        "reads": reads,
        "behavior": behavior,
    }


def _patch(client, model_id):
    return client.patch(
        f"/api/v1/database-models/{model_id}/migrations/0001", json={"up_sql": NUEVO}
    )


def _preview(client, model_id):
    return client.post(
        f"/api/v1/database-models/{model_id}/migrations/0001/edit-preview",
        json={"up_sql": NUEVO},
    )


# --------------------------------------------------------------------------- #
# 1. El avance parcial va primero                                              #
# --------------------------------------------------------------------------- #
@pytest.fixture()
def with_partial_progress(blueprint):
    migration_progress.record_statement(
        blueprint["db_ids"]["wa_a"], blueprint["migration_id"], "up", 1, 3, "chk"
    )
    return blueprint


def test_patch_con_avance_parcial_responde_sin_leer_los_motores(admin_client, with_partial_progress):
    r = _patch(admin_client, with_partial_progress["model_id"])
    assert r.status_code == 409, r.text
    pc = _public_context(r)
    assert pc["code"] == "model_migration.partial_application"
    assert pc["incomplete_progress"][0]["managed_database_id"] == with_partial_progress["db_ids"]["wa_a"]
    # La lectura en vivo no llegó a ocurrir: el 409 salió de la BD del gateway.
    assert with_partial_progress["reads"] == []


def test_preview_con_avance_parcial_no_emite_token_ni_lee_los_motores(
    admin_client, with_partial_progress
):
    r = _preview(admin_client, with_partial_progress["model_id"])
    assert r.status_code == 409, r.text
    assert _public_context(r)["code"] == "model_migration.partial_application"
    assert with_partial_progress["reads"] == []


def test_sin_avance_parcial_el_freeze_sigue_siendo_el_de_siempre(admin_client, blueprint):
    r = _patch(admin_client, blueprint["model_id"])
    assert r.status_code == 409, r.text
    assert _public_context(r)["code"] == "model_migration.sql_frozen"


# --------------------------------------------------------------------------- #
# 2. Un servidor caído se paga una sola vez                                    #
# --------------------------------------------------------------------------- #
def test_servidor_caido_se_lee_una_sola_vez_y_sus_bds_siguen_bloqueando(admin_client, blueprint):
    blueprint["behavior"][1] = _unreachable("2003")
    r = _patch(admin_client, blueprint["model_id"])
    assert r.status_code == 409, r.text

    servers_read = [server for server, _ in blueprint["reads"]]
    # Servidor 1: un solo intento (la segunda BD de ese servidor no reconecta). Servidor 2: uno.
    assert servers_read.count(1) == 1
    assert servers_read.count(2) == 1

    blocking = {b["managed_database_id"]: b for b in _public_context(r)["blocking_databases"]}
    # Fail-closed intacto: las DOS BDs del servidor caído bloquean como ilegibles, y la del
    # servidor sano bloquea porque de verdad sigue en la versión.
    assert blocking[blueprint["db_ids"]["wa_a"]]["reason"] == "unreadable"
    assert blocking[blueprint["db_ids"]["wa_b"]]["reason"] == "unreadable"
    assert blocking[blueprint["db_ids"]["wa_c"]]["reason"] == "still_applied"


def test_un_timeout_de_sentencia_no_corta_el_servidor(admin_client, blueprint):
    """2013 es un timeout de sentencia: puede ser de UNA BD, así que no se generaliza."""
    blueprint["behavior"][1] = AppHttpException(
        message="La operación en el servidor destino excedió el tiempo de espera.",
        status_code=504,
        context={"remote_error_code": "2013"},
    )
    _patch(admin_client, blueprint["model_id"])
    servers_read = [server for server, _ in blueprint["reads"]]
    assert servers_read.count(1) == 2


def test_un_error_de_conexion_de_credencial_no_corta_el_servidor(admin_client, blueprint):
    """1045 mapea a 502 pero es la cuenta, no el servidor: no entra en el corte."""
    blueprint["behavior"][1] = _unreachable("1045")
    _patch(admin_client, blueprint["model_id"])
    servers_read = [server for server, _ in blueprint["reads"]]
    assert servers_read.count(1) == 2
