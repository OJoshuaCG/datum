"""
``GET /database-clones/{id}/items``: filtros ``status``/``kind`` y ``meta.status_counts``.

Lo que se fija:

- Sin filtros el comportamiento no cambia (todos los pasos, orden por ``seq``), más ``meta``.
- ``status`` y ``kind`` filtran en el servidor, se combinan, y ``pagination.total`` los refleja.
- ``pending`` incluye los pasos sin estado (``NULL``), que el modelo define como «aún no ejecutado».
- ``status_counts`` trae siempre las cuatro claves, respeta ``kind`` y NO respeta ``status``.
- Un valor fuera del vocabulario es 422 ``clone.invalid_item_filter`` (no una lista vacía).
- Página fuera de rango = lista vacía con los conteos intactos; job inexistente = 404.
"""

from datetime import datetime

from app.core.database import Database
from app.models.clone_job import CloneJob, CloneJobItem

FUTURE = datetime(2030, 1, 1)


def _seed_job_with_items(item_specs: list[tuple[str, str | None]]) -> int:
    """Crea un job y un paso por cada ``(kind, status)``; ``seq`` sigue el orden recibido."""
    session = Database().get_declarative_base_session()
    try:
        job = CloneJob(
            source_server_id=1, source_database_name="src", source_engine="mysql",
            target_server_id=1, target_database_name="src_copy", target_engine="mysql",
            include_data=True, clean_mode="none", target_mode="new", adopt_target=False,
            is_full_clone=True, copy_intent="structure_and_data", source_fingerprint="f" * 64,
            expires_at=FUTURE, status="succeeded", cancel_requested=False,
        )
        session.add(job)
        session.flush()
        for sequence_number, (kind, status) in enumerate(item_specs, start=1):
            session.add(
                CloneJobItem(
                    job_id=job.id, seq=sequence_number, kind=kind, object_type="table",
                    object_name=f"t{sequence_number}", status=status,
                )
            )
        session.commit()
        return job.id
    finally:
        session.close()


def _items(client, job_id: int, **params):
    return client.get(f"/api/v1/database-clones/{job_id}/items", params=params)


# structure: applied, applied, failed | data: applied, failed, skipped, NULL | adopt: pending
MIXED_ITEMS = [
    ("structure", "applied"),
    ("structure", "applied"),
    ("structure", "failed"),
    ("data", "applied"),
    ("data", "failed"),
    ("data", "skipped"),
    ("data", None),
    ("adopt", "pending"),
]


def test_without_filters_returns_every_step_in_order_plus_counts(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    r = _items(admin_client, job_id)

    assert r.status_code == 200, r.text
    body = r.json()
    assert [item["seq"] for item in body["data"]] == list(range(1, 9))
    assert body["pagination"]["total"] == 8
    assert body["meta"]["status_counts"] == {"pending": 2, "applied": 3, "failed": 2, "skipped": 1}


def test_status_filter_returns_only_that_status_and_total_follows(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    body = _items(admin_client, job_id, status="failed").json()

    assert [item["seq"] for item in body["data"]] == [3, 5]
    assert {item["status"] for item in body["data"]} == {"failed"}
    assert body["pagination"]["total"] == 2


def test_pending_filter_includes_steps_without_a_status(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    body = _items(admin_client, job_id, status="pending").json()

    assert [item["seq"] for item in body["data"]] == [7, 8]
    assert [item["status"] for item in body["data"]] == [None, "pending"]
    assert body["pagination"]["total"] == 2


def test_kind_filter_and_combination_with_status(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    only_data = _items(admin_client, job_id, kind="data").json()
    assert [item["seq"] for item in only_data["data"]] == [4, 5, 6, 7]

    data_failed = _items(admin_client, job_id, kind="data", status="failed").json()
    assert [item["seq"] for item in data_failed["data"]] == [5]
    assert data_failed["pagination"]["total"] == 1


def test_counts_respect_kind_but_never_the_status_filter(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    body = _items(admin_client, job_id, kind="data", status="failed").json()

    # Las cifras de las pestañas siguen mostrando TODOS los estados del tipo elegido.
    assert body["meta"]["status_counts"] == {"pending": 1, "applied": 1, "failed": 1, "skipped": 1}


def test_filters_paginate_over_the_filtered_set(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    first = _items(admin_client, job_id, status="applied", size=2, page=1).json()
    second = _items(admin_client, job_id, status="applied", size=2, page=2).json()

    assert [item["seq"] for item in first["data"]] == [1, 2]
    assert [item["seq"] for item in second["data"]] == [4]
    assert first["pagination"]["total"] == 3 and first["pagination"]["pages"] == 2


def test_an_empty_page_keeps_the_counts(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    body = _items(admin_client, job_id, status="failed", page=9).json()

    assert body["data"] == []
    assert body["pagination"]["total"] == 2
    assert body["meta"]["status_counts"]["failed"] == 2


def test_a_job_without_steps_reports_four_zero_counts(admin_client):
    job_id = _seed_job_with_items([])

    body = _items(admin_client, job_id, status="failed").json()

    assert body["data"] == [] and body["pagination"]["total"] == 0
    assert body["meta"]["status_counts"] == {"pending": 0, "applied": 0, "failed": 0, "skipped": 0}


def test_an_invalid_status_or_kind_is_a_422_with_a_stable_code(admin_client):
    job_id = _seed_job_with_items(MIXED_ITEMS)

    bad_status = _items(admin_client, job_id, status="fail")
    assert bad_status.status_code == 422, bad_status.text
    detail = bad_status.json()["detail"]["public_context"]
    assert detail["code"] == "clone.invalid_item_filter"
    assert detail["filter"] == "status"
    assert detail["allowed"] == ["pending", "applied", "failed", "skipped"]

    bad_kind = _items(admin_client, job_id, kind="schema")
    assert bad_kind.status_code == 422, bad_kind.text
    detail = bad_kind.json()["detail"]["public_context"]
    assert detail["code"] == "clone.invalid_item_filter" and detail["filter"] == "kind"
    assert detail["allowed"] == ["clean", "structure", "data", "adopt"]


def test_an_unknown_job_is_a_404_even_with_valid_filters(admin_client):
    assert _items(admin_client, 987654, status="failed").status_code == 404


