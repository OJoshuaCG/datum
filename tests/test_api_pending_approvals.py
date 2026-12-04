"""
Bandeja «Pendientes» (``/pending-approvals``): permisos, atadura a la huella e idempotencia.

La bandeja solo LEE. Lo que se mide acá es que:

- quien no tiene la capacidad de aprobar de un tipo NO ve ese tipo (ni su detalle);
- una máquina no ve nada;
- el creador de una migración destructiva la ve bloqueada (cuatro ojos), no aprobable;
- aprobar desde la bandeja es llamar al endpoint EXISTENTE que indica ``actions``, así que la
  aprobación queda atada al SQL mostrado (409 ``sql_changed`` si cambió) y una segunda aprobación
  no duplica nada (409 ``duplicate``);
- lo ya aprobado deja de contar como pendiente.

Verificar con ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_pending_approvals``.
"""

# ruff: noqa: F811 — las fixtures importadas se piden como parámetro, que es como pytest las usa.

from types import SimpleNamespace

from sqlalchemy import text

from app.core.database import Database
from app.controllers import pending_approval_controller
from app.controllers.pending_approval_controller import PendingApprovalController
from app.services import pending_approval_catalog
from tests.access_request_helpers import approver_client, client_as, create_user, release_approver
from tests.scope_helpers import env_id
from tests.test_capability_grant_approval import SENSITIVE, second, target  # noqa: F401
from tests.test_capability_grant_crud import DEV, _grant
from tests.test_data_access_optin import REQUEST, _con_credencial, motor  # noqa: F401
from tests.test_api_gateway_users import _code
from tests.test_destructive_approval_api import (  # noqa: F401 — fixtures de pytest
    REASON,
    _edit_up_sql,
    _second_owner,
    _viewer,
    drop_blueprint,
    production_database,
)

TYPE_DESTRUCTIVE = "destructive_migration"
TYPE_ACCESS_ELEVATION = "access_elevation"


def _count(client) -> dict:
    r = client.get("/api/v1/pending-approvals/count")
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _list(client, **params) -> list[dict]:
    r = client.get("/api/v1/pending-approvals", params=params)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _destructive_item(client) -> dict:
    (item,) = _list(client, type=TYPE_DESTRUCTIVE)
    return item


def _detail(client, item: dict):
    return client.get(item["detail_path"])


def _approve_from_detail(client, detail: dict, *, reason: str = REASON):
    action = detail["actions"]["approve"]
    body = {**action["body_template"], "reason": reason}
    return client.post(action["path"], json=body)


# --------------------------------------------------------------------------- #
# Visibilidad por permiso                                                      #
# --------------------------------------------------------------------------- #
def test_a_viewer_sees_nothing_and_cannot_open_the_detail(
    admin_client, drop_blueprint, production_database
):
    viewer = _viewer(admin_client)
    assert _count(viewer) == {"total": 0, "by_type": {}, "types_visible": []}
    assert _list(viewer) == []

    migration_id = _destructive_item(admin_client)["detail"]["migration_id"]
    r = viewer.get(f"/api/v1/pending-approvals/destructive-migrations/{migration_id}")
    assert r.status_code == 403, r.text
    assert _code(r) == "access.forbidden"


def test_a_machine_actor_sees_no_type():
    machine = SimpleNamespace(is_machine=True)
    assert PendingApprovalController.visible_types(machine) == []


def test_an_unauthenticated_request_is_refused(client):
    assert client.get("/api/v1/pending-approvals").status_code in (401, 403)
    assert client.get("/api/v1/pending-approvals/count").status_code in (401, 403)


def test_the_type_filter_rejects_unknown_values(admin_client):
    r = admin_client.get("/api/v1/pending-approvals", params={"type": "inventado"})
    assert r.status_code == 422


# --------------------------------------------------------------------------- #
# Migraciones destructivas                                                     #
# --------------------------------------------------------------------------- #
def test_a_destructive_version_in_a_protected_environment_is_listed(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    item = _destructive_item(approver)

    assert item["type"] == TYPE_DESTRUCTIVE
    assert item["reinforced_confirmation"] is True
    assert item["can_decide"] is True
    assert item["actions"] == {"approve": None, "reject": None}
    assert item["detail"]["version"] == "0001"
    assert item["detail"]["pending_databases"] == 1
    assert _count(approver)["by_type"][TYPE_DESTRUCTIVE] == 1


def test_a_destructive_version_without_a_protected_database_is_not_pending(
    admin_client, drop_blueprint
):
    # El blueprint existe y es destructivo, pero ninguna base suya vive en un entorno bloqueante.
    approver = _second_owner(admin_client, "aprobador")
    assert _list(approver, type=TYPE_DESTRUCTIVE) == []


def test_the_creator_sees_the_version_but_cannot_decide_it(
    admin_client, drop_blueprint, production_database
):
    # ``admin_client`` escribió la versión: la regla de cuatro ojos la deja sin poder aprobarla.
    item = _destructive_item(admin_client)
    assert item["can_decide"] is False
    assert item["blocked_reason"] == "access.self_approval_forbidden"

    detail = _detail(admin_client, item).json()["data"]
    assert detail["can_decide"] is False
    # Y el endpoint existente la rechaza igual: la bandeja es una pista, no la autoridad.
    r = _approve_from_detail(admin_client, detail)
    assert r.status_code == 409, r.text
    assert _code(r) == "access.self_approval_forbidden"


def test_the_detail_shows_the_sql_and_the_hash_to_approve(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    item = _destructive_item(approver)
    response = _detail(approver, item)
    assert response.status_code == 200, response.text
    detail = response.json()["data"]

    assert "DROP" in detail["sql"].upper()
    assert detail["reasons_by_engine"]
    assert len(detail["sql_hash"]) == 64
    assert detail["approval_status"] == "unapproved"
    assert detail["affected_databases_total"] == 1
    assert detail["actions"]["reject"] is None
    approve = detail["actions"]["approve"]
    assert approve["body_template"]["expected_sql_hash"] == detail["sql_hash"]
    assert approve["body_template"]["reason"] is None


def test_approving_from_the_inbox_uses_the_existing_endpoint_and_clears_the_item(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    detail = _detail(approver, _destructive_item(approver)).json()["data"]

    r = _approve_from_detail(approver, detail)
    assert r.status_code == 201, r.text
    assert r.json()["data"]["approved_by"]["username"] == "aprobador"

    assert _list(approver, type=TYPE_DESTRUCTIVE) == []
    assert _count(approver)["total"] == 0


def test_the_detail_of_an_already_approved_version_is_404(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    item = _destructive_item(approver)
    detail = _detail(approver, item).json()["data"]
    assert _approve_from_detail(approver, detail).status_code == 201

    # Una pestaña vieja abre el detalle cuando otra persona ya aprobó: no hay nada pendiente.
    stale_tab = _detail(approver, item)
    assert stale_tab.status_code == 404, stale_tab.text
    assert _code(stale_tab) == "destructive_approval.not_found"


def test_a_second_approval_does_not_duplicate_anything(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    detail = _detail(approver, _destructive_item(approver)).json()["data"]

    assert _approve_from_detail(approver, detail).status_code == 201
    second = _approve_from_detail(approver, detail)
    assert second.status_code == 409, second.text
    assert _code(second) == "destructive_approval.duplicate"

    versions = approver.get(f"/api/v1/database-models/{drop_blueprint}/destructive-versions")
    (row,) = versions.json()["data"]
    live_approvals = [a for a in row["approvals"] if a["is_live"]]
    assert len(live_approvals) == 1


def test_approving_with_a_hash_that_changed_after_reading_fails(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    detail = _detail(approver, _destructive_item(approver)).json()["data"]

    # Alguien edita el SQL después de que el aprobador lo leyó.
    _edit_up_sql(admin_client, drop_blueprint, "0001", "DROP TABLE otra_tabla;")

    r = _approve_from_detail(approver, detail)
    assert r.status_code == 409, r.text
    assert _code(r) == "destructive_approval.sql_changed"
    # Sigue pendiente: no quedó ninguna aprobación.
    assert _destructive_item(approver)["detail"]["pending_databases"] == 1


def test_an_approval_with_a_stale_hash_is_pending_again(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    detail = _detail(approver, _destructive_item(approver)).json()["data"]
    assert _approve_from_detail(approver, detail).status_code == 201
    assert _list(approver, type=TYPE_DESTRUCTIVE) == []

    _edit_up_sql(admin_client, drop_blueprint, "0001", "DROP TABLE otra_tabla;")

    reopened = _destructive_item(approver)
    assert reopened["detail"]["version"] == "0001"
    new_detail = _detail(approver, reopened).json()["data"]
    assert new_detail["approval_status"] == "stale_hash"
    assert new_detail["sql_hash"] != detail["sql_hash"]


def test_the_detail_of_an_unknown_or_clean_version_is_404(admin_client, drop_blueprint):
    approver = _second_owner(admin_client, "aprobador")
    r = approver.get("/api/v1/pending-approvals/destructive-migrations/999999")
    assert r.status_code == 404, r.text
    assert _code(r) == "destructive_approval.not_found"


# --------------------------------------------------------------------------- #
# Elevaciones de acceso                                                        #
# --------------------------------------------------------------------------- #
def _request_owner_elevation(admin_client, username: str = "futuro-owner") -> int:
    r = admin_client.post(
        "/api/v1/gateway-users",
        json={"username": username, "full_name": "Persona de test", "gateway_role": "owner"},
    )
    assert r.status_code == 202, r.text
    return r.json()["data"]["pending_request"]["id"]


def test_an_elevation_request_is_visible_only_to_access_admins(admin_client):
    request_id = _request_owner_elevation(admin_client)

    owner = _second_owner(admin_client, "otro-owner")
    assert TYPE_ACCESS_ELEVATION not in _count(owner)["types_visible"]
    assert _list(owner, type=TYPE_ACCESS_ELEVATION) == []

    second_access_admin = approver_client()
    try:
        items = _list(second_access_admin, type=TYPE_ACCESS_ELEVATION)
    finally:
        release_approver()
    assert [item["key"] for item in items] == [f"{TYPE_ACCESS_ELEVATION}:{request_id}"]


def test_the_requester_cannot_decide_their_own_elevation(admin_client):
    request_id = _request_owner_elevation(admin_client)

    (item,) = _list(admin_client, type=TYPE_ACCESS_ELEVATION)
    assert item["can_decide"] is False
    assert item["blocked_reason"] == "access.self_approval_forbidden"
    assert item["actions"]["reject"]["path"].endswith(f"/access-requests/{request_id}/reject")


def test_a_second_access_admin_approves_an_elevation_from_the_inbox_once(admin_client):
    request_id = _request_owner_elevation(admin_client)

    second_access_admin = approver_client()
    try:
        (item,) = _list(second_access_admin, type=TYPE_ACCESS_ELEVATION)
        assert item["can_decide"] is True
        approve = item["actions"]["approve"]
        assert approve["path"] == f"/api/v1/access-requests/{request_id}/approve"

        first = second_access_admin.post(approve["path"], json={})
        assert first.status_code == 200, first.text
        # Compare-and-set del endpoint existente: la segunda vez ya no está pendiente.
        second = second_access_admin.post(approve["path"], json={})
        assert second.status_code == 409, second.text
        assert _list(second_access_admin, type=TYPE_ACCESS_ELEVATION) == []
    finally:
        release_approver()


# --------------------------------------------------------------------------- #
# Owner acotado a un entorno                                                   #
# --------------------------------------------------------------------------- #
def _scoped_owner_without_production(admin_client, username: str = "acotado"):
    """
    Un owner al que se le acota ``production`` a ``viewer`` por grant de alcance: en el resto de
    los entornos sigue siendo owner, pero NO puede aprobar donde se bloquea lo destructivo.
    """
    datos = create_user(admin_client, username, gateway_role="owner")
    with Database().engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO access_grants (user_id, scope_type, scope_id, role, created_at) "
                "VALUES (:u, 'environment', :e, 'viewer', CURRENT_TIMESTAMP)"
            ),
            {"u": datos["id"], "e": env_id("production")},
        )
    return client_as(datos, username)


def test_an_owner_without_authority_in_production_is_not_offered_the_approval(
    admin_client, drop_blueprint, production_database
):
    scoped_owner = _scoped_owner_without_production(admin_client)

    assert _list(scoped_owner, type=TYPE_DESTRUCTIVE) == []
    assert _count(scoped_owner)["by_type"].get(TYPE_DESTRUCTIVE, 0) == 0

    migration_id = _destructive_item(admin_client)["detail"]["migration_id"]
    detail = scoped_owner.get(f"/api/v1/pending-approvals/destructive-migrations/{migration_id}")
    assert detail.status_code == 403, detail.text
    # Y el endpoint existente coincide: la bandeja no ofrece lo que el endpoint rechazaría.
    refused = scoped_owner.post(
        f"/api/v1/database-models/{drop_blueprint}/migrations/0001/destructive-approvals",
        json={"direction": "up", "expected_sql_hash": "0" * 64, "reason": REASON},
    )
    assert refused.status_code == 403, refused.text
    assert _code(refused) == "access.forbidden"


# --------------------------------------------------------------------------- #
# Capacidades puntuales                                                        #
# --------------------------------------------------------------------------- #
def test_a_capability_grant_is_visible_only_to_access_admins_and_blocks_the_requester(
    admin_client, target, second
):
    response = _grant(admin_client, target, SENSITIVE, scope_id=env_id(DEV))
    assert response.status_code == 201, response.text
    grant_id = response.json()["data"]["id"]
    expected_key = f"capability_grant:{grant_id}"

    # Quien la pidió la ve, pero no puede decidirla.
    (own_item,) = _list(admin_client, type="capability_grant")
    assert own_item["key"] == expected_key
    assert own_item["can_decide"] is False

    _, second_admin = second
    (item,) = _list(second_admin, type="capability_grant")
    assert item["can_decide"] is True
    assert item["actions"]["approve"]["path"] == f"/api/v1/capability-grants/{grant_id}/approve"

    # Un owner sin access_admin no ve el tipo.
    plain_owner = _second_owner(admin_client, "owner-sin-acceso")
    assert "capability_grant" not in _count(plain_owner)["types_visible"]
    assert _list(plain_owner, type="capability_grant") == []


def test_rejecting_a_capability_grant_from_the_inbox_clears_it(admin_client, target, second):
    assert _grant(admin_client, target, SENSITIVE, scope_id=env_id(DEV)).status_code == 201
    _, second_admin = second
    (item,) = _list(second_admin, type="capability_grant")

    rejected = second_admin.post(item["actions"]["reject"]["path"], json={})
    assert rejected.status_code == 200, rejected.text
    assert _list(second_admin, type="capability_grant") == []


# --------------------------------------------------------------------------- #
# Acceso a datos                                                               #
# --------------------------------------------------------------------------- #
def test_a_data_access_request_is_decidable_by_another_owner_only(admin_client, motor):
    database_id = _con_credencial(admin_client, motor, slug="production")
    assert admin_client.post(REQUEST.format(db=database_id)).status_code == 200

    (own_item,) = _list(admin_client, type="data_access")
    assert own_item["key"] == f"data_access:{database_id}"
    assert own_item["can_decide"] is False
    assert own_item["blocked_reason"] == "data_access.self_approval_forbidden"

    other_owner = _second_owner(admin_client, "otro-owner")
    (item,) = _list(other_owner, type="data_access")
    assert item["can_decide"] is True
    assert item["actions"]["approve"]["path"].endswith(
        f"/managed-databases/{database_id}/data-access/approve"
    )
    assert item["actions"]["reject"]["method"] == "POST"
    assert item["actions"]["reject"]["path"].endswith(
        f"/managed-databases/{database_id}/data-access/reject"
    )

    viewer = _viewer(admin_client)
    assert _list(viewer, type="data_access") == []
    assert "data_access" not in _count(viewer)["types_visible"]


def test_the_combined_list_is_paginated_and_sorted_newest_first(admin_client, target, second):
    assert _grant(admin_client, target, SENSITIVE, scope_id=env_id(DEV)).status_code == 201
    _request_owner_elevation(admin_client)
    _, second_admin = second

    everything = _list(second_admin)
    assert len(everything) == 2
    created = [item["created_at"] for item in everything]
    assert created == sorted(created, reverse=True)

    pages = []
    for page_number in (1, 2):
        page = second_admin.get(
            "/api/v1/pending-approvals", params={"page": page_number, "size": 1}
        )
        assert page.status_code == 200, page.text
        (page_item,) = page.json()["data"]
        pages.append(page_item["key"])
    assert sorted(pages) == sorted(item["key"] for item in everything)


def test_the_counter_completes_a_missing_verdict_instead_of_under_reporting(
    admin_client, drop_blueprint, production_database
):
    approver = _second_owner(admin_client, "aprobador")
    with Database().engine.begin() as conn:
        conn.execute(text("DELETE FROM model_migration_destructive_verdicts"))

    # El contador solo completa lo que falta: no queda en 0 mientras la lista muestra 1.
    assert _count(approver)["by_type"][TYPE_DESTRUCTIVE] == 1
    with Database().engine.begin() as conn:
        stored = conn.execute(
            text("SELECT COUNT(*) FROM model_migration_destructive_verdicts")
        ).scalar()
    assert stored > 0


def test_every_catalog_type_has_an_approve_capability_and_no_duplicates():
    # El vocabulario cerrado del catálogo es el contrato con la SPA: un tipo sin capacidad de
    # aprobar quedaría visible para nadie (o, peor, sin regla de quién lo ve).
    catalog_types = pending_approval_catalog.PENDING_APPROVAL_TYPES
    assert len(set(catalog_types)) == len(catalog_types)
    assert set(catalog_types) == set(pending_approval_controller._APPROVE_CAPABILITY)
