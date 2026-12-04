"""
Reaper de operaciones abandonadas y su efecto en ``GET /api/v1/operations/active``.

Lo que se fija:

- El umbral es ESTRICTO: exactamente el umbral de antigüedad todavía no es abandono; un segundo
  más, sí.
- Un worker vivo en este proceso (o el lote vivo de un clon hijo) nunca se toca.
- Un plan de lote ``pending`` vigente NO se cierra (el operador aún puede confirmarlo); vencido, sí.
- Compare-and-set: si el job avanzó entre el SELECT y el UPDATE, no se pisa.
- Idempotente, un caso por tipo, y el script ``--dry-run`` solo lee.
- ``/operations/active`` omite lo abandonado aunque el reaper no haya corrido.

Correr: ``~/.claude/scripts/run-tests.sh tests/test_abandoned_operations.py``
"""

from datetime import datetime, timedelta

import pytest

from app.core.database import Database
from app.models.clone_batch import CloneBatch, CloneBatchItem
from app.models.clone_job import CloneJob
from app.models.collation_conversion_job import CollationConversionJob
from app.models.export_job import ExportJob
from app.models.migration_apply_job import MigrationApplyJob
from app.services import abandoned_operations as reaper
from app.services import clone_batch_runner, clone_runner
from app.services import operations_catalog as catalog

URL = "/api/v1/operations/active"
# Sin microsegundos: SQLite compara cadenas y el límite exacto tiene que ser exacto.
NOW = datetime(2030, 6, 1, 12, 0, 0)
FUTURE = datetime(2031, 1, 1)
PAST = datetime(2029, 1, 1)
THRESHOLD = timedelta(hours=catalog.ABANDONED_AFTER_HOURS)


def _commit(*rows):
    session = Database().get_declarative_base_session()
    try:
        session.add_all(rows)
        session.commit()
        return [row.id for row in rows]
    finally:
        session.close()


def _set_updated_at(model, row_id: int, stamp: datetime):
    """``onupdate`` pisaría ``updated_at`` en cualquier UPDATE del ORM: va por Core."""
    session = Database().get_declarative_base_session()
    try:
        session.execute(model.__table__.update().where(model.__table__.c.id == row_id).values(updated_at=stamp))
        session.commit()
    finally:
        session.close()


def _row(model, row_id: int):
    session = Database().get_declarative_base_session()
    try:
        row = session.get(model, row_id)
        session.expunge(row)
        return row
    finally:
        session.close()


def _apply_all(status: str):
    return MigrationApplyJob(
        model_id=1, on_failure="auto", total_databases=5, matched_databases=5, planned=5,
        processed=2, failed=0, results="[]", status=status, created_by_username="ana",
    )


def _clone(status: str, name: str = "src"):
    return CloneJob(
        source_server_id=1, source_database_name=name, source_engine="mysql",
        target_server_id=1, target_database_name=f"{name}_copy", target_engine="mysql",
        include_data=False, clean_mode="none", target_mode="new", adopt_target=False,
        is_full_clone=True, copy_intent="structure_only", source_fingerprint="f" * 64,
        expires_at=FUTURE, status=status, cancel_requested=False,
    )


def _batch(status: str, expires_at: datetime = FUTURE):
    return CloneBatch(
        source_server_id=1, target_server_id=1, copy_intent="structure_only", total=2,
        expires_at=expires_at, status=status, created_by_username="ana",
    )


def _export(status: str):
    return ExportJob(
        server_id=1, database_name="exp_db", engine="mysql", spec="{}", source_fingerprint="f" * 64,
        expires_at=FUTURE, status=status,
    )


def _collation(status: str):
    return CollationConversionJob(
        server_id=1, database_name="col_db", engine="mysql", target_collation="utf8mb4_unicode_ci",
        source_fingerprint="f" * 64, expires_at=FUTURE, status=status,
    )


def _link_child(batch_id: int, clone_job_id: int, seq: int = 1):
    _commit(
        CloneBatchItem(
            batch_id=batch_id, seq=seq, source_database_name=f"s{seq}",
            target_database_name=f"t{seq}", target_mode="new", clone_job_id=clone_job_id,
        )
    )


@pytest.fixture(autouse=True)
def _fresh_schema(client):
    """Esquema limpio por test (el ``client`` lo recrea)."""
    return client


@pytest.fixture
def no_live_workers(monkeypatch):
    monkeypatch.setattr(clone_runner._pool, "_live_job_ids", {})
    monkeypatch.setattr(clone_batch_runner._pool, "_live_job_ids", {})


# --------------------------------------------------------------------------- #
# Umbral                                                                         #
# --------------------------------------------------------------------------- #
def test_exactamente_el_umbral_no_es_abandono_y_un_segundo_mas_si():
    (exact,) = _commit(_apply_all("running"))
    (older,) = _commit(_apply_all("running"))
    _set_updated_at(MigrationApplyJob, exact, NOW - THRESHOLD)
    _set_updated_at(MigrationApplyJob, older, NOW - THRESHOLD - timedelta(seconds=1))

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_APPLY_ALL] == [older]
    assert _row(MigrationApplyJob, exact).status == "running"
    closed = _row(MigrationApplyJob, older)
    assert closed.status == "interrupted"
    assert "abandonada" in closed.error.lower()
    assert closed.finished_at == NOW


def test_umbral_desactivado_no_cierra_nada(monkeypatch):
    monkeypatch.setattr(catalog, "ABANDONED_AFTER", None)
    (job,) = _commit(_apply_all("running"))
    _set_updated_at(MigrationApplyJob, job, PAST)

    assert all(not ids for ids in reaper.reap_abandoned(NOW).values())
    assert _row(MigrationApplyJob, job).status == "running"


# --------------------------------------------------------------------------- #
# Un caso por tipo                                                               #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("kind", "model", "factory", "status"),
    [
        (catalog.KIND_APPLY_ALL, MigrationApplyJob, _apply_all, "pending"),
        (catalog.KIND_APPLY_ALL, MigrationApplyJob, _apply_all, "running"),
        (catalog.KIND_CLONE, CloneJob, _clone, "running"),
        (catalog.KIND_CLONE_BATCH, CloneBatch, _batch, "running"),
        (catalog.KIND_EXPORT, ExportJob, _export, "running"),
        (catalog.KIND_COLLATION, CollationConversionJob, _collation, "running"),
    ],
)
def test_cada_tipo_se_cierra_como_interrupted(no_live_workers, kind, model, factory, status):
    (row_id,) = _commit(factory(status))
    _set_updated_at(model, row_id, NOW - THRESHOLD - timedelta(hours=1))

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[kind] == [row_id]
    assert _row(model, row_id).status == "interrupted"


@pytest.mark.parametrize(
    ("model", "factory"),
    [(CloneJob, _clone), (ExportJob, _export), (CollationConversionJob, _collation)],
)
def test_un_pending_de_clon_export_o_collation_es_un_plan_y_no_se_toca(no_live_workers, model, factory):
    (row_id,) = _commit(factory("pending"))
    _set_updated_at(model, row_id, PAST)

    reaper.reap_abandoned(NOW)

    assert _row(model, row_id).status == "pending"


def test_lo_ya_terminado_no_se_toca(no_live_workers):
    (done,) = _commit(_apply_all("done"))
    _set_updated_at(MigrationApplyJob, done, PAST)

    reaper.reap_abandoned(NOW)

    assert _row(MigrationApplyJob, done).status == "done"


# --------------------------------------------------------------------------- #
# Plan de lote                                                                   #
# --------------------------------------------------------------------------- #
def test_plan_de_lote_pending_vigente_no_se_cierra_y_vencido_si(no_live_workers):
    (valid_plan,) = _commit(_batch("pending", expires_at=NOW + timedelta(hours=1)))
    (expired_plan,) = _commit(_batch("pending", expires_at=NOW - timedelta(hours=1)))
    for batch_id in (valid_plan, expired_plan):
        _set_updated_at(CloneBatch, batch_id, NOW - THRESHOLD - timedelta(hours=1))

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_CLONE_BATCH] == [expired_plan]
    assert _row(CloneBatch, valid_plan).status == "pending"


def test_cerrar_un_lote_deja_skipped_sus_filas_sin_arrancar(no_live_workers):
    (batch_id,) = _commit(_batch("running"))
    _commit(
        CloneBatchItem(
            batch_id=batch_id, seq=1, source_database_name="s1", target_database_name="t1",
            target_mode="new", outcome="pending",
        )
    )
    _set_updated_at(CloneBatch, batch_id, PAST)

    reaper.reap_abandoned(NOW)

    session = Database().get_declarative_base_session()
    try:
        outcome = session.query(CloneBatchItem.outcome).filter(CloneBatchItem.batch_id == batch_id).scalar()
    finally:
        session.close()
    assert outcome == "skipped"


def test_lote_con_un_hijo_de_latido_reciente_corre_en_otro_proceso_y_no_se_cierra(no_live_workers):
    (batch_id,) = _commit(_batch("running"))
    (child_id,) = _commit(_clone("running"))
    _link_child(batch_id, child_id)
    _set_updated_at(CloneBatch, batch_id, PAST)
    _set_updated_at(CloneJob, child_id, NOW - timedelta(minutes=5))

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_CLONE_BATCH] == []
    assert _row(CloneBatch, batch_id).status == "running"


# --------------------------------------------------------------------------- #
# Worker vivo                                                                    #
# --------------------------------------------------------------------------- #
def test_un_worker_vivo_en_este_proceso_nunca_se_cierra(monkeypatch):
    (live_job,) = _commit(_clone("running"))
    (dead_job,) = _commit(_clone("running", "otro"))
    for job_id in (live_job, dead_job):
        _set_updated_at(CloneJob, job_id, PAST)
    monkeypatch.setattr(clone_runner._pool, "_live_job_ids", {live_job: 1})
    monkeypatch.setattr(clone_batch_runner._pool, "_live_job_ids", {})

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_CLONE] == [dead_job]
    assert _row(CloneJob, live_job).status == "running"


def test_el_clon_hijo_de_un_lote_vivo_cuenta_como_vivo(monkeypatch):
    (batch_id,) = _commit(_batch("running"))
    (child_id,) = _commit(_clone("running"))
    _link_child(batch_id, child_id)
    _set_updated_at(CloneBatch, batch_id, PAST)
    _set_updated_at(CloneJob, child_id, PAST)
    monkeypatch.setattr(clone_runner._pool, "_live_job_ids", {})
    monkeypatch.setattr(clone_batch_runner._pool, "_live_job_ids", {batch_id: 1})

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_CLONE] == []
    assert reaped[catalog.KIND_CLONE_BATCH] == []
    assert _row(CloneJob, child_id).status == "running"


# --------------------------------------------------------------------------- #
# Compare-and-set e idempotencia                                                 #
# --------------------------------------------------------------------------- #
def test_si_el_job_avanzo_entre_el_select_y_el_update_no_se_pisa(monkeypatch, no_live_workers):
    (job,) = _commit(_apply_all("running"))
    _set_updated_at(MigrationApplyJob, job, NOW - timedelta(minutes=1))  # latido fresco
    monkeypatch.setattr(
        reaper, "find_abandoned",
        lambda session, now=None: {spec.kind: ([job] if spec.kind == catalog.KIND_APPLY_ALL else []) for spec in reaper._SPECS},
    )

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_APPLY_ALL] == []
    assert _row(MigrationApplyJob, job).status == "running"


def test_es_idempotente(no_live_workers):
    (job,) = _commit(_export("running"))
    _set_updated_at(ExportJob, job, PAST)

    first = reaper.reap_abandoned(NOW)
    second = reaper.reap_abandoned(NOW)

    assert first[catalog.KIND_EXPORT] == [job]
    assert second[catalog.KIND_EXPORT] == []


def test_find_abandoned_es_solo_lectura(no_live_workers):
    (job,) = _commit(_collation("running"))
    _set_updated_at(CollationConversionJob, job, PAST)

    with_session = Database().get_declarative_base_session()
    try:
        found = reaper.find_abandoned(with_session, NOW)
    finally:
        with_session.close()

    assert found[catalog.KIND_COLLATION] == [job]
    assert _row(CollationConversionJob, job).status == "running"


# --------------------------------------------------------------------------- #
# /operations/active                                                             #
# --------------------------------------------------------------------------- #
def _active_ids(client, kind):
    response = client.get(URL)
    assert response.status_code == 200, response.text
    return sorted(o["id"] for o in response.json()["data"]["operations"] if o["kind"] == kind)


def test_el_endpoint_omite_lo_abandonado_aunque_el_reaper_no_haya_corrido(admin_client, no_live_workers):
    stale_ago = THRESHOLD + timedelta(hours=1)
    (stale_apply, fresh_apply) = _commit(_apply_all("pending"), _apply_all("running"))
    (stale_batch,) = _commit(_batch("pending"))
    (stale_clone,) = _commit(_clone("running"))
    now = datetime.utcnow()
    for model, row_id in ((MigrationApplyJob, stale_apply), (CloneBatch, stale_batch), (CloneJob, stale_clone)):
        _set_updated_at(model, row_id, now - stale_ago)

    assert _active_ids(admin_client, "apply_all") == [fresh_apply]
    assert _active_ids(admin_client, "clone_batch") == []
    assert _active_ids(admin_client, "clone") == []


def test_el_endpoint_sigue_listando_un_worker_vivo_aunque_su_latido_sea_viejo(admin_client, monkeypatch):
    (live_job,) = _commit(_clone("running"))
    _set_updated_at(CloneJob, live_job, datetime.utcnow() - THRESHOLD - timedelta(hours=5))
    monkeypatch.setattr(clone_runner._pool, "_live_job_ids", {live_job: 1})
    monkeypatch.setattr(clone_batch_runner._pool, "_live_job_ids", {})

    assert _active_ids(admin_client, "clone") == [live_job]


def test_el_endpoint_con_umbral_desactivado_no_filtra(admin_client, monkeypatch, no_live_workers):
    monkeypatch.setattr(catalog, "ABANDONED_AFTER", None)
    (job,) = _commit(_apply_all("running"))
    _set_updated_at(MigrationApplyJob, job, PAST)

    assert _active_ids(admin_client, "apply_all") == [job]


def test_el_endpoint_sin_nada_devuelve_pagina_vacia(admin_client, no_live_workers):
    assert admin_client.get(URL).json()["data"]["operations"] == []


# --------------------------------------------------------------------------- #
# Script de solo lectura                                                         #
# --------------------------------------------------------------------------- #
def test_el_script_lista_lo_que_cerraria_y_no_modifica_nada(no_live_workers):
    import importlib.util
    from pathlib import Path

    script_path = Path(__file__).resolve().parent.parent / "scripts" / "reap_abandoned_operations.py"
    spec = importlib.util.spec_from_file_location("reap_abandoned_operations_script", script_path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    (job,) = _commit(_apply_all("running"))
    _set_updated_at(MigrationApplyJob, job, NOW - THRESHOLD - timedelta(hours=2))

    session = Database().get_declarative_base_session()
    try:
        report = script.build_report(session, NOW)
    finally:
        session.close()

    assert [(e["kind"], e["id"], e["status"]) for e in report] == [("apply_all", job, "running")]
    assert report[0]["hours_without_progress"] == float(catalog.ABANDONED_AFTER_HOURS + 2)
    assert _row(MigrationApplyJob, job).status == "running"


def test_un_lote_y_su_clon_hijo_abandonados_se_cierran_en_la_misma_pasada(no_live_workers):
    (batch_id,) = _commit(_batch("running"))
    (child_id,) = _commit(_clone("running"))
    _link_child(batch_id, child_id)
    _set_updated_at(CloneBatch, batch_id, PAST)
    _set_updated_at(CloneJob, child_id, PAST)

    reaped = reaper.reap_abandoned(NOW)

    assert reaped[catalog.KIND_CLONE_BATCH] == [batch_id]
    assert reaped[catalog.KIND_CLONE] == [child_id]


# --------------------------------------------------------------------------- #
# Cableado: OperationsController y la tarea periódica de main.py      #
# --------------------------------------------------------------------------- #
def test_operations_controller_aplica_el_filtro_de_abandonadas_a_cada_tipo(no_live_workers):
    from app.controllers.operations_controller import OperationsController

    (stale_export,) = _commit(_export("running"))
    (fresh_export,) = _commit(_export("running"))
    _set_updated_at(ExportJob, stale_export, datetime.utcnow() - THRESHOLD - timedelta(hours=1))

    class _EveryCapability:
        def has(self, capability):
            return True

    result = OperationsController().active(_EveryCapability())  # type: ignore[arg-type]

    exports = [o["id"] for o in result["operations"] if o["kind"] == "export"]
    assert exports == [fresh_export]


def test_la_tarea_periodica_de_main_corre_el_reaper_y_sobrevive_a_un_fallo(monkeypatch):
    import asyncio

    import main

    calls: list[str] = []

    def fake_reap() -> int:
        calls.append("reap")
        if len(calls) == 1:
            raise RuntimeError("fallo transitorio")
        return 0

    monkeypatch.setattr(reaper, "reap_abandoned_count", fake_reap)

    async def run_two_passes() -> None:
        sleeps = 0
        real_sleep = asyncio.sleep

        async def counting_sleep(_seconds):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 2:
                raise asyncio.CancelledError
            await real_sleep(0)

        monkeypatch.setattr(main.asyncio, "sleep", counting_sleep)
        with pytest.raises(asyncio.CancelledError):
            await main._reap_abandoned_operations_periodically(1)

    asyncio.run(run_two_passes())

    assert calls == ["reap", "reap"]
