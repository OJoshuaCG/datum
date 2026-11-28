"""
Reglas PURAS del diagnóstico de recuperación (``app/services/db_admin/migration_recovery.py``) y
la lectura de la versión del motor desde la conexión ya abierta (``migrations._engine_version_of``).

Sin BD ni motor: cada regla de la pantalla de recuperación tiene un solo dueño y se fija acá.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_migration_recovery``
"""

from types import SimpleNamespace

import pytest

from app.models.enums import MigrationKind, ProvisionStatus
from app.services import migration_recovery_catalog as codes
from app.services.db_admin import migration_recovery as recovery
from app.services.db_admin.migrations import (
    ManifestStatement,
    MigrationResult,
    _engine_version_of,
    _with_engine_version,
)


# --------------------------------------------------------------------------- #
# kind                                                                         #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "object_type, expected",
    [
        ("table", "table"),
        ("column", "column"),
        ("index", "index"),
        ("view", "view"),
        ("materialized_view", "view"),
        ("routine", "routine"),
        ("event", "routine"),
        ("trigger", "trigger"),
        ("foreign_key", "constraint"),
        ("unique_constraint", "constraint"),
        ("check_constraint", "constraint"),
        ("primary_key", "constraint"),
        ("sequence", "other"),
        ("enum_type", "other"),
        ("algo_futuro", "other"),
        (None, "other"),
        ("", "other"),
    ],
)
def test_kind_follows_the_manifest_object_type(object_type, expected):
    assert recovery.statement_kind(object_type, "schema") == expected


def test_a_data_migration_is_data_whatever_the_object_type():
    """El DML de datos-semilla no cambia estructura aunque el manifiesto nombre la tabla."""
    assert recovery.statement_kind("table", MigrationKind.data) == "data"
    assert recovery.statement_kind(None, "data") == "data"


# --------------------------------------------------------------------------- #
# sql_preview                                                                  #
# --------------------------------------------------------------------------- #
def test_sql_preview_is_a_single_collapsed_line():
    sql = "CREATE TABLE t (\n    id INT PRIMARY KEY,\n\tname VARCHAR(20)\n)"
    assert recovery.sql_preview(sql) == "CREATE TABLE t ( id INT PRIMARY KEY, name VARCHAR(20) )"


def test_sql_preview_is_capped_at_240_characters_with_an_ellipsis():
    preview = recovery.sql_preview("SELECT " + "x, " * 200)
    assert len(preview) == recovery.SQL_PREVIEW_MAX
    assert preview.endswith("…")
    assert "\n" not in preview


def test_sql_preview_of_nothing_is_empty():
    assert recovery.sql_preview(None) == ""
    assert recovery.sql_preview("   \n ") == ""


# --------------------------------------------------------------------------- #
# progress_state / build_statements                                            #
# --------------------------------------------------------------------------- #
def test_without_checkpoint_every_statement_is_unknown():
    assert [recovery.progress_state(seq, None, True) for seq in (1, 2, 3)] == ["unknown"] * 3


def test_with_checkpoint_and_failure_the_next_statement_is_where_it_died():
    states = [recovery.progress_state(seq, 2, True) for seq in (1, 2, 3, 4)]
    assert states == ["applied", "applied", "failed_here", "pending"]


def test_with_checkpoint_and_no_failure_nothing_is_marked_failed():
    states = [recovery.progress_state(seq, 1, False) for seq in (1, 2, 3)]
    assert states == ["applied", "pending", "pending"]


def test_build_statements_has_the_contract_shape():
    manifest = (
        ManifestStatement(
            seq=1,
            up_sql="CREATE TABLE a (id INT)",
            down_sql="DROP TABLE a",
            down_confirmed=True,
            object_type="table",
            object_name="a",
        ),
        ManifestStatement(
            seq=2,
            up_sql="ALTER TABLE a ADD b INT",
            object_type="column",
            object_name="a.b",
            destructive=False,
            op_group="g1",
        ),
    )
    out = recovery.build_statements(manifest, "schema", applied=1, failed=True)
    assert out[0] == {
        "seq": 1,
        "kind": "table",
        "object_type": "table",
        "object_name": "a",
        "sql_preview": "CREATE TABLE a (id INT)",
        "progress_state": "applied",
        "reversible": True,
        "destructive": False,
        "down_confirmed": True,
        "op_group": None,
        "sql": "CREATE TABLE a (id INT)",
        "sql_truncated": False,
        "source": "manifest",
        "verification": "not_checked",
    }
    assert out[1]["kind"] == "column"
    assert out[1]["progress_state"] == "failed_here"
    assert out[1]["reversible"] is False
    assert out[1]["op_group"] == "g1"


# --------------------------------------------------------------------------- #
# state                                                                        #
# --------------------------------------------------------------------------- #
def test_recovery_state():
    assert recovery.recovery_state(ProvisionStatus.active, True) == "healthy"
    assert recovery.recovery_state("pending", False) == "healthy"
    assert recovery.recovery_state(ProvisionStatus.error, True) == "quarantined_by_migration"
    # status=error sin evento de migración: clonado, collation o alta. No se inventa la causa.
    assert recovery.recovery_state("error", False) == "quarantined_other"


# --------------------------------------------------------------------------- #
# actions                                                                      #
# --------------------------------------------------------------------------- #
def _progress(**overrides) -> dict:
    base = {
        "version": "0001",
        "applied_statements": 2,
        "total_statements": 3,
        "manifest_available": True,
        "reconcilable": True,
        "reconcilable_with_force": False,
        "reason": None,
        "reason_code": None,
    }
    base.update(overrides)
    return base


def _by_key(actions: list[dict]) -> dict:
    return {a["key"]: (a["available"], a["blocked_reason"]) for a in actions}


def test_actions_travel_in_the_fixed_catalog_order():
    keys = [
        a["key"]
        for a in recovery.compute_actions(
            quarantined=False, progress=None, has_previous_version=True
        )
    ]
    assert tuple(keys) == codes.ACTIONS


def test_actions_of_a_healthy_database_without_progress():
    assert _by_key(
        recovery.compute_actions(quarantined=False, progress=None, has_previous_version=True)
    ) == {
        "reconcile": (False, codes.REASON_NO_PARTIAL_PROGRESS),
        "edit_version": (True, None),
        "clear_state": (False, codes.REASON_NOT_QUARANTINED),
        "skip_statement": (False, codes.REASON_NOT_QUARANTINED),
        "mark_failed_version": (False, codes.REASON_NOT_QUARANTINED),
        "apply": (True, None),
        "apply_force": (False, codes.REASON_NOT_QUARANTINED),
    }


def test_actions_of_a_quarantined_database_with_reconcilable_progress():
    assert _by_key(
        recovery.compute_actions(quarantined=True, progress=_progress(), has_previous_version=True)
    ) == {
        "reconcile": (True, None),
        "edit_version": (False, codes.REASON_PARTIAL_PROGRESS_BLOCKS_EDIT),
        # Hay una vía que SÍ deshace: limpiar el estado no deshace nada, así que se bloquea.
        "clear_state": (False, codes.REASON_RECONCILE_FIRST),
        # 2 de 3 aplicadas: la que falló es la 3.ª y última, así que no hay qué retomar.
        "skip_statement": (False, codes.REASON_LAST_STATEMENT),
        "mark_failed_version": (True, None),
        "apply": (False, codes.REASON_QUARANTINED),
        # El cierre de una reconciliación hecha a mano: retoma y reintenta la sentencia que falló.
        "apply_force": (True, None),
    }


def test_clear_state_is_the_way_out_when_reconcile_is_not_possible():
    progress = _progress(reconcilable=False, reason_code=codes.REASON_NO_MANIFEST)
    actions = _by_key(
        recovery.compute_actions(quarantined=True, progress=progress, has_previous_version=True)
    )
    assert actions["clear_state"] == (True, None)


def test_clear_state_without_partial_progress_is_available_when_quarantined():
    actions = _by_key(
        recovery.compute_actions(quarantined=True, progress=None, has_previous_version=True)
    )
    assert actions["clear_state"] == (True, None)


def test_clear_state_needs_a_previous_version_to_point_to():
    actions = _by_key(
        recovery.compute_actions(quarantined=True, progress=None, has_previous_version=False)
    )
    assert actions["clear_state"] == (False, codes.REASON_NO_PREVIOUS_VERSION)


def test_not_quarantined_wins_over_the_other_clear_state_reasons():
    actions = _by_key(
        recovery.compute_actions(
            quarantined=False, progress=_progress(), has_previous_version=False
        )
    )
    assert actions["clear_state"] == (False, codes.REASON_NOT_QUARANTINED)


def test_reconcile_with_force_is_still_available():
    progress = _progress(reconcilable=False, reconcilable_with_force=True)
    actions = _by_key(
        recovery.compute_actions(quarantined=True, progress=progress, has_previous_version=True)
    )
    assert actions["reconcile"] == (True, None)


@pytest.mark.parametrize(
    "reason_code",
    [codes.REASON_NO_MANIFEST, codes.REASON_MANIFEST_MISMATCH, codes.REASON_NO_REVERSES],
)
def test_reconcile_blocked_carries_the_plan_reason_code(reason_code):
    progress = _progress(reconcilable=False, reason_code=reason_code)
    actions = _by_key(
        recovery.compute_actions(quarantined=True, progress=progress, has_previous_version=True)
    )
    assert actions["reconcile"] == (False, reason_code)


def test_skip_statement_needs_quarantine_supported_engine_progress_and_a_next_statement():
    def reason(**kwargs):
        defaults = dict(
            quarantined=True, progress=_progress(applied_statements=1), has_previous_version=True
        )
        defaults.update(kwargs)
        return _by_key(recovery.compute_actions(**defaults))["skip_statement"]

    # 1 de 3 aplicada: la que falló es la 2.ª y todavía queda la 3.ª por retomar.
    assert reason() == (True, None)
    assert reason(quarantined=False) == (False, codes.REASON_NOT_QUARANTINED)
    assert reason(engine_supported=False) == (False, codes.REASON_UNSUPPORTED_ENGINE)
    assert reason(progress=None) == (False, codes.REASON_NO_PARTIAL_PROGRESS)
    # Si la que falló es la última, la salida es dar la versión entera por aplicada.
    assert reason(progress=_progress(applied_statements=2)) == (False, codes.REASON_LAST_STATEMENT)


def test_mark_failed_version_is_attemptable_only_in_quarantine_on_a_supported_engine():
    def reason(**kwargs):
        defaults = dict(quarantined=True, progress=None, has_previous_version=True)
        defaults.update(kwargs)
        return _by_key(recovery.compute_actions(**defaults))["mark_failed_version"]

    assert reason() == (True, None)
    assert reason(quarantined=False) == (False, codes.REASON_NOT_QUARANTINED)
    assert reason(engine_supported=False) == (False, codes.REASON_UNSUPPORTED_ENGINE)


def test_every_blocked_reason_is_in_the_closed_vocabulary():
    for quarantined in (True, False):
        for progress in (
            None,
            _progress(),
            _progress(reconcilable=False, reason_code="no_manifest"),
        ):
            for action in recovery.compute_actions(
                quarantined=quarantined, progress=progress, has_previous_version=True
            ):
                if action["blocked_reason"] is not None:
                    assert action["blocked_reason"] in codes.BLOCKED_REASONS


# --------------------------------------------------------------------------- #
# Estado de las BDs del blueprint                                              #
# --------------------------------------------------------------------------- #
def test_database_state():
    assert recovery.database_state("error", "0002", "0002") == "error"
    assert recovery.database_state("active", None, "0002") == "never_applied"
    assert recovery.database_state("active", "0002", "0002") == "up_to_date"
    assert recovery.database_state("active", "0001", "0002") == "behind"
    # Orden NUMÉRICO, no lexicográfico.
    assert recovery.database_state("active", "0009", "0010") == "behind"
    # Por delante del head (el blueprint perdió versiones): no le falta nada.
    assert recovery.database_state("active", "0003", "0002") == "up_to_date"


def test_summary_has_every_key_even_at_zero():
    assert recovery.summarize([]) == {
        "total": 0,
        "up_to_date": 0,
        "behind": 0,
        "never_applied": 0,
        "error": 0,
    }
    assert recovery.summarize(["error", "behind", "behind"]) == {
        "total": 3,
        "up_to_date": 0,
        "behind": 2,
        "never_applied": 0,
        "error": 1,
    }


# --------------------------------------------------------------------------- #
# Proyecciones del evento público                                              #
# --------------------------------------------------------------------------- #
_EVENT = {
    "id": 9,
    "managed_database_id": 1,
    "model_migration_id": 4,
    "version": "0003",
    "version_name": "agrega columnas",
    "applied_at": "2026-11-27T10:00:00",
    "status": "failed",
    "error": "(1060) Duplicate column name 'x'",
    "error_code": "engine.duplicate",
    "execution_ms": 12,
    "direction": "up",
    "applied_checksum": "abc",
    "failed_statement_index": 3,
    "engine_version": "8.0.36",
    "actor_type": "admin",
    "actor_id": 1,
    "actor_username": "admin",
    "request_id": "rid",
}


def test_attempt_projection_renames_and_keeps_the_sanitized_error():
    attempt = recovery.attempt_from_event(_EVENT)
    assert attempt["at"] == _EVENT["applied_at"]
    assert attempt["error"] == _EVENT["error"]
    assert attempt["failed_statement_index"] == 3
    assert "actor_id" not in attempt and "engine_version" not in attempt


def test_failure_projection_carries_the_total():
    failure = recovery.failure_from_event(_EVENT, total_statements=7)
    assert failure["failed_at"] == _EVENT["applied_at"]
    assert failure["total_statements"] == 7
    assert failure["engine_version"] == "8.0.36"


# --------------------------------------------------------------------------- #
# Versión del motor sin conexión extra                                         #
# --------------------------------------------------------------------------- #
def _conn(info):
    return SimpleNamespace(dialect=SimpleNamespace(server_version_info=info))


@pytest.mark.parametrize(
    "info, expected",
    [
        ((8, 0, 36), "8.0.36"),
        ((10, 11, 6, "MariaDB"), "10.11.6"),
        ((16, 2), "16.2"),
        ((), None),
        (None, None),
        (("x",), None),
    ],
)
def test_engine_version_comes_from_the_dialect_without_a_query(info, expected):
    assert _engine_version_of(_conn(info)) == expected


def test_engine_version_is_stamped_on_every_result_of_the_run():
    from datetime import datetime

    result = MigrationResult(
        migration_id=1,
        version="0001",
        status="applied",
        error=None,
        execution_ms=1,
        applied_at=datetime(2026, 11, 27),
    )
    stamped = _with_engine_version([result, result], _conn((8, 4, 2)))
    assert [r.engine_version for r in stamped] == ["8.4.2", "8.4.2"]
    # Sin versión legible no se toca nada.
    assert _with_engine_version([result], _conn(None))[0].engine_version is None


# --------------------------------------------------------------------------- #
# Sentencias SIN manifiesto: numeradas como el checkpoint                       #
# --------------------------------------------------------------------------- #
_HAND_WRITTEN = [
    "CREATE TABLE IF NOT EXISTS t1 (id INT PRIMARY KEY)",
    "ALTER TABLE t1 ADD COLUMN tenant_id INT NOT NULL DEFAULT 1",
    "DROP TABLE legacy",
    "SET @x = 1",
]


def test_statements_without_manifest_are_numbered_and_carry_their_full_sql():
    out = recovery.build_statements_from_sql(_HAND_WRITTEN, "schema", applied=1, failed=True)
    assert [s["seq"] for s in out] == [1, 2, 3, 4]
    assert [s["progress_state"] for s in out] == ["applied", "failed_here", "pending", "pending"]
    assert all(s["source"] == "sql" for s in out)
    assert out[1]["sql"] == _HAND_WRITTEN[1]
    # El tipo y el objeto se deducen parseando la sentencia; lo que no se reconoce es «other».
    assert (out[0]["kind"], out[0]["object_name"]) == ("table", "t1")
    assert (out[1]["kind"], out[1]["object_name"]) == ("column", "t1.tenant_id")
    assert out[3]["kind"] == "other" and out[3]["object_name"] is None
    # Sin manifiesto no se conoce ningún reverso, y se dice en vez de inventarlo.
    assert all(s["reversible"] is False and s["down_confirmed"] is False for s in out)
    assert [s["destructive"] for s in out] == [False, False, True, False]


def test_statements_without_checkpoint_are_unknown():
    out = recovery.build_statements_from_sql(_HAND_WRITTEN[:2], "schema", applied=None, failed=False)
    assert {s["progress_state"] for s in out} == {"unknown"}


def test_a_data_migration_is_never_shown_as_structure():
    out = recovery.build_statements_from_sql(_HAND_WRITTEN[:2], "data", applied=0, failed=True)
    assert {s["kind"] for s in out} == {"data"}


def test_very_long_sql_is_cut_and_says_so():
    huge = "INSERT INTO t VALUES (" + "1," * 10000 + "1)"
    [one] = recovery.build_statements_from_sql([huge], "schema", applied=0, failed=True)
    assert len(one["sql"]) == recovery.STATEMENT_SQL_MAX and one["sql_truncated"] is True


def test_at_most_the_cap_is_listed():
    many = ["SELECT 1"] * (recovery.MAX_STATEMENTS_LISTED + 30)
    assert len(recovery.build_statements_from_sql(many, "schema", applied=0, failed=False)) == (
        recovery.MAX_STATEMENTS_LISTED
    )


# --------------------------------------------------------------------------- #
# Lista de bases: filtro, búsqueda y orden de relevancia                       #
# --------------------------------------------------------------------------- #
def _db(name, state):
    return {"name": name, "state": state}


def test_databases_are_sorted_by_relevance_then_name():
    items = [_db("c", "up_to_date"), _db("b", "behind"), _db("z", "error"), _db("a", "behind")]
    assert [i["name"] for i in recovery.filter_databases(items, state=None, query=None)] == [
        "z", "a", "b", "c",
    ]


def test_databases_filter_by_state_and_by_text_case_insensitively():
    items = [_db("Cirox_012", "error"), _db("cirox_013", "behind"), _db("otra", "behind")]
    assert [i["name"] for i in recovery.filter_databases(items, state="behind", query=None)] == [
        "cirox_013", "otra",
    ]
    assert [i["name"] for i in recovery.filter_databases(items, state=None, query="CIROX")] == [
        "Cirox_012", "cirox_013",
    ]
    assert recovery.filter_databases(items, state="up_to_date", query=None) == []

