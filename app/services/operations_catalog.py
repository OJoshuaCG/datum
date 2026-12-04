"""
Vocabulario cerrado de ``GET /api/v1/operations/active`` (la barra de actividad de la SPA).

``kind`` es el TIPO de operación en segundo plano y ``status`` su estado «vivo». Los dos viajan al
cliente y la SPA los mapea a un rótulo y a una ruta: si cambian aquí, el contrato de la barra cambia.
"""

from datetime import timedelta

from app.core.environments import OPERATIONS_ABANDONED_AFTER_HOURS as ABANDONED_AFTER_HOURS

# --------------------------------------------------------------------------- #
# Tipos                                                                         #
# --------------------------------------------------------------------------- #
#: Apply-all de un blueprint corrido en background (``MigrationApplyJob``).
KIND_APPLY_ALL = "apply_all"
#: Clonado de una BD (``CloneJob``).
KIND_CLONE = "clone"
#: Lote de clonados (``CloneBatch``): agrupa los jobs hijos, que NO se listan por separado.
KIND_CLONE_BATCH = "clone_batch"
#: Exportación de una BD (``ExportJob``).
KIND_EXPORT = "export"
#: Conversión de collation de una BD (``CollationConversionJob``).
KIND_COLLATION = "collation"

KINDS = (KIND_APPLY_ALL, KIND_CLONE, KIND_CLONE_BATCH, KIND_EXPORT, KIND_COLLATION)

# --------------------------------------------------------------------------- #
# Estados                                                                       #
# --------------------------------------------------------------------------- #
STATUS_PENDING = "pending"
STATUS_RUNNING = "running"

#: ``pending`` solo cuenta donde de verdad significa «en cola»: el apply-all nace ya encolado. (Un lote
#: de clonado ``pending`` es en realidad un PLAN con vencimiento —``execute`` lo pasa a ``running``
#: ANTES de encolar—, pero se sigue listando mientras no pase el umbral de abandono; ver
#: ``ABANDONED_AFTER``.) En clonado, exportación y collation (job), ``pending`` es TAMBIÉN el plan recién
#: creado y sin ejecutar —no hay columna que los distinga—, así que contarlo llenaría la barra de
#: planes abandonados para siempre: ahí solo cuenta ``running``.
ACTIVE_STATUSES_BY_KIND = {
    KIND_APPLY_ALL: (STATUS_PENDING, STATUS_RUNNING),
    KIND_CLONE_BATCH: (STATUS_PENDING, STATUS_RUNNING),
    KIND_CLONE: (STATUS_RUNNING,),
    KIND_EXPORT: (STATUS_RUNNING,),
    KIND_COLLATION: (STATUS_RUNNING,),
}

#: Sin cambios en ``updated_at`` durante este tiempo, la operación se marca ``stalled``. Es solo un
#: aviso: no cierra nada ni cambia estados. Un job huérfano dentro de un proceso vivo (hilo muerto)
#: no tiene otra forma de delatarse en caliente: el barrido de huérfanos solo corre al arrancar.
STALE_AFTER_SECONDS = 10 * 60

#: Sin avance durante este tiempo, una operación ``pending``/``running`` se considera ABANDONADA: el
#: reaper (``app/services/abandoned_operations.py``) la marca ``interrupted`` y el endpoint la omite.
#: Se mide contra ``updated_at``, el mismo latido que usa ``STALE_AFTER_SECONDS`` (que solo avisa).
#: ``None`` = desactivado (``OPERATIONS_ABANDONED_AFTER_HOURS`` <= 0).
ABANDONED_AFTER: timedelta | None = (
    timedelta(hours=ABANDONED_AFTER_HOURS) if ABANDONED_AFTER_HOURS > 0 else None
)

#: Estado terminal con el que el reaper cierra una operación abandonada. Es el mismo ``interrupted``
#: que ya usa el barrido de arranque en los cinco tipos: el cliente no aprende un estado nuevo.
STATUS_INTERRUPTED = "interrupted"

#: Motivo guardado en ``error`` de la fila. Lleva «abandonada» a propósito: es lo que distingue este
#: cierre del «el proceso se reinició» del barrido de arranque.
ABANDONED_ERROR_MESSAGE = (
    "Operación abandonada: sin avance durante más de {hours} h. La cerró el reaper de operaciones "
    "abandonadas; revisá los pasos ya aplicados antes de crear un plan nuevo."
)

#: Tope de filas por tipo: la barra es un resumen, no un listado.
LIMIT_PER_KIND = 50
