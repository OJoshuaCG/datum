"""
Operaciones en segundo plano en curso, de todos los tipos, para la barra de actividad de la SPA.

Una consulta por tabla, solo estados vivos y con tope: es un resumen que la SPA consulta con
frecuencia, no un listado. Reglas de diseño (el porqué completo en
``docs/development/decisiones-e-incidentes.md``):

- **Solo ESTADO.** Se proyectan columnas a mano: ``results`` del apply-all, ``progress``/``error`` y
  los tokens de confirmación pueden ser enormes o sensibles y no tienen nada que hacer en una barra.
- **Cada tipo exige su capacidad de LECTURA** (la misma que su listado o detalle), y el endpoint
  devuelve solo los tipos que la persona puede ver. No amplía lo que cada pantalla ya expone.
- **Los jobs hijos de un lote de clonado no se listan aparte**: el lote es el agrupador y ya cuenta
  su avance. Listar ambos duplicaría la operación en la barra.
- **``pending`` solo donde significa «en cola»** (ver ``operations_catalog``).
- **Lo abandonado no se lista** (sin avance > ``ABANDONED_AFTER`` y sin worker vivo), corra o no el
  reaper: ver ``app/services/abandoned_operations.py``.
"""

from datetime import UTC, datetime, timedelta

from app.core.actor import Actor
from app.core.database import Database
from app.models.clone_batch import CloneBatch, CloneBatchItem
from app.models.clone_job import CloneJob
from app.models.collation_conversion_job import CollationConversionJob
from app.models.database_model import DatabaseModel
from app.models.export_job import ExportJob
from app.models.migration_apply_job import MigrationApplyJob
from app.services import operations_catalog as catalog
from app.services.abandoned_operations import not_abandoned_clause
from app.services.capability_catalog import Capability

#: Capacidad de lectura que ya exige el listado o el detalle de cada tipo.
READ_CAPABILITY = {
    catalog.KIND_APPLY_ALL: Capability.BLUEPRINTS_READ,
    catalog.KIND_CLONE: Capability.CLONES_READ,
    catalog.KIND_CLONE_BATCH: Capability.CLONES_READ,
    catalog.KIND_EXPORT: Capability.EXPORTS_READ,
    catalog.KIND_COLLATION: Capability.COLLATION_READ,
}

#: Estados terminales de un job de clonado, para contar cuántos hijos de un lote ya acabaron.
_CLONE_JOB_TERMINAL = ("succeeded", "failed", "interrupted", "canceled")


def _now() -> datetime:
    """Ahora, naive y en UTC: así se guardan las columnas de fecha del gateway."""
    return datetime.now(UTC).replace(tzinfo=None)


class OperationsController:
    def __init__(self):
        self.db = Database()

    def visible_kinds(self, actor: Actor) -> list[str]:
        return [kind for kind in catalog.KINDS if actor.has(READ_CAPABILITY[kind])]

    def active(self, actor: Actor) -> dict:
        """Las operaciones vivas de los tipos que ``actor`` puede ver, más recientes primero."""
        kinds = self.visible_kinds(actor)
        session = self.db.get_declarative_base_session()
        try:
            rows: list[dict] = []
            now = _now()
            if catalog.KIND_APPLY_ALL in kinds:
                rows += self._apply_all(session, now)
            if catalog.KIND_CLONE_BATCH in kinds:
                batch_rows, owned_jobs = self._clone_batches(session, now)
                rows += batch_rows
            else:
                owned_jobs = set()
            if catalog.KIND_CLONE in kinds:
                rows += self._clones(session, now, exclude=owned_jobs)
            if catalog.KIND_EXPORT in kinds:
                rows += self._exports(session, now)
            if catalog.KIND_COLLATION in kinds:
                rows += self._collations(session, now)
        finally:
            session.close()
        rows.sort(key=lambda r: r["last_progress_at"], reverse=True)
        return {"operations": rows, "kinds_visible": kinds}

    # ------------------------------------------------------------------ #
    # Un lector por tipo                                                   #
    # ------------------------------------------------------------------ #
    @staticmethod
    def _base(kind: str, row, now: datetime) -> dict:
        """Campos comunes. ``row`` es una fila proyectada con ``id``, ``status`` y ``updated_at``."""
        return {
            "kind": kind,
            "id": row.id,
            "status": row.status,
            "phase": None,
            "done": None,
            "total": None,
            "failed": None,
            "started_at": getattr(row, "started_at", None),
            "last_progress_at": row.updated_at,
            "stalled": (now - row.updated_at) > timedelta(seconds=catalog.STALE_AFTER_SECONDS),
            "cancel_requested": bool(getattr(row, "cancel_requested", False)),
            "created_by_username": getattr(row, "created_by_username", None),
        }

    @staticmethod
    def _exclude_abandoned(query, kind: str, session, now: datetime):
        """
        Quita lo abandonado (sin avance > umbral y sin worker vivo) AUNQUE el reaper no haya
        corrido todavía: el endpoint no puede depender de que una tarea periódica esté al día.
        """
        clause = not_abandoned_clause(kind, session, now)
        if clause is None:
            return query
        return query.filter(clause)

    def _apply_all(self, session, now: datetime) -> list[dict]:
        query = (
            session.query(
                MigrationApplyJob.id,
                MigrationApplyJob.status,
                MigrationApplyJob.updated_at,
                MigrationApplyJob.started_at,
                MigrationApplyJob.model_id,
                MigrationApplyJob.planned,
                MigrationApplyJob.processed,
                MigrationApplyJob.failed,
                MigrationApplyJob.target_version,
                MigrationApplyJob.created_by_username,
                DatabaseModel.name.label("model_name"),
            )
            .outerjoin(DatabaseModel, DatabaseModel.id == MigrationApplyJob.model_id)
            .filter(MigrationApplyJob.status.in_(catalog.ACTIVE_STATUSES_BY_KIND[catalog.KIND_APPLY_ALL]))
        )
        query = self._exclude_abandoned(query, catalog.KIND_APPLY_ALL, session, now)
        rows = query.order_by(MigrationApplyJob.updated_at.desc()).limit(catalog.LIMIT_PER_KIND).all()
        return [
            {
                **self._base(catalog.KIND_APPLY_ALL, r, now),
                "done": r.processed,
                "total": r.planned,
                "failed": r.failed,
                "model_id": r.model_id,
                "model_name": r.model_name,
                "target_version": r.target_version,
            }
            for r in rows
        ]

    def _clone_batches(self, session, now: datetime) -> tuple[list[dict], set[int]]:
        """Lotes vivos y los ids de los jobs hijos (que no se listan aparte)."""
        batches_query = (
            session.query(
                CloneBatch.id,
                CloneBatch.status,
                CloneBatch.updated_at,
                CloneBatch.started_at,
                CloneBatch.total,
                CloneBatch.cancel_requested,
                CloneBatch.created_by_username,
                CloneBatch.source_server_id,
                CloneBatch.target_server_id,
            )
            .filter(CloneBatch.status.in_(catalog.ACTIVE_STATUSES_BY_KIND[catalog.KIND_CLONE_BATCH]))
        )
        batches_query = self._exclude_abandoned(batches_query, catalog.KIND_CLONE_BATCH, session, now)
        batches = batches_query.order_by(CloneBatch.updated_at.desc()).limit(catalog.LIMIT_PER_KIND).all()
        if not batches:
            return [], set()
        batch_ids = [b.id for b in batches]
        # Una sola consulta para todos los lotes: cuántos hijos ya terminaron, y cuáles son.
        children = (
            session.query(CloneBatchItem.batch_id, CloneBatchItem.clone_job_id, CloneJob.status)
            .join(CloneJob, CloneJob.id == CloneBatchItem.clone_job_id)
            .filter(CloneBatchItem.batch_id.in_(batch_ids))
            .all()
        )
        done: dict[int, int] = {}
        for child in children:
            if child.status in _CLONE_JOB_TERMINAL:
                done[child.batch_id] = done.get(child.batch_id, 0) + 1
        owned = {c.clone_job_id for c in children}
        return (
            [
                {
                    **self._base(catalog.KIND_CLONE_BATCH, b, now),
                    "done": done.get(b.id, 0),
                    "total": b.total,
                    "source_server_id": b.source_server_id,
                    "target_server_id": b.target_server_id,
                }
                for b in batches
            ],
            owned,
        )

    def _clones(self, session, now: datetime, *, exclude: set[int]) -> list[dict]:
        query = session.query(
            CloneJob.id,
            CloneJob.status,
            CloneJob.updated_at,
            CloneJob.started_at,
            CloneJob.phase,
            CloneJob.cancel_requested,
            CloneJob.source_server_id,
            CloneJob.source_database_name,
            CloneJob.target_server_id,
            CloneJob.target_database_name,
        ).filter(CloneJob.status.in_(catalog.ACTIVE_STATUSES_BY_KIND[catalog.KIND_CLONE]))
        query = self._exclude_abandoned(query, catalog.KIND_CLONE, session, now)
        if exclude:
            query = query.filter(CloneJob.id.notin_(exclude))
        rows = query.order_by(CloneJob.updated_at.desc()).limit(catalog.LIMIT_PER_KIND).all()
        return [
            {
                **self._base(catalog.KIND_CLONE, r, now),
                "phase": r.phase,
                "source_server_id": r.source_server_id,
                "source_database_name": r.source_database_name,
                "target_server_id": r.target_server_id,
                "target_database_name": r.target_database_name,
            }
            for r in rows
        ]

    def _exports(self, session, now: datetime) -> list[dict]:
        query = (
            session.query(
                ExportJob.id,
                ExportJob.status,
                ExportJob.updated_at,
                ExportJob.started_at,
                ExportJob.phase,
                ExportJob.cancel_requested,
                ExportJob.server_id,
                ExportJob.database_name,
            )
            .filter(ExportJob.status.in_(catalog.ACTIVE_STATUSES_BY_KIND[catalog.KIND_EXPORT]))
        )
        query = self._exclude_abandoned(query, catalog.KIND_EXPORT, session, now)
        rows = query.order_by(ExportJob.updated_at.desc()).limit(catalog.LIMIT_PER_KIND).all()
        return [
            {
                **self._base(catalog.KIND_EXPORT, r, now),
                "phase": r.phase,
                "server_id": r.server_id,
                "database_name": r.database_name,
            }
            for r in rows
        ]

    def _collations(self, session, now: datetime) -> list[dict]:
        query = (
            session.query(
                CollationConversionJob.id,
                CollationConversionJob.status,
                CollationConversionJob.updated_at,
                CollationConversionJob.started_at,
                CollationConversionJob.phase,
                CollationConversionJob.cancel_requested,
                CollationConversionJob.server_id,
                CollationConversionJob.database_name,
                CollationConversionJob.batch_id,
            )
            .filter(
                CollationConversionJob.status.in_(
                    catalog.ACTIVE_STATUSES_BY_KIND[catalog.KIND_COLLATION]
                )
            )
        )
        query = self._exclude_abandoned(query, catalog.KIND_COLLATION, session, now)
        rows = (
            query.order_by(CollationConversionJob.updated_at.desc()).limit(catalog.LIMIT_PER_KIND).all()
        )
        return [
            {
                **self._base(catalog.KIND_COLLATION, r, now),
                "phase": r.phase,
                "server_id": r.server_id,
                "database_name": r.database_name,
                "batch_id": r.batch_id,
            }
            for r in rows
        ]


__all__ = ["OperationsController", "READ_CAPABILITY"]
