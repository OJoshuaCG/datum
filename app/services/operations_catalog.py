"""
Vocabulario cerrado de ``GET /api/v1/operations/active`` (la barra de actividad de la SPA).

``kind`` es el TIPO de operación en segundo plano y ``status`` su estado «vivo». Los dos viajan al
cliente y la SPA los mapea a un rótulo y a una ruta: si cambian aquí, el contrato de la barra cambia.
"""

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

#: ``pending`` solo cuenta donde de verdad significa «en cola»: el apply-all y los lotes nacen ya
#: encolados. En clonado, exportación y collation (job), ``pending`` es TAMBIÉN el plan recién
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

#: Tope de filas por tipo: la barra es un resumen, no un listado.
LIMIT_PER_KIND = 50
