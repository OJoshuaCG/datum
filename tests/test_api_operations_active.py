"""
``GET /api/v1/operations/active``: la barra de actividad global.

Lo que se fija:

- Aparece lo que está EN CURSO y solo eso: ``running`` de clonado, exportación y collation, y
  ``pending``+``running`` donde ``pending`` es «en cola» de verdad (apply-all y lotes de clonado).
- Un ``pending`` de clonado/exportación/collation es un PLAN sin ejecutar y NO aparece (si no, los
  planes abandonados llenarían la barra para siempre).
- Los jobs hijos de un lote de clonado no se duplican: el lote es el agrupador.
- ``stalled`` marca una operación sin cambios hace más de 10 minutos; no cierra nada.
- Solo se ven los tipos cuya capacidad de lectura tiene la persona; el payload es solo estado.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_api_operations_active``
"""

from datetime import datetime, timedelta

from app.core.database import Database
from app.models.clone_batch import CloneBatch, CloneBatchItem
from app.models.clone_job import CloneJob
from app.models.collation_conversion_job import CollationConversionJob
from app.models.export_job import ExportJob
from app.models.migration_apply_job import MigrationApplyJob

URL = "/api/v1/operations/active"
FUTURE = datetime(2030, 1, 1)


def _commit(*rows):
    session = Database().get_declarative_base_session()
    try:
        session.add_all(rows)
        session.commit()
        return [row.id for row in rows]
    finally:
        session.close()


def _touch(model, row_id: int, minutes_ago: int):
    """Fuerza ``updated_at`` (``onupdate`` lo pisaría en cualquier UPDATE, así que va por Core)."""
    session = Database().get_declarative_base_session()
    try:
        stamp = datetime.utcnow() - timedelta(minutes=minutes_ago)
        session.execute(model.__table__.update().where(model.__table__.c.id == row_id).values(updated_at=stamp))
        session.commit()
    finally:
        session.close()


def _apply_all(status: str, **kw):
    return MigrationApplyJob(
        model_id=kw.pop("model_id", 1), on_failure="auto", total_databases=5, matched_databases=5,
        planned=5, processed=kw.pop("processed", 2), failed=kw.pop("failed", 0), results="[]",
        status=status, created_by_username="ana", **kw,
    )


def _clone(status: str, name: str = "src", **kw):
    return CloneJob(
        source_server_id=1, source_database_name=name, source_engine="mysql",
        target_server_id=1, target_database_name=f"{name}_copy", target_engine="mysql",
        include_data=False, clean_mode="none", target_mode="new", adopt_target=False,
        is_full_clone=True, copy_intent="structure_only", source_fingerprint="f" * 64,
        expires_at=FUTURE, status=status, cancel_requested=False,
        confirm_token="NO-DEBE-SALIR", error="Duplicate entry 'x@y.com'", **kw,
    )


def _export(status: str, **kw):
    return ExportJob(
        server_id=1, database_name="exp_db", engine="mysql", spec="{}", source_fingerprint="f" * 64,
        expires_at=FUTURE, status=status, **kw,
    )


def _collation(status: str, **kw):
    return CollationConversionJob(
        server_id=1, database_name="col_db", engine="mysql", target_collation="utf8mb4_unicode_ci",
        source_fingerprint="f" * 64, expires_at=FUTURE, status=status, **kw,
    )


def _active(client):
    r = client.get(URL)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _ids(data, kind):
    return sorted(o["id"] for o in data["operations"] if o["kind"] == kind)


def test_sin_nada_en_curso_devuelve_vacio_y_los_tipos_visibles(admin_client):
    data = _active(admin_client)
    assert data["operations"] == []
    assert set(data["kinds_visible"]) == {"apply_all", "clone", "clone_batch", "export", "collation"}


def test_cuenta_lo_que_esta_en_curso_de_cada_tipo(admin_client):
    (a,) = _commit(_apply_all("running"))
    (c,) = _commit(_clone("running", phase="data"))
    (e,) = _commit(_export("running", phase="structure"))
    (k,) = _commit(_collation("running", phase="tables"))
    data = _active(admin_client)
    assert _ids(data, "apply_all") == [a] and _ids(data, "clone") == [c]
    assert _ids(data, "export") == [e] and _ids(data, "collation") == [k]
    apply = next(o for o in data["operations"] if o["kind"] == "apply_all")
    assert (apply["done"], apply["total"], apply["failed"]) == (2, 5, 0)
    assert apply["created_by_username"] == "ana"
    clone = next(o for o in data["operations"] if o["kind"] == "clone")
    assert clone["phase"] == "data" and clone["target_database_name"] == "src_copy"


def test_un_pending_de_apply_all_es_cola_y_cuenta(admin_client):
    (queued,) = _commit(_apply_all("pending", processed=0))
    assert _ids(_active(admin_client), "apply_all") == [queued]


def test_un_pending_de_clonado_exportacion_o_collation_es_un_plan_y_no_cuenta(admin_client):
    _commit(_clone("pending"), _export("pending"), _collation("pending"))
    data = _active(admin_client)
    assert data["operations"] == []


def test_lo_terminado_no_aparece(admin_client):
    _commit(
        _apply_all("done"), _apply_all("failed"), _apply_all("interrupted"),
        _clone("succeeded"), _clone("failed"), _export("canceled"), _collation("interrupted"),
    )
    assert _active(admin_client)["operations"] == []


def test_el_lote_agrupa_a_sus_hijos_y_cuenta_los_terminados(admin_client):
    jobs = [_clone("running", "a"), _clone("succeeded", "b"), _clone("succeeded", "c")]
    ids = _commit(*jobs)
    session = Database().get_declarative_base_session()
    try:
        batch = CloneBatch(
            source_server_id=1, target_server_id=1, copy_intent="structure_only", total=3,
            expires_at=FUTURE, status="running", created_by_username="ana",
        )
        session.add(batch)
        session.flush()
        for seq, job_id in enumerate(ids, start=1):
            session.add(
                CloneBatchItem(
                    batch_id=batch.id, seq=seq, source_database_name=f"s{seq}",
                    target_database_name=f"t{seq}", target_mode="new", clone_job_id=job_id,
                )
            )
        session.commit()
        batch_id = batch.id
    finally:
        session.close()
    suelto = _commit(_clone("running", "suelto"))[0]

    data = _active(admin_client)
    assert _ids(data, "clone_batch") == [batch_id]
    lote = next(o for o in data["operations"] if o["kind"] == "clone_batch")
    assert (lote["done"], lote["total"]) == (2, 3)
    # El hijo que corre NO se duplica; el job suelto sí aparece.
    assert _ids(data, "clone") == [suelto]


def test_marca_posiblemente_colgada_pasados_10_minutos_sin_cambios(admin_client):
    (fresh,) = _commit(_apply_all("running"))
    (old,) = _commit(_apply_all("running"))
    _touch(MigrationApplyJob, old, minutes_ago=11)
    _touch(MigrationApplyJob, fresh, minutes_ago=2)
    by_id = {o["id"]: o for o in _active(admin_client)["operations"]}
    assert by_id[old]["stalled"] is True
    assert by_id[fresh]["stalled"] is False


def test_el_payload_es_solo_estado_nunca_tokens_ni_errores(admin_client):
    _commit(_clone("running"))
    crudo = admin_client.get(URL).text
    assert "NO-DEBE-SALIR" not in crudo
    assert "x@y.com" not in crudo
    assert "confirm_token" not in crudo and "results" not in crudo


def test_cada_tipo_exige_su_capacidad_de_lectura(admin_client, monkeypatch):
    from app.core.actor import Actor
    from app.services.capability_catalog import Capability

    _commit(_apply_all("running"), _clone("running"), _export("running"), _collation("running"))
    real_has = Actor.has
    monkeypatch.setattr(
        Actor, "has",
        lambda self, cap: cap not in (Capability.EXPORTS_READ, Capability.COLLATION_READ) and real_has(self, cap),
    )
    data = _active(admin_client)
    assert set(data["kinds_visible"]) == {"apply_all", "clone", "clone_batch"}
    kinds = {o["kind"] for o in data["operations"]}
    assert kinds == {"apply_all", "clone"}  # exportación y collation no se ven


def test_exige_sesion(client):
    assert client.get(URL).status_code in (401, 403)
