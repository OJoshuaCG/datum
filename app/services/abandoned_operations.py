"""
Operaciones en segundo plano ABANDONADAS y el «reaper» que las cierra.

POR QUÉ EXISTE
--------------
Los workers del gateway son hilos in-process, NO colas durables. Si el proceso muere, la fila
queda ``pending``/``running`` sin nadie detrás. El barrido de arranque de cada runner cierra los
``running`` al reiniciar, pero (a) no corre mientras el proceso vive y (b) no mira ``pending``
salvo en el apply-all. El resultado visible: ``GET /operations/active`` listaba lotes «en cola»
de hace 90 días.

QUÉ SIGNIFICA «ABANDONADA»
--------------------------
Una fila ``pending``/``running`` cuyo latido (``updated_at``, el mismo que usa ``stalled``) tiene
más de ``ABANDONED_AFTER`` y que NO tiene un worker vivo en ESTE proceso. Estricto: una fila con
exactamente el umbral de antigüedad todavía NO está abandonada.

QUÉ NO SE TOCA (cada punto es una decisión, no un descuido)
-----------------------------------------------------------
- **Un id con worker vivo en este proceso** (``runner.live_ids()``), aunque su latido sea viejo:
  una fase larga sin escribir a la BD no es abandono.
- **Un clon hijo de un lote vivo**: el lote lo corre dentro de su propio hilo, no por
  ``clone_runner``; se cuenta como vivo mientras su lote lo esté.
- **Un lote con algún hijo con latido reciente**: otro proceso (otro pod) puede estar corriéndolo
  y este no lo ve en su registro en memoria.
- **Un plan de lote de clonado ``pending`` vigente** (``expires_at`` futuro): es un PLAN que el
  operador aún puede confirmar, no una cola. Solo se cierra cuando vence.
- **``pending`` de clonado, exportación y collation (job)**: también son planes confirmables; el
  reaper solo cierra su ``running``. Los planes vencidos ya los cubre su propio TTL.

NINGÚN TIPO SE REANUDA (investigado, ver decisiones-e-incidentes)
------------------------------------------------------------------
El plan del apply-all vive en memoria del proceso que murió; el lote de clonado y la conversión de
collation exigen una confirmación humana sobre un conjunto de bases cuyo fingerprint pudo cambiar;
el clon y la exportación dependen de un snapshot del origen. Reanudar automáticamente sería el
default equivocado sobre bases de terceros, así que se CIERRA como ``interrupted`` y relanzar es
decisión del operador (replanificar, o «reintentar fallidas» en el lote).

CONCURRENCIA
------------
Cada fila se cierra con un ``UPDATE ... WHERE id=:id AND <misma condición de abandono>`` (compare
and set): si entre el SELECT y el UPDATE el job avanzó (latido nuevo) o terminó, el UPDATE
afecta 0 filas y no se pisa nada. Idempotente: lo ya cerrado no vuelve a cumplir la condición.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, exists, not_, or_
from sqlalchemy.orm import Session

from app.core.database import Database
from app.core.logger import get_logger
from app.models.clone_batch import (
    CLONE_BATCH_ITEM_PENDING,
    CLONE_BATCH_ITEM_SKIPPED,
    CloneBatch,
    CloneBatchItem,
)
from app.models.clone_job import CloneJob
from app.models.collation_conversion_job import CollationConversionJob
from app.models.export_job import ExportJob
from app.models.migration_apply_job import MigrationApplyJob
from app.services import (
    clone_batch_runner,
    clone_runner,
    collation_conversion_runner,
    export_runner,
    migration_apply_job_runner,
)
from app.services import operations_catalog as catalog

logger = get_logger(__name__)


def _utcnow() -> datetime:
    """Ahora, naive y en UTC: así se guardan las columnas de fecha del gateway."""
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class _KindSpec:
    kind: str
    model: type
    #: Estados que el reaper cierra apenas el latido supera el umbral.
    reapable_statuses: tuple[str, ...]
    #: Estados que solo se cierran si además el plan venció (``expires_at <= ahora``).
    reapable_when_expired_statuses: tuple[str, ...]
    live_ids: Callable[[], frozenset[int]]


#: ORDEN SIGNIFICATIVO: ``clone_batch`` va antes que ``clone`` (ver ``reap_abandoned``).
_SPECS: tuple[_KindSpec, ...] = (
    _KindSpec(
        kind=catalog.KIND_APPLY_ALL,
        model=MigrationApplyJob,
        # pending incluido: el plan vivía en memoria, así que un pending viejo ya no arranca.
        reapable_statuses=(catalog.STATUS_PENDING, catalog.STATUS_RUNNING),
        reapable_when_expired_statuses=(),
        live_ids=migration_apply_job_runner.live_ids,
    ),
    _KindSpec(
        kind=catalog.KIND_CLONE_BATCH,
        model=CloneBatch,
        reapable_statuses=(catalog.STATUS_RUNNING,),
        reapable_when_expired_statuses=(catalog.STATUS_PENDING,),
        live_ids=clone_batch_runner.live_ids,
    ),
    _KindSpec(
        kind=catalog.KIND_CLONE,
        model=CloneJob,
        reapable_statuses=(catalog.STATUS_RUNNING,),
        reapable_when_expired_statuses=(),
        live_ids=clone_runner.live_ids,
    ),
    _KindSpec(
        kind=catalog.KIND_EXPORT,
        model=ExportJob,
        reapable_statuses=(catalog.STATUS_RUNNING,),
        reapable_when_expired_statuses=(),
        live_ids=export_runner.live_ids,
    ),
    _KindSpec(
        kind=catalog.KIND_COLLATION,
        model=CollationConversionJob,
        reapable_statuses=(catalog.STATUS_RUNNING,),
        reapable_when_expired_statuses=(),
        live_ids=collation_conversion_runner.live_ids,
    ),
)


def abandoned_cutoff(now: datetime) -> datetime | None:
    """Latido anterior a este instante = abandonada. ``None`` si el reaper está desactivado."""
    if catalog.ABANDONED_AFTER is None:
        return None
    return now - catalog.ABANDONED_AFTER


def _spec_for(kind: str) -> _KindSpec:
    for spec in _SPECS:
        if spec.kind == kind:
            return spec
    raise KeyError(kind)


def _heartbeat_is_stale_clause(spec: _KindSpec, cutoff: datetime):
    """Latido estrictamente anterior al corte (igual al corte NO es abandonada)."""
    clause = spec.model.updated_at < cutoff
    if spec.kind == catalog.KIND_CLONE_BATCH:
        # Un hijo con latido reciente delata un lote que corre en OTRO proceso.
        recent_child = exists().where(
            and_(
                CloneBatchItem.batch_id == CloneBatch.id,
                CloneBatchItem.clone_job_id == CloneJob.id,
                CloneJob.updated_at >= cutoff,
            )
        )
        clause = and_(clause, not_(recent_child))
    return clause


def _reapable_clause(spec: _KindSpec, now: datetime, cutoff: datetime):
    status_rules = [spec.model.status.in_(spec.reapable_statuses)]
    if spec.reapable_when_expired_statuses:
        status_rules.append(
            and_(
                spec.model.status.in_(spec.reapable_when_expired_statuses),
                spec.model.expires_at <= now,
            )
        )
    return and_(_heartbeat_is_stale_clause(spec, cutoff), or_(*status_rules))


def live_clone_job_ids(session: Session) -> set[int]:
    """Clones con hilo detrás: el suyo en ``clone_runner`` o el de un lote vivo que los corre."""
    live_ids: set[int] = set(clone_runner.live_ids())
    live_batch_ids = clone_batch_runner.live_ids()
    if live_batch_ids:
        child_rows = (
            session.query(CloneBatchItem.clone_job_id)
            .filter(
                CloneBatchItem.batch_id.in_(live_batch_ids),
                CloneBatchItem.clone_job_id.isnot(None),
            )
            .all()
        )
        live_ids.update(job_id for (job_id,) in child_rows)
    return live_ids


def _live_ids_for(spec: _KindSpec, session: Session) -> set[int]:
    if spec.kind == catalog.KIND_CLONE:
        return live_clone_job_ids(session)
    return set(spec.live_ids())


def not_abandoned_clause(kind: str, session: Session, now: datetime):
    """
    Condición para ``GET /operations/active``: deja pasar lo que NO está abandonado (o tiene
    worker vivo). ``None`` si el umbral está desactivado (no hay nada que excluir).
    """
    cutoff = abandoned_cutoff(now)
    if cutoff is None:
        return None
    spec = _spec_for(kind)
    is_abandoned = _heartbeat_is_stale_clause(spec, cutoff)
    live_ids = _live_ids_for(spec, session)
    if live_ids:
        return or_(spec.model.id.in_(live_ids), not_(is_abandoned))
    return not_(is_abandoned)


def find_abandoned(session: Session, now: datetime | None = None) -> dict[str, list[int]]:
    """
    SOLO LECTURA: ids que el reaper cerraría ahora, por tipo. Es lo que usa el script ``--dry-run``.

    Desde un script aparte ``live_ids`` está vacío (los workers viven en el proceso del gateway):
    el resultado es un SUPERCONJUNTO de lo que cerraría el gateway en marcha.
    """
    now = now or _utcnow()
    cutoff = abandoned_cutoff(now)
    found: dict[str, list[int]] = {spec.kind: [] for spec in _SPECS}
    if cutoff is None:
        return found
    for spec in _SPECS:
        live_ids = _live_ids_for(spec, session)
        rows = (
            session.query(spec.model.id)
            .filter(_reapable_clause(spec, now, cutoff))
            .order_by(spec.model.id)
            .all()
        )
        found[spec.kind] = [row_id for (row_id,) in rows if row_id not in live_ids]
    return found


def _reap_one(session: Session, spec: _KindSpec, row_id: int, now: datetime, cutoff: datetime) -> bool:
    """Cierra UNA fila con compare-and-set. ``True`` si esta llamada ganó la carrera."""
    message = catalog.ABANDONED_ERROR_MESSAGE.format(hours=catalog.ABANDONED_AFTER_HOURS)
    closed_rows = (
        session.query(spec.model)
        .filter(spec.model.id == row_id, _reapable_clause(spec, now, cutoff))
        .update(
            {
                spec.model.status: catalog.STATUS_INTERRUPTED,
                spec.model.error: message,
                spec.model.finished_at: now,
            },
            synchronize_session=False,
        )
    )
    if closed_rows == 0:
        session.rollback()
        return False
    if spec.kind == catalog.KIND_CLONE_BATCH:
        # Mismo cierre que el barrido de arranque: las filas que nunca arrancaron quedan skipped.
        session.query(CloneBatchItem).filter(
            CloneBatchItem.batch_id == row_id,
            CloneBatchItem.outcome == CLONE_BATCH_ITEM_PENDING,
        ).update(
            {CloneBatchItem.outcome: CLONE_BATCH_ITEM_SKIPPED, CloneBatchItem.finished_at: now},
            synchronize_session=False,
        )
    session.commit()
    return True


def reap_abandoned(now: datetime | None = None) -> dict[str, list[int]]:
    """
    Marca ``interrupted`` las operaciones abandonadas y devuelve los ids cerrados por tipo.

    Una transacción por fila: una que falle no deshace las demás. Loguea cuántas y cuáles
    (solo ids internos, nada personal). Lotes antes que sus clones hijos (ver el comentario del bucle).
    """
    now = now or _utcnow()
    cutoff = abandoned_cutoff(now)
    reaped: dict[str, list[int]] = {spec.kind: [] for spec in _SPECS}
    if cutoff is None:
        return reaped
    session = Database().get_declarative_base_session()
    try:
        candidates = find_abandoned(session, now)
        # El orden de ``_SPECS`` importa: lotes ANTES que clones. Cerrar un clon hijo bumpea su
        # ``updated_at`` (``onupdate``) y el lote, al ver un hijo «reciente», creería que corre en
        # otro proceso y no se cerraría en la misma pasada.
        for spec in _SPECS:
            for row_id in candidates[spec.kind]:
                if _reap_one(session, spec, row_id, now, cutoff):
                    reaped[spec.kind].append(row_id)
    finally:
        session.close()
    for kind, ids in reaped.items():
        if ids:
            logger.warning(
                "Operaciones abandonadas cerradas (%s, sin avance > %s h): %d -> %s",
                kind,
                catalog.ABANDONED_AFTER_HOURS,
                len(ids),
                ids,
            )
    return reaped


def reap_abandoned_count() -> int:
    """Variante para el ``lifespan``: cuántas cerró. Nunca propaga (un fallo no tumba nada)."""
    try:
        return sum(len(ids) for ids in reap_abandoned().values())
    except Exception:  # noqa: BLE001 — el arranque y la tarea periódica no pueden romperse
        logger.warning("No se pudo correr el reaper de operaciones abandonadas", exc_info=True)
        return 0


__all__ = [
    "abandoned_cutoff",
    "find_abandoned",
    "live_clone_job_ids",
    "not_abandoned_clause",
    "reap_abandoned",
    "reap_abandoned_count",
]
