"""
Una base SIN blueprint se asigna explícitamente a UN proyecto; solo los tokens de ese proyecto la ven.

POR QUÉ ESTE ARCHIVO EXISTE
---------------------------
El gate del MCP decidía la pertenencia solo por el blueprint, así que una base adoptada sin
blueprint era invisible para todo token. ``project_managed_databases`` es el camino explícito.
Lo que hay que fijar es que NO se vuelve "visible para todos": sin asignación nadie la ve, con
asignación solo el proyecto asignado, y la asignación nunca pisa al blueprint ni a ningún eje de
política (entorno, opt-in, veto, credencial de solo lectura).
"""

# ruff: noqa: F811  (los fixtures importados se reciben como parámetro)

import pytest
from sqlalchemy import text

from app.core.database import Database
from tests.test_environments_write_policy import _set_actor
from tests.test_mcp_catalog_tools import (  # noqa: F401  (fixtures)
    TODOS_LOS_SCOPES,
    _credencial_ro,
    _error,
    _token,
    mcp_on,
    motor_falso,
)
from tests.test_mcp_server import _bd_alcanzable, _contenido, _proyecto, _rpc

_BASE = "/api/v1/managed-databases"


def _bd_sin_blueprint(
    admin_client,
    *,
    port: int,
    assigned_to: int | None,
    opt_in: bool = True,
    blocked: bool = False,
    env_allows: bool = True,
) -> int:
    """Servidor + base con ``model_id`` nulo, y la asignación directa por ORM si se pide."""
    from app.models.managed_database import ManagedDatabase
    from app.models.project import ProjectManagedDatabase

    srv = admin_client.post(
        "/api/v1/servers",
        json={
            "name": f"srv-sinbp-{port}",
            "host": "127.0.0.1",
            "port": port,
            "engine": "mysql",
            "root_username": "root",
            "root_password": "supersecret",
        },
    )
    assert srv.status_code == 201, srv.text
    with Database().engine.begin() as conn:
        env = conn.execute(
            text("SELECT id FROM environments WHERE slug = 'development'")
        ).scalar()
        conn.execute(
            text("UPDATE environments SET allows_agent_access = :v WHERE id = :i"),
            {"v": 1 if env_allows else 0, "i": env},
        )
    session = Database().get_declarative_base_session()
    try:
        bd = ManagedDatabase(
            name="dev_whmcs",
            server_id=srv.json()["data"]["id"],
            owner_id=1,
            model_id=None,
            environment_id=env,
            agent_access_allowed=opt_in,
            agent_access_blocked=blocked,
        )
        session.add(bd)
        session.commit()
        db_id = bd.id
        if assigned_to is not None:
            session.add(ProjectManagedDatabase(project_id=assigned_to, managed_database_id=db_id))
            session.commit()
        return db_id
    finally:
        session.close()


def _ids_listados(client, token) -> list[int]:
    datos = _contenido(
        _rpc(client, token, "tools/call", {"name": "list_databases", "arguments": {}})
    )
    return [fila["database_id"] for fila in datos["databases"]]


def _list_objects(client, token, db_id):
    return _rpc(
        client, token, "tools/call", {"name": "list_objects", "arguments": {"database_id": db_id}}
    )


def _dos_proyectos(admin_client):
    a = _proyecto(admin_client, nombre="Proyecto A")
    b = _proyecto(admin_client, nombre="Proyecto B")
    return a, _token(admin_client, a, TODOS_LOS_SCOPES), b, _token(admin_client, b, TODOS_LOS_SCOPES)


# --------------------------------------------------------------------------- #
# Visibilidad                                                                  #
# --------------------------------------------------------------------------- #


def test_an_assigned_database_is_seen_only_by_its_project(
    client, admin_client, mcp_on, motor_falso
):
    a, token_a, _b, token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3601, assigned_to=a)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    assert _ids_listados(client, token_a) == [db_id]
    fila = _contenido(
        _rpc(client, token_a, "tools/call", {"name": "list_databases", "arguments": {}})
    )["databases"][0]
    assert fila["blueprint"] is None and fila["applied_version"] is None
    assert _list_objects(client, token_a, db_id).json()["result"]["isError"] is False

    assert _ids_listados(client, token_b) == []
    assert _error(_list_objects(client, token_b, db_id))["code"] == "mcp.not_found"


def test_an_unassigned_database_is_invisible_to_every_token(
    client, admin_client, mcp_on, motor_falso
):
    _a, token_a, _b, token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3602, assigned_to=None)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    for token in (token_a, token_b):
        assert _ids_listados(client, token) == []
        assert _error(_list_objects(client, token, db_id))["code"] == "mcp.not_found"
    assert motor_falso.abiertas == []


@pytest.mark.parametrize(
    "gate, codigo",
    [
        ({"env_allows": False}, "mcp.environment_denies_agents"),
        ({"opt_in": False}, "mcp.database_not_opted_in"),
        ({"blocked": True}, "mcp.database_blocked"),
    ],
)
def test_an_assigned_database_still_obeys_the_policy_axes(
    client, admin_client, mcp_on, motor_falso, gate, codigo
):
    a, token_a, _b, _token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3603, assigned_to=a, **gate)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    assert _ids_listados(client, token_a) == []
    # Con su código y no ``not_found``: la base ES del proyecto, lo negado es la política.
    assert _error(_list_objects(client, token_a, db_id))["code"] == codigo
    assert motor_falso.abiertas == []


def test_an_assigned_database_without_a_verified_readonly_credential_is_denied(
    client, admin_client, mcp_on, motor_falso
):
    a, token_a, _b, _token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3604, assigned_to=a)

    assert _error(_list_objects(client, token_a, db_id))["code"] == (
        "mcp.readonly_credential_missing"
    )
    assert motor_falso.abiertas == []


def test_a_database_with_a_blueprint_follows_the_blueprint_not_a_direct_row(
    client, admin_client, mcp_on, motor_falso
):
    """La base es del blueprint de B; una fila directa a A (vieja o escrita a mano) no cuenta."""
    from app.models.project import ProjectManagedDatabase

    a, token_a, b, token_b = _dos_proyectos(admin_client)
    db_id = _bd_alcanzable(admin_client, project_id=b)
    session = Database().get_declarative_base_session()
    try:
        session.add(ProjectManagedDatabase(project_id=a, managed_database_id=db_id))
        session.commit()
    finally:
        session.close()
    _credencial_ro(admin_client, _server_de_bd(db_id))

    assert _ids_listados(client, token_b) == [db_id]
    assert _ids_listados(client, token_a) == []
    assert _error(_list_objects(client, token_a, db_id))["code"] == "mcp.not_found"


def test_a_database_gaining_a_blueprint_stops_using_its_direct_row(
    client, admin_client, mcp_on, motor_falso
):
    a, token_a, _b, _token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3605, assigned_to=a)
    assert _ids_listados(client, token_a) == [db_id]

    with Database().engine.begin() as conn:
        modelo = conn.execute(
            text("INSERT INTO database_models (name, slug, current_version, is_active, "
                 "created_at, updated_at) VALUES ('Otro', 'otro', '0001', 1, "
                 "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
        ).lastrowid
        conn.execute(
            text("UPDATE managed_databases SET model_id = :m WHERE id = :i"),
            {"m": modelo, "i": db_id},
        )
    # Tiene blueprint y ningún proyecto lo vincula: manda el blueprint, que no es de A.
    assert _ids_listados(client, token_a) == []


def test_a_shared_blueprint_stays_invisible_to_both_projects(
    client, admin_client, mcp_on, motor_falso
):
    """No se rompe el arreglo de la fuga: el blueprint en dos proyectos no le da la base a nadie."""
    a, token_a, b, token_b = _dos_proyectos(admin_client)
    db_id = _bd_alcanzable(admin_client, project_id=a)
    modelo = _modelo_de_bd(db_id)
    assert admin_client.post(
        f"/api/v1/projects/{b}/blueprints", json={"model_ids": [modelo]}
    ).status_code in (200, 201)

    assert _ids_listados(client, token_a) == []
    assert _ids_listados(client, token_b) == []


# --------------------------------------------------------------------------- #
# Endpoint de asignación                                                       #
# --------------------------------------------------------------------------- #


def _filas_de_auditoria(db_id: int, accion: str) -> int:
    with Database().engine.begin() as conn:
        return conn.execute(
            text(
                "SELECT COUNT(*) FROM audit_log WHERE action = :a AND target_id = :i"
            ),
            {"a": accion, "i": db_id},
        ).scalar()


def _vinculos(db_id: int) -> list[int]:
    with Database().engine.begin() as conn:
        return [
            r[0]
            for r in conn.execute(
                text("SELECT project_id FROM project_managed_databases "
                     "WHERE managed_database_id = :i"),
                {"i": db_id},
            )
        ]


def _codigo(resp) -> str:
    return resp.json()["detail"]["public_context"]["code"]


def test_assign_requires_the_security_officer_and_leaves_no_trace_when_denied(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3611, assigned_to=None)
    url = f"{_BASE}/{db_id}/agent-project"

    _set_actor("owner", ("access_admin",))
    assert admin_client.put(url, json={"project_id": a}).status_code == 403
    assert admin_client.delete(url).status_code == 403
    assert _vinculos(db_id) == []

    _set_actor("viewer", ("security_officer",))
    assert admin_client.put(url, json={"project_id": a}).status_code == 200


def test_assign_exposes_the_project_and_is_idempotent_with_one_audit_trail(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3612, assigned_to=None)
    assert admin_client.get(f"{_BASE}/{db_id}").json()["data"]["agent_project_id"] is None
    url = f"{_BASE}/{db_id}/agent-project"
    _set_actor("viewer", ("security_officer",))

    primera = admin_client.put(url, json={"project_id": a})
    assert primera.status_code == 200, primera.text
    assert primera.json()["data"]["agent_project_id"] == a
    segunda = admin_client.put(url, json={"project_id": a})
    assert segunda.status_code == 200, segunda.text

    assert _vinculos(db_id) == [a]
    assert _filas_de_auditoria(db_id, "managed_database.agent_project_assign") == 1
    assert _filas_de_auditoria(db_id, "managed_database.agent_project_assigned") == 1
    detalle = admin_client.get(f"{_BASE}/{db_id}").json()["data"]
    assert detalle["agent_project_id"] == a
    listada = next(d for d in admin_client.get(_BASE).json()["data"] if d["id"] == db_id)
    assert listada["agent_project_id"] == a


def test_assign_rejects_a_database_with_a_blueprint(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_alcanzable(admin_client, project_id=a)
    _set_actor("viewer", ("security_officer",))

    r = admin_client.put(f"{_BASE}/{db_id}/agent-project", json={"project_id": a})
    assert r.status_code == 409
    assert _codigo(r) == "project.database_has_blueprint"
    assert _vinculos(db_id) == []


def test_assign_rejects_a_database_already_assigned_to_another_project(admin_client):
    a = _proyecto(admin_client, nombre="Proyecto A")
    b = _proyecto(admin_client, nombre="Proyecto B")
    db_id = _bd_sin_blueprint(admin_client, port=3613, assigned_to=a)
    _set_actor("viewer", ("security_officer",))

    r = admin_client.put(f"{_BASE}/{db_id}/agent-project", json={"project_id": b})
    assert r.status_code == 409
    assert _codigo(r) == "project.database_already_assigned"
    assert _vinculos(db_id) == [a]


def test_assign_rejects_an_unknown_project_and_an_unknown_database(admin_client):
    db_id = _bd_sin_blueprint(admin_client, port=3614, assigned_to=None)
    _set_actor("viewer", ("security_officer",))

    r = admin_client.put(f"{_BASE}/{db_id}/agent-project", json={"project_id": 9999})
    assert r.status_code == 404
    assert _codigo(r) == "project.not_found"
    assert admin_client.put(f"{_BASE}/99999/agent-project", json={"project_id": 1}).status_code == 404


def test_clear_removes_the_assignment_audits_it_and_is_idempotent(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3615, assigned_to=a)
    url = f"{_BASE}/{db_id}/agent-project"
    _set_actor("viewer", ("security_officer",))

    r = admin_client.delete(url)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["agent_project_id"] is None
    assert _vinculos(db_id) == []
    assert admin_client.delete(url).status_code == 200
    assert _filas_de_auditoria(db_id, "managed_database.agent_project_cleared") == 1


def test_agent_project_is_reported_after_a_patch_and_hidden_once_a_blueprint_exists(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3617, assigned_to=a)

    patched = admin_client.patch(f"{_BASE}/{db_id}", json={"notes": "editada"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["agent_project_id"] == a

    # Con blueprint la fila es inerte: el gate no la honra, así que la API no la informa.
    with Database().engine.begin() as conn:
        modelo = conn.execute(
            text("INSERT INTO database_models (name, slug, current_version, is_active, "
                 "created_at, updated_at) VALUES ('Otro2', 'otro2', '0001', 1, "
                 "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
        ).lastrowid
        conn.execute(
            text("UPDATE managed_databases SET model_id = :m WHERE id = :i"),
            {"m": modelo, "i": db_id},
        )
    assert admin_client.get(f"{_BASE}/{db_id}").json()["data"]["agent_project_id"] is None


def test_deleting_a_project_releases_its_directly_assigned_databases(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3616, assigned_to=a)

    assert admin_client.delete(f"/api/v1/projects/{a}").status_code == 200
    assert _vinculos(db_id) == []


def _asignar_blueprint(db_id: int, slug: str) -> int:
    with Database().engine.begin() as conn:
        modelo = conn.execute(
            text("INSERT INTO database_models (name, slug, current_version, is_active, "
                 "created_at, updated_at) VALUES (:n, :s, '0001', 1, "
                 "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
            {"n": slug, "s": slug},
        ).lastrowid
    return modelo


def test_a_database_losing_its_blueprint_does_not_return_to_the_previous_project(
    client, admin_client, mcp_on, motor_falso
):
    """Recibir blueprint BORRA la fila directa: quitarlo después no reactiva al proyecto A."""
    a, token_a, _b, _token_b = _dos_proyectos(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3621, assigned_to=a)
    assert _ids_listados(client, token_a) == [db_id]
    modelo = _asignar_blueprint(db_id, "retira-fila")

    patched = admin_client.patch(f"{_BASE}/{db_id}", json={"model_id": modelo})
    assert patched.status_code == 200, patched.text
    assert _vinculos(db_id) == []
    assert _filas_de_auditoria(db_id, "managed_database.agent_project_retired_by_blueprint") == 1

    quitado = admin_client.patch(f"{_BASE}/{db_id}", json={"model_id": None})
    assert quitado.status_code == 200, quitado.text
    assert _modelo_de_bd(db_id) is None
    assert _ids_listados(client, token_a) == []
    assert admin_client.get(f"{_BASE}/{db_id}").json()["data"]["agent_project_id"] is None


def test_assign_fails_closed_when_the_audit_intent_cannot_be_recorded(admin_client, monkeypatch):
    import app.services.audit as audit_mod

    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3622, assigned_to=None)

    def _cae(*args, **kwargs):
        from app.exceptions import AppHttpException

        raise AppHttpException(message="auditoría caída", status_code=500)

    monkeypatch.setattr(audit_mod, "record_intent", _cae)
    r = admin_client.put(f"{_BASE}/{db_id}/agent-project", json={"project_id": a})
    assert r.status_code == 500, r.text
    assert _vinculos(db_id) == []


def test_a_concurrent_assignment_that_loses_the_unique_race_ends_coherent(
    admin_client, monkeypatch
):
    """
    Simula la carrera: el INSERT choca con el UNIQUE porque otra petición ya asignó la base.
    Al MISMO proyecto es la no-op; a OTRO es el conflicto 409. En ambos queda una sola fila.
    """
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    a = _proyecto(admin_client, nombre="Carrera A")
    b = _proyecto(admin_client, nombre="Carrera B")
    db_same = _bd_sin_blueprint(admin_client, port=3623, assigned_to=None)
    db_other = _bd_sin_blueprint(admin_client, port=3624, assigned_to=None)

    from app.models.project import ProjectManagedDatabase

    original_commit = Session.commit
    state = {"armed": None}

    def _commit_que_pierde_la_carrera(self):
        pending = [o for o in self.new if isinstance(o, ProjectManagedDatabase)]
        if state["armed"] is not None and pending:
            winner_project = state["armed"]
            state["armed"] = None
            managed_id = pending[0].managed_database_id
            self.expunge(pending[0])
            # La ganadora commitea primero en otra sesión.
            other = Database().get_declarative_base_session()
            try:
                other.add(
                    ProjectManagedDatabase(project_id=winner_project, managed_database_id=managed_id)
                )
                original_commit(other)
            finally:
                other.close()
            raise IntegrityError("INSERT", {}, Exception("UNIQUE"))
        return original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_que_pierde_la_carrera)

    state["armed"] = a
    mismo = admin_client.put(f"{_BASE}/{db_same}/agent-project", json={"project_id": a})
    assert mismo.status_code == 200, mismo.text
    assert _vinculos(db_same) == [a]

    state["armed"] = a
    otro = admin_client.put(f"{_BASE}/{db_other}/agent-project", json={"project_id": b})
    assert otro.status_code == 409, otro.text
    assert _codigo(otro) == "project.database_already_assigned"
    assert _vinculos(db_other) == [a]


def test_deleting_the_database_removes_its_direct_assignment(admin_client):
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3625, assigned_to=a)
    assert _vinculos(db_id) == [a]

    assert admin_client.delete(f"{_BASE}/{db_id}").status_code == 200
    assert _vinculos(db_id) == []


def test_dropping_the_database_from_the_server_removes_its_direct_assignment(
    admin_client, monkeypatch
):
    import app.controllers.server_database_controller as sdc

    class _Motor:
        def list_databases(self):
            return ["dev_whmcs"]

        def active_connections(self, database):
            return 0

        def drop_database(self, database, **kwargs):
            return None

    monkeypatch.setattr(sdc, "get_adapter", lambda target: _Motor())
    a = _proyecto(admin_client)
    db_id = _bd_sin_blueprint(admin_client, port=3626, assigned_to=a)
    server_id = _server_de_bd(db_id)
    assert _vinculos(db_id) == [a]

    base_url = f"/api/v1/servers/{server_id}/databases/dev_whmcs"
    preview = admin_client.post(f"{base_url}/drop-preview")
    assert preview.status_code == 200, preview.text
    token = preview.json()["data"]["confirm_token"]
    dropped = admin_client.request(
        "DELETE",
        base_url,
        json={"confirm_target_name": "dev_whmcs", "confirm_token": token},
    )
    assert dropped.status_code == 200, dropped.text
    assert _vinculos(db_id) == []


# --------------------------------------------------------------------------- #
# Helpers de lectura                                                           #
# --------------------------------------------------------------------------- #


def _server_de_bd(database_id: int) -> int:
    with Database().engine.begin() as conn:
        return conn.execute(
            text("SELECT server_id FROM managed_databases WHERE id = :i"), {"i": database_id}
        ).scalar()


def _modelo_de_bd(database_id: int) -> int:
    with Database().engine.begin() as conn:
        return conn.execute(
            text("SELECT model_id FROM managed_databases WHERE id = :i"), {"i": database_id}
        ).scalar()
