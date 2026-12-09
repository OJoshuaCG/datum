"""
Una base SIN blueprint no tiene proyecto: solo la ve un token con ``can_read_unassigned_databases``.

POR QUÉ ESTE ARCHIVO EXISTE
---------------------------
Los proyectos son dueños de blueprints, no de bases. El gate del MCP decide la pertenencia por el
blueprint, así que una base adoptada sin blueprint no es de ningún proyecto. El permiso del token
es el único camino, y lo que hay que fijar es que NO salta ningún otro eje: entorno con agentes,
opt-in por base, veto y credencial de solo lectura siguen valiendo, y que las bases CON blueprint
mantienen la regla de un solo proyecto con o sin el permiso.
"""

# ruff: noqa: F811  (los fixtures importados se reciben como parámetro)

import pytest
from sqlalchemy import text

from app.core.database import Database
from tests.test_mcp_catalog_tools import (  # noqa: F401  (fixtures)
    TODOS_LOS_SCOPES,
    _credencial_ro,
    _error,
    mcp_on,
    motor_falso,
)
from tests.test_mcp_server import _bd_alcanzable, _contenido, _proyecto, _rpc


def _token(admin_client, project_id, *, unassigned: bool) -> str:
    r = admin_client.post(
        "/api/v1/api-tokens",
        json={
            "name": "repo-agente",
            "project_id": project_id,
            "scopes": TODOS_LOS_SCOPES,
            "can_read_unassigned_databases": unassigned,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["token"]


def _bd_sin_blueprint(
    admin_client,
    *,
    port: int,
    opt_in: bool = True,
    blocked: bool = False,
    env_allows: bool = True,
) -> int:
    """Servidor + base con ``model_id`` nulo (adoptada sin blueprint)."""
    from app.models.managed_database import ManagedDatabase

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


def _dos_proyectos(admin_client, *, unassigned: bool = False):
    """``(a, token_a, b, token_b)``: los dos con el mismo valor del permiso."""
    a = _proyecto(admin_client, nombre="Proyecto A")
    b = _proyecto(admin_client, nombre="Proyecto B")
    return (
        a,
        _token(admin_client, a, unassigned=unassigned),
        b,
        _token(admin_client, b, unassigned=unassigned),
    )


# --------------------------------------------------------------------------- #
# Visibilidad                                                                  #
# --------------------------------------------------------------------------- #


def test_a_token_without_the_permission_does_not_see_a_database_without_a_blueprint(
    client, admin_client, mcp_on, motor_falso
):
    _a, token_a, _b, token_b = _dos_proyectos(admin_client, unassigned=False)
    db_id = _bd_sin_blueprint(admin_client, port=3601)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    for token in (token_a, token_b):
        assert _ids_listados(client, token) == []
        assert _error(_list_objects(client, token, db_id))["code"] == "mcp.not_found"
    assert motor_falso.abiertas == []


def test_a_token_with_the_permission_sees_a_database_without_a_blueprint(
    client, admin_client, mcp_on, motor_falso
):
    _a, token_a, _b, token_b = _dos_proyectos(admin_client, unassigned=True)
    db_id = _bd_sin_blueprint(admin_client, port=3602)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    # La base no es de ningún proyecto: la ven los tokens con el permiso, de cualquiera.
    for token in (token_a, token_b):
        assert _ids_listados(client, token) == [db_id]
        assert _list_objects(client, token, db_id).json()["result"]["isError"] is False
    fila = _contenido(
        _rpc(client, token_a, "tools/call", {"name": "list_databases", "arguments": {}})
    )["databases"][0]
    assert fila["blueprint"] is None and fila["applied_version"] is None


def test_the_permission_is_read_on_every_request_so_revoking_it_takes_effect_at_once(
    client, admin_client, mcp_on, motor_falso
):
    a = _proyecto(admin_client, nombre="Proyecto A")
    r = admin_client.post(
        "/api/v1/api-tokens",
        json={
            "name": "repo-agente",
            "project_id": a,
            "scopes": TODOS_LOS_SCOPES,
            "can_read_unassigned_databases": True,
        },
    )
    token, token_pk = r.json()["data"]["token"], r.json()["data"]["id"]
    db_id = _bd_sin_blueprint(admin_client, port=3603)
    _credencial_ro(admin_client, _server_de_bd(db_id))
    assert _ids_listados(client, token) == [db_id]

    quitado = admin_client.patch(
        f"/api/v1/api-tokens/{token_pk}", json={"can_read_unassigned_databases": False}
    )
    assert quitado.status_code == 200, quitado.text

    assert _ids_listados(client, token) == []
    assert _error(_list_objects(client, token, db_id))["code"] == "mcp.not_found"


@pytest.mark.parametrize(
    "gate, codigo",
    [
        ({"env_allows": False}, "mcp.environment_denies_agents"),
        ({"opt_in": False}, "mcp.database_not_opted_in"),
        ({"blocked": True}, "mcp.database_blocked"),
    ],
)
def test_the_permission_does_not_bypass_environment_opt_in_or_veto(
    client, admin_client, mcp_on, motor_falso, gate, codigo
):
    _a, token_a, _b, _token_b = _dos_proyectos(admin_client, unassigned=True)
    db_id = _bd_sin_blueprint(admin_client, port=3604, **gate)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    assert _ids_listados(client, token_a) == []
    # Con su código y no ``not_found``: la base entra por pertenencia, lo negado es la política.
    assert _error(_list_objects(client, token_a, db_id))["code"] == codigo
    assert motor_falso.abiertas == []


def test_the_permission_does_not_bypass_the_readonly_credential(
    client, admin_client, mcp_on, motor_falso
):
    _a, token_a, _b, _token_b = _dos_proyectos(admin_client, unassigned=True)
    db_id = _bd_sin_blueprint(admin_client, port=3605)

    assert _error(_list_objects(client, token_a, db_id))["code"] == (
        "mcp.readonly_credential_missing"
    )
    assert motor_falso.abiertas == []


def test_a_database_without_an_environment_is_still_denied_with_the_permission(
    client, admin_client, mcp_on, motor_falso
):
    _a, token_a, _b, _token_b = _dos_proyectos(admin_client, unassigned=True)
    db_id = _bd_sin_blueprint(admin_client, port=3606)
    _credencial_ro(admin_client, _server_de_bd(db_id))
    with Database().engine.begin() as conn:
        conn.execute(
            text("UPDATE managed_databases SET environment_id = NULL WHERE id = :i"), {"i": db_id}
        )

    assert _ids_listados(client, token_a) == []
    assert _error(_list_objects(client, token_a, db_id))["code"] == "mcp.environment_unassigned"


# --------------------------------------------------------------------------- #
# Las bases CON blueprint no cambian: un solo proyecto, con o sin el permiso    #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("unassigned", [False, True])
def test_a_database_with_a_blueprint_belongs_only_to_the_project_of_its_blueprint(
    client, admin_client, mcp_on, motor_falso, unassigned
):
    a, token_a, b, token_b = _dos_proyectos(admin_client, unassigned=unassigned)
    db_id = _bd_alcanzable(admin_client, project_id=b)
    _credencial_ro(admin_client, _server_de_bd(db_id))

    assert _ids_listados(client, token_b) == [db_id]
    # El permiso no es "ver todo": una base con blueprint de B sigue siendo de B.
    assert _ids_listados(client, token_a) == []
    assert _error(_list_objects(client, token_a, db_id))["code"] == "mcp.not_found"


@pytest.mark.parametrize("unassigned", [False, True])
def test_a_shared_blueprint_stays_invisible_to_both_projects(
    client, admin_client, mcp_on, motor_falso, unassigned
):
    """No se rompe el arreglo de la fuga: el blueprint en dos proyectos no le da la base a nadie."""
    a, token_a, b, token_b = _dos_proyectos(admin_client, unassigned=unassigned)
    db_id = _bd_alcanzable(admin_client, project_id=a)
    modelo = _modelo_de_bd(db_id)
    assert admin_client.post(
        f"/api/v1/projects/{b}/blueprints", json={"model_ids": [modelo]}
    ).status_code in (200, 201)

    assert _ids_listados(client, token_a) == []
    assert _ids_listados(client, token_b) == []


def test_a_database_with_an_unlinked_blueprint_is_not_treated_as_unassigned(
    client, admin_client, mcp_on, motor_falso
):
    """Tener blueprint sin proyecto NO es "sin blueprint": el permiso no la abre."""
    _a, token_a, _b, _token_b = _dos_proyectos(admin_client, unassigned=True)
    db_id = _bd_sin_blueprint(admin_client, port=3607)
    _credencial_ro(admin_client, _server_de_bd(db_id))
    assert _ids_listados(client, token_a) == [db_id]

    with Database().engine.begin() as conn:
        modelo = conn.execute(
            text(
                "INSERT INTO database_models (name, slug, current_version, is_active, "
                "created_at, updated_at) VALUES ('Otro', 'otro', '0001', 1, "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        ).lastrowid
        conn.execute(
            text("UPDATE managed_databases SET model_id = :m WHERE id = :i"),
            {"m": modelo, "i": db_id},
        )

    # Tiene blueprint y ningún proyecto lo vincula: manda el blueprint, que no es de nadie.
    assert _ids_listados(client, token_a) == []
    assert _error(_list_objects(client, token_a, db_id))["code"] == "mcp.not_found"


def test_the_listing_and_the_gate_agree_for_mixed_databases(
    client, admin_client, mcp_on, motor_falso
):
    a, token_a, _b, _token_b = _dos_proyectos(admin_client, unassigned=True)
    con_blueprint = _bd_alcanzable(admin_client, project_id=a)
    _credencial_ro(admin_client, _server_de_bd(con_blueprint))
    sin_blueprint = _bd_sin_blueprint(admin_client, port=3608)
    _credencial_ro(admin_client, _server_de_bd(sin_blueprint))

    assert sorted(_ids_listados(client, token_a)) == sorted([con_blueprint, sin_blueprint])
    for db_id in (con_blueprint, sin_blueprint):
        assert _list_objects(client, token_a, db_id).json()["result"]["isError"] is False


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
