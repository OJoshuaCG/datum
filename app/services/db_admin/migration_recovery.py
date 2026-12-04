"""
Reglas PURAS del diagnóstico de recuperación de una BD con migración fallida.

Sin sesión, sin conexión y sin reloj: todo lo que decide la pantalla de recuperación
(``GET /managed-databases/{id}/migrations/recovery``) vive acá para poder probarse sin BD y para
que cada regla tenga UN solo dueño. La composición (qué se lee y de dónde) está en
``app/controllers/migration_recovery_controller.py``.

Por qué el diagnóstico no abre conexión al motor: es lo que el operador mira justo cuando algo
salió mal, y el motor destino puede ser exactamente lo que está fallando. Todo sale de la BD del
gateway (inventario, historial, checkpoint y manifiesto). Lo que eso NO puede decir —si cada
objeto existe de verdad en el esquema real— se declara con ``verification="not_checked"`` en vez
de suponerlo.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Literal

from app.models.enums import MigrationKind, ProvisionStatus
from app.services import migration_recovery_catalog as codes
from app.services.db_admin import migration_facts, statement_verification
from app.services.db_admin.migration_integrity import version_sort_key

if TYPE_CHECKING:  # solo el tipo: importar el runner arrastraría Alembic y el motor remoto
    from app.services.db_admin.migrations import ManifestStatement

RecoveryState = Literal["quarantined_by_migration", "quarantined_other", "healthy"]
StatementKind = Literal[
    "column", "index", "table", "view", "routine", "trigger", "constraint", "data", "other"
]
StatementProgress = Literal["applied", "failed_here", "pending", "unknown"]
DatabaseState = Literal["up_to_date", "behind", "never_applied", "error"]
ActionKey = Literal[
    "reconcile",
    "edit_version",
    "clear_state",
    "skip_statement",
    "mark_failed_version",
    "apply",
    "apply_force",
]

#: Tope del SQL completo de UNA sentencia en ``statements[].sql``: una baseline puede traer
#: sentencias de decenas de KB. Con el recorte, ``sql_truncated`` lo dice y la versión completa sigue
#: en el blueprint.
STATEMENT_SQL_MAX = 8000

#: Cuántas bases del blueprint trae el diagnóstico (las primeras por relevancia). El resto se pide
#: aparte, paginado: ``MigrationRecoveryController.databases_page``.
DATABASES_IN_DIAGNOSIS = 20

#: Tope de sentencias listadas en el diagnóstico (el resto se avisa con ``statements_truncated``).
MAX_STATEMENTS_LISTED = 200

#: Tope del ``sql_preview``: una sola línea, suficiente para reconocer la sentencia sin volcar el
#: SQL entero (el SQL completo ya está en el detalle de la versión del blueprint).
SQL_PREVIEW_MAX = 240

#: Cuántos eventos del historial viajan en ``attempts``.
ATTEMPTS_LIMIT = 20

#: ``object_type`` del manifiesto (vocabulario de ``schema_diff.DiffItem``) → ``kind`` del contrato.
#: Lo que no está acá (secuencias, tipos enum, extensiones o un tipo futuro) cae en ``other``: un
#: tipo nuevo no debe romper la pantalla, solo verse genérico. ``event`` va con ``routine``
#: porque es código programado del motor, igual que un procedimiento.
_KIND_BY_OBJECT_TYPE: dict[str, StatementKind] = {
    "column": "column",
    "index": "index",
    "table": "table",
    "view": "view",
    "materialized_view": "view",
    "routine": "routine",
    "event": "routine",
    "trigger": "trigger",
    "foreign_key": "constraint",
    "unique_constraint": "constraint",
    "check_constraint": "constraint",
    "primary_key": "constraint",
}

_WHITESPACE = re.compile(r"\s+")


def statement_kind(object_type: str | None, migration_kind: str | MigrationKind) -> StatementKind:
    """
    Tipo visible de una sentencia. Única función que lo decide.

    La naturaleza de la MIGRACIÓN gana sobre el ``object_type``: una migración de datos-semilla
    (``MigrationKind.data``) es DML aunque su manifiesto nombre la tabla que toca, y mostrarla
    como ``table`` haría creer que cambia estructura.
    """
    if str(getattr(migration_kind, "value", migration_kind)) == MigrationKind.data.value:
        return "data"
    if not object_type:
        return "other"
    return _KIND_BY_OBJECT_TYPE.get(object_type.strip().lower(), "other")


def sql_preview(sql: str | None, limit: int = SQL_PREVIEW_MAX) -> str:
    """
    Ventana de UNA línea del SQL: espacios colapsados y recorte a ``limit`` caracteres.

    Se colapsa en vez de quedarse con la primera línea porque un ``CREATE TABLE x (`` partido en
    renglones no dice nada en su primera línea. El recorte termina en ``…`` dentro del tope.
    """
    flat = _WHITESPACE.sub(" ", sql or "").strip()
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1].rstrip() + "…"


def progress_state(seq: int, applied: int | None, failed: bool) -> StatementProgress:
    """
    Estado de la sentencia ``seq`` según el checkpoint.

    Sin checkpoint (``applied is None``) no se puede afirmar nada: todas ``unknown``. Con
    checkpoint, ``seq <= applied`` corrieron; la siguiente es donde murió si hubo fallo; el
    resto quedaron pendientes.
    """
    if applied is None:
        return "unknown"
    if seq <= applied:
        return "applied"
    if failed and seq == applied + 1:
        return "failed_here"
    return "pending"


def build_statements(
    manifest: Sequence[ManifestStatement],
    migration_kind: str | MigrationKind,
    *,
    applied: int | None,
    failed: bool,
) -> list[dict]:
    """Las sentencias del manifiesto en la forma del contrato (``statements[]``)."""
    return [
        {
            "seq": statement.seq,
            "kind": statement_kind(statement.object_type, migration_kind),
            "object_type": statement.object_type,
            "object_name": statement.object_name,
            "sql_preview": sql_preview(statement.up_sql),
            "progress_state": progress_state(statement.seq, applied, failed),
            "reversible": bool(statement.down_sql),
            "destructive": statement.destructive,
            "down_confirmed": statement.down_confirmed,
            "op_group": statement.op_group,
            **_sql_fields(statement.up_sql),
            "source": "manifest",
            # El diagnóstico no abre conexión al motor: la comprobación contra el esquema real se
            # pide aparte (``POST .../recovery/verify``).
            "verification": "not_checked",
        }
        for statement in manifest[:MAX_STATEMENTS_LISTED]
    ]


def _sql_fields(sql: str | None) -> dict:
    """SQL completo de la sentencia, recortado a ``STATEMENT_SQL_MAX``."""
    text = (sql or "").strip()
    if len(text) <= STATEMENT_SQL_MAX:
        return {"sql": text, "sql_truncated": False}
    return {"sql": text[:STATEMENT_SQL_MAX], "sql_truncated": True}


def build_statements_from_sql(
    statements: Sequence[str],
    migration_kind: str | MigrationKind,
    *,
    applied: int | None,
    failed: bool,
) -> list[dict]:
    """
    Las sentencias de una versión SIN manifiesto, numeradas como el checkpoint.

    ``statements`` tiene que salir de ``MigrationRunner.statement_lists`` (la fuente única que usan
    el checkpoint y la reanudación), no de un splitter propio: el ``seq`` de cada una ES el índice
    del avance guardado. Sin manifiesto no se conoce el reverso de ninguna (``reversible=False``) y
    el tipo/objeto se deduce parseando la sentencia; lo que no se reconoce queda ``other``.
    """
    out: list[dict] = []
    for seq, sql in enumerate(statements[:MAX_STATEMENTS_LISTED], start=1):
        plan = statement_verification.plan_statement(seq, sql)
        first = plan.objects[0] if plan.objects else None
        object_type = first.kind if first is not None else None
        object_name = (
            None
            if first is None
            else (first.table if first.kind == "table" else f"{first.table}.{first.name}")
        )
        out.append(
            {
                "seq": seq,
                "kind": statement_kind(object_type, migration_kind),
                "object_type": object_type,
                "object_name": object_name,
                "sql_preview": sql_preview(sql),
                "progress_state": progress_state(seq, applied, failed),
                "reversible": False,
                "destructive": migration_facts.quick_facts(sql).destructive,
                "down_confirmed": False,
                "op_group": None,
                **_sql_fields(sql),
                "source": "sql",
                "verification": "not_checked",
            }
        )
    return out


def recovery_state(status: ProvisionStatus | str, has_failed_event: bool) -> RecoveryState:
    """
    ``status=error`` es la cuarentena, pero también la escriben el clonado, el cambio de
    collation y el alta. Solo con un evento de migración fallido se puede afirmar que la causa
    fue una migración; sin él, la pantalla no debe ofrecer el flujo de recuperación de versión.
    """
    if str(getattr(status, "value", status)) != ProvisionStatus.error.value:
        return "healthy"
    return "quarantined_by_migration" if has_failed_event else "quarantined_other"


def attempt_from_event(event: dict) -> dict:
    """
    Un evento PÚBLICO del historial (``ManagedMigrationController._public_event``, ya saneado)
    en la forma de ``attempts[]``. Solo renombra y proyecta: el saneado no se repite acá.
    """
    return {
        "id": event["id"],
        "at": event["applied_at"],
        "actor_username": event["actor_username"],
        "version": event["version"],
        "version_name": event["version_name"],
        "direction": event["direction"],
        "status": event["status"],
        "applied_checksum": event["applied_checksum"],
        "error": event["error"],
        "error_code": event["error_code"],
        "request_id": event["request_id"],
        "failed_statement_index": event["failed_statement_index"],
    }


def failure_from_event(event: dict, *, total_statements: int | None) -> dict:
    """El último evento fallido (forma pública) en la forma de ``failure``."""
    return {
        "version": event["version"],
        "version_name": event["version_name"],
        "failed_at": event["applied_at"],
        "actor_username": event["actor_username"],
        "execution_ms": event["execution_ms"],
        "error": event["error"],
        "error_code": event["error_code"],
        "request_id": event["request_id"],
        "failed_statement_index": event["failed_statement_index"],
        "total_statements": total_statements,
        "applied_checksum": event["applied_checksum"],
        "engine_version": event["engine_version"],
    }


def _action(key: ActionKey, blocked_reason: str | None) -> dict:
    return {"key": key, "available": blocked_reason is None, "blocked_reason": blocked_reason}


def _reconcile_blocked_reason(progress: dict | None) -> str | None:
    """Razón por la que ``reconcile`` no está disponible, o ``None`` si lo está."""
    if progress is None:
        return codes.REASON_NO_PARTIAL_PROGRESS
    if progress["reconcilable"] or progress["reconcilable_with_force"]:
        return None
    # El plan de reconciliación ya decidió el motivo (``_reconcile_plan.reason_code``); sin
    # código explícito, lo único seguro de afirmar es que no hay manifiesto usable.
    return progress.get("reason_code") or codes.REASON_NO_MANIFEST


def compute_actions(
    *,
    quarantined: bool,
    progress: dict | None,
    has_previous_version: bool,
    engine_supported: bool = True,
) -> list[dict]:
    """
    ``actions[]`` en el orden fijo del catálogo. Las razones son CÓDIGOS (ver el catálogo).

    Las capacidades del solicitante NO entran acá: la SPA ya tiene sus guards, y mezclar "no se
    puede" con "no te dejan" haría que la guía para la IA recomendara mal.

    ``skip_statement`` y ``mark_failed_version`` dependen de comprobar el esquema REAL, que este
    cálculo no puede hacer (no abre conexión): acá solo se dice si SE PUEDEN INTENTAR (la BD está en
    cuarentena, el motor admite la comprobación y, para saltar, hay una sentencia siguiente). Cada
    acción reverifica en el servidor antes de mutar y rechaza si lo comparado no coincide, así que
    esta disponibilidad nunca es una afirmación sobre el esquema.

    ``clear_state`` (stamp a la versión anterior) no deshace nada, así que se bloquea mientras
    ``reconcile`` esté disponible, y necesita una versión anterior a la cual apuntar.
    """
    has_partial = progress is not None
    reconcile_reason = _reconcile_blocked_reason(progress)
    blocked = {
        codes.ACTION_RECONCILE: reconcile_reason,
        codes.ACTION_EDIT_VERSION: (
            codes.REASON_PARTIAL_PROGRESS_BLOCKS_EDIT if has_partial else None
        ),
        codes.ACTION_CLEAR_STATE: _clear_state_blocked_reason(
            quarantined=quarantined,
            reconcile_available=reconcile_reason is None,
            has_previous_version=has_previous_version,
        ),
        codes.ACTION_SKIP_STATEMENT: _skip_statement_blocked_reason(
            quarantined=quarantined, progress=progress, engine_supported=engine_supported
        ),
        codes.ACTION_MARK_FAILED_VERSION: _mark_failed_blocked_reason(
            quarantined=quarantined, engine_supported=engine_supported
        ),
        codes.ACTION_APPLY: codes.REASON_QUARANTINED if quarantined else None,
        # ``apply`` con force solo existe para sacar a una BD de la cuarentena: fuera de ella,
        # el ``apply`` común ya hace lo mismo sin el override.
        codes.ACTION_APPLY_FORCE: None if quarantined else codes.REASON_NOT_QUARANTINED,
    }
    return [_action(key, blocked[key]) for key in codes.ACTIONS]


def _skip_statement_blocked_reason(
    *, quarantined: bool, progress: dict | None, engine_supported: bool
) -> str | None:
    if not quarantined:
        return codes.REASON_NOT_QUARANTINED
    if not engine_supported:
        return codes.REASON_UNSUPPORTED_ENGINE
    if progress is None:
        return codes.REASON_NO_PARTIAL_PROGRESS
    # La sentencia que falló es la siguiente a las aplicadas: si es la última, no hay qué retomar.
    if progress["applied_statements"] + 1 >= progress["total_statements"]:
        return codes.REASON_LAST_STATEMENT
    return None


def _mark_failed_blocked_reason(*, quarantined: bool, engine_supported: bool) -> str | None:
    if not quarantined:
        return codes.REASON_NOT_QUARANTINED
    if not engine_supported:
        return codes.REASON_UNSUPPORTED_ENGINE
    return None


def _clear_state_blocked_reason(
    *, quarantined: bool, reconcile_available: bool, has_previous_version: bool
) -> str | None:
    """Razón por la que ``clear_state`` no está disponible, o ``None`` si lo está."""
    if not quarantined:
        return codes.REASON_NOT_QUARANTINED
    if reconcile_available:
        return codes.REASON_RECONCILE_FIRST
    if not has_previous_version:
        return codes.REASON_NO_PREVIOUS_VERSION
    return None


def database_state(
    status: ProvisionStatus | str, version: str | None, latest_version: str | None
) -> DatabaseState:
    """
    Estado de UNA BD del blueprint, solo con el inventario (sin abrir conexión).

    ``error`` gana sobre la versión: una BD en cuarentena no está "al día" aunque su puntero lo
    diga. Se compara con el orden NUMÉRICO de versiones, no el lexicográfico. Una BD por delante
    de la última versión (el blueprint perdió versiones) cuenta como al día: no le falta nada.
    """
    if str(getattr(status, "value", status)) == ProvisionStatus.error.value:
        return "error"
    if version is None:
        return "never_applied"
    if latest_version is None or version_sort_key(version) >= version_sort_key(latest_version):
        return "up_to_date"
    return "behind"


def summarize(states: Iterable[DatabaseState]) -> dict:
    """``blueprint_databases.summary``: total y conteo por estado (todas las claves, aun en 0)."""
    summary = {"total": 0, "up_to_date": 0, "behind": 0, "never_applied": 0, "error": 0}
    for state in states:
        summary["total"] += 1
        summary[state] += 1
    return summary


#: Orden de relevancia en la lista de bases: primero las que necesitan atención.
_DB_STATE_RANK = {"error": 0, "behind": 1, "never_applied": 2, "up_to_date": 3}


def filter_databases(items: Sequence[dict], *, state: str | None, query: str | None) -> list[dict]:
    """
    Filtra por estado y por texto (subcadena del nombre, sin distinguir mayúsculas) y ordena por
    relevancia: con error, atrasadas, sin aplicar y al día; dentro de cada grupo, por nombre.
    """
    needle = (query or "").strip().lower()
    rows = [
        item
        for item in items
        if (not state or item["state"] == state) and (not needle or needle in item["name"].lower())
    ]
    return sorted(rows, key=lambda i: (_DB_STATE_RANK.get(i["state"], 9), i["name"].lower()))

