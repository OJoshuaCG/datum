"""
El permiso ``can_read_unassigned_databases`` del token de agente: contrato, quién lo cambia y rastro.

Lo que hay que fijar: nace en false; se fija al emitir o editar; el PATCH de un solo campo no
toca los scopes (ni al revés); activarlo es FAIL-CLOSED en la auditoría; todo cambio de valor deja
antes→después y repetir el valor no audita. Que el permiso abra algo en el gate del MCP lo prueba
``test_mcp_database_without_blueprint``.
"""

# ruff: noqa: F811 — las fixtures importadas se piden como parámetro, que es como pytest las usa.
from app.core.database import Database
from app.models.api_token import ApiToken
from app.models.audit_log import AuditLog
from tests.access_request_helpers import client_as, create_user
from tests.test_mcp_server import _proyecto

TOKENS = "/api/v1/api-tokens"
ACTION_CHANGE = "api_token.unassigned_databases_change"
ACTION_INTENT = "api_token.unassigned_databases_grant"


def _issue(admin_client, project_id, **extra):
    return admin_client.post(
        TOKENS, json={"name": "repo-agente", "project_id": project_id, **extra}
    )


def _audit_rows(action: str) -> list[AuditLog]:
    session = Database().get_declarative_base_session()
    try:
        return session.query(AuditLog).filter(AuditLog.action == action).all()
    finally:
        session.close()


def _stored(token_pk: int) -> tuple[bool, str]:
    session = Database().get_declarative_base_session()
    try:
        row = session.get(ApiToken, token_pk)
        return row.can_read_unassigned_databases, row.scopes
    finally:
        session.close()


def _break_the_audit_intent(monkeypatch) -> None:
    import app.services.audit as audit_mod
    from app.exceptions import AppHttpException

    def _fails(*args, **kwargs):
        raise AppHttpException(message="auditoría caída", status_code=500)

    monkeypatch.setattr(audit_mod, "record_intent", _fails)


# --------------------------------------------------------------------------- #
# Contrato                                                                     #
# --------------------------------------------------------------------------- #


def test_the_permission_defaults_to_false_and_is_exposed_everywhere(admin_client):
    project_id = _proyecto(admin_client)

    created = _issue(admin_client, project_id)

    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["can_read_unassigned_databases"] is False
    listed = admin_client.get(TOKENS).json()["data"]
    assert [row["can_read_unassigned_databases"] for row in listed] == [False]
    assert _stored(data["id"])[0] is False
    # Ningún audit de cambio: nació en false, no hubo cambio.
    assert _audit_rows(ACTION_CHANGE) == []


def test_a_token_can_be_issued_with_the_permission_and_it_is_audited(admin_client):
    project_id = _proyecto(admin_client)

    created = _issue(admin_client, project_id, can_read_unassigned_databases=True)

    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["can_read_unassigned_databases"] is True
    assert _stored(data["id"])[0] is True
    assert len(_audit_rows(ACTION_INTENT)) == 1
    [change] = _audit_rows(ACTION_CHANGE)
    assert change.target_id == data["id"]
    assert "can_read_unassigned_databases=False->True" in change.detail
    assert change.created_at is not None  # el "cuándo"
    assert change.admin_username == "admin"  # el "quién"


def test_a_non_boolean_value_is_rejected(admin_client):
    project_id = _proyecto(admin_client)

    response = _issue(admin_client, project_id, can_read_unassigned_databases="maybe")

    assert response.status_code == 422


def test_patching_only_the_permission_does_not_touch_the_scopes(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id, scopes=["blueprints.read", "databases.read"]).json()[
        "data"
    ]["id"]
    scopes_before = _stored(token_pk)[1]

    response = admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})

    assert response.status_code == 200, response.text
    assert response.json()["data"]["can_read_unassigned_databases"] is True
    assert response.json()["data"]["scopes"] == ["blueprints.read", "databases.read"]
    assert _stored(token_pk) == (True, scopes_before)


def test_patching_only_the_scopes_does_not_touch_the_permission(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id, can_read_unassigned_databases=True).json()["data"]["id"]

    response = admin_client.patch(f"{TOKENS}/{token_pk}", json={"scopes": ["databases.read"]})

    assert response.status_code == 200, response.text
    assert response.json()["data"]["can_read_unassigned_databases"] is True
    assert _stored(token_pk)[0] is True
    # Editar solo scopes no es un cambio del permiso: sigue habiendo UNA fila de cambio (el alta).
    assert len(_audit_rows(ACTION_CHANGE)) == 1


def test_patching_both_fields_at_once_changes_both(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]

    response = admin_client.patch(
        f"{TOKENS}/{token_pk}",
        json={"scopes": ["databases.read"], "can_read_unassigned_databases": True},
    )

    assert response.status_code == 200, response.text
    assert _stored(token_pk) == (True, "databases.read")


def test_an_empty_patch_and_unknown_fields_are_rejected(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]

    assert admin_client.patch(f"{TOKENS}/{token_pk}", json={}).status_code == 422
    assert (
        admin_client.patch(f"{TOKENS}/{token_pk}", json={"project_id": 1}).status_code == 422
    )
    # Y la lista vacía de scopes sigue siendo 422 (un token sin permisos se revoca).
    assert admin_client.patch(f"{TOKENS}/{token_pk}", json={"scopes": []}).status_code == 422


# --------------------------------------------------------------------------- #
# Auditoría                                                                    #
# --------------------------------------------------------------------------- #


def test_every_change_is_audited_with_the_old_and_new_value(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]

    admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})
    admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": False})

    details = sorted(row.detail for row in _audit_rows(ACTION_CHANGE))
    assert len(details) == 2
    assert any("can_read_unassigned_databases=False->True" in d for d in details)
    assert any("can_read_unassigned_databases=True->False" in d for d in details)
    # Solo la ACTIVACIÓN deja intención; quitarlo no la necesita.
    assert len(_audit_rows(ACTION_INTENT)) == 1
    # Y el rastro nunca lleva el secreto del token.
    assert all("dbgw." not in d and "datum." not in d for d in details)


def test_repeating_the_current_value_is_not_a_change_and_is_not_audited(admin_client):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]

    admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": False})
    admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})
    admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})

    assert len(_audit_rows(ACTION_CHANGE)) == 1
    assert len(_audit_rows(ACTION_INTENT)) == 1


def test_granting_fails_closed_when_the_audit_intent_cannot_be_recorded_on_issue(
    admin_client, monkeypatch
):
    project_id = _proyecto(admin_client)
    _break_the_audit_intent(monkeypatch)

    response = _issue(admin_client, project_id, can_read_unassigned_databases=True)

    assert response.status_code == 500, response.text
    session = Database().get_declarative_base_session()
    try:
        assert session.query(ApiToken).count() == 0
    finally:
        session.close()


def test_granting_fails_closed_when_the_audit_intent_cannot_be_recorded_on_patch(
    admin_client, monkeypatch
):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]
    _break_the_audit_intent(monkeypatch)

    response = admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})

    assert response.status_code == 500, response.text
    assert _stored(token_pk)[0] is False


def test_revoking_the_permission_does_not_need_the_audit_intent(admin_client, monkeypatch):
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id, can_read_unassigned_databases=True).json()["data"][
        "id"
    ]
    _break_the_audit_intent(monkeypatch)

    response = admin_client.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": False})

    assert response.status_code == 200, response.text
    assert _stored(token_pk)[0] is False


# --------------------------------------------------------------------------- #
# Quién puede                                                                  #
# --------------------------------------------------------------------------- #


def _person(admin_client, username: str, **extra):
    """Cuenta SIN ``access.admin`` (por defecto solo ``tokens.own``): ``(client, user_id)``."""
    datos = create_user(admin_client, username, **extra)
    return client_as(datos, username), datos["id"]


def test_a_viewer_with_only_tokens_own_cannot_turn_it_on_when_issuing_or_editing(admin_client):
    ana, _ = _person(admin_client, "ana-viewer")
    project_id = _proyecto(admin_client)

    denied_on_issue = ana.post(
        TOKENS,
        json={"name": "repo-propio", "project_id": project_id, "can_read_unassigned_databases": True},
    )
    own_token = ana.post(TOKENS, json={"name": "repo-propio", "project_id": project_id}).json()[
        "data"
    ]["id"]
    denied_on_patch = ana.patch(
        f"{TOKENS}/{own_token}", json={"can_read_unassigned_databases": True}
    )

    assert denied_on_issue.status_code == 403
    assert denied_on_issue.json()["detail"]["public_context"]["code"] == "access.forbidden"
    assert denied_on_patch.status_code == 403
    assert _stored(own_token)[0] is False
    assert _audit_rows(ACTION_CHANGE) == []


def test_a_viewer_can_still_edit_the_rest_of_their_token_and_turn_the_permission_off(admin_client):
    ana, _ = _person(admin_client, "ana-viewer-off")
    project_id = _proyecto(admin_client)
    own_token = ana.post(TOKENS, json={"name": "repo-propio", "project_id": project_id}).json()[
        "data"
    ]["id"]
    # Lo prende quien tiene la capacidad (admin) sobre el token de ana.
    assert admin_client.patch(
        f"{TOKENS}/{own_token}", json={"can_read_unassigned_databases": True}
    ).status_code == 200

    scopes_only = ana.patch(f"{TOKENS}/{own_token}", json={"scopes": ["databases.read"]})
    off = ana.patch(f"{TOKENS}/{own_token}", json={"can_read_unassigned_databases": False})

    assert scopes_only.status_code == 200, scopes_only.text
    assert off.status_code == 200, off.text
    assert _stored(own_token)[0] is False


def test_a_security_officer_can_turn_it_on_when_issuing_and_editing(admin_client):
    sec, _ = _person(admin_client, "sec-officer", global_capabilities=["security_officer"])
    project_id = _proyecto(admin_client)

    issued = sec.post(
        TOKENS,
        json={"name": "repo-sec", "project_id": project_id, "can_read_unassigned_databases": True},
    )
    other = sec.post(TOKENS, json={"name": "repo-sec-2", "project_id": project_id}).json()["data"]["id"]
    patched = sec.patch(f"{TOKENS}/{other}", json={"can_read_unassigned_databases": True})

    assert issued.status_code == 201, issued.text
    assert patched.status_code == 200, patched.text
    assert _stored(other)[0] is True


def test_keeping_it_on_for_a_token_you_did_not_issue_needs_the_capability(admin_client):
    ana, ana_id = _person(admin_client, "ana-no-emisora")
    project_id = _proyecto(admin_client)
    # Token del admin, ya prendido; ana (viewer) no es su emisora.
    foreign = _issue(admin_client, project_id, can_read_unassigned_databases=True).json()["data"]["id"]

    response = ana.patch(f"{TOKENS}/{foreign}", json={"can_read_unassigned_databases": True})

    # Sin la capacidad y sin ser emisora: 404 (token ajeno, ``tokens.own``), nunca se llega a mantenerlo.
    assert response.status_code == 404
    assert _stored(foreign)[0] is True


def test_the_issuer_may_reassert_it_on_their_own_token_without_the_capability(admin_client):
    """Si ya está prendido y el emisor lo reafirma, no hay cambio y no pide la capacidad."""
    ana, _ = _person(admin_client, "ana-reafirma")
    project_id = _proyecto(admin_client)
    own_token = ana.post(TOKENS, json={"name": "repo-propio", "project_id": project_id}).json()[
        "data"
    ]["id"]
    assert admin_client.patch(
        f"{TOKENS}/{own_token}", json={"can_read_unassigned_databases": True}
    ).status_code == 200

    response = ana.patch(f"{TOKENS}/{own_token}", json={"can_read_unassigned_databases": True})

    assert response.status_code == 200, response.text
    assert _stored(own_token)[0] is True


def test_a_session_without_login_cannot_set_it(admin_client):
    from fastapi.testclient import TestClient

    from main import app

    anonymous = TestClient(app)
    project_id = _proyecto(admin_client)
    token_pk = _issue(admin_client, project_id).json()["data"]["id"]

    created = anonymous.post(
        TOKENS,
        json={"name": "x-x-x", "project_id": project_id, "can_read_unassigned_databases": True},
    )
    patched = anonymous.patch(f"{TOKENS}/{token_pk}", json={"can_read_unassigned_databases": True})

    assert created.status_code in (401, 403)
    assert patched.status_code in (401, 403)
    assert _stored(token_pk)[0] is False
