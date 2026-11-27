"""
Vocabulario cerrado de la recuperación de una BD gestionada tras una migración fallida.

Estos códigos viajan en ``public_context["code"]``, **nunca** en ``context``: ``context`` solo
se expone en ``development`` (ver ``HandlerExceptions``), así que en producción el operador
recibiría el error sin poder clasificarlo ni elegir la salida.

Las razones de ``actions[].blocked_reason`` de ``GET .../migrations/recovery`` también viven acá
y son CÓDIGOS, no prosa: la SPA tiene una sola guía de acciones (etiqueta del botón, riesgo,
explicación de cada razón) que alimenta a la vez la pantalla y el texto para una IA. Si el
servidor mandara prosa, habría dos redacciones de la misma regla que divergen en silencio.
"""

# --------------------------------------------------------------------------- #
# Códigos de error                                                             #
# --------------------------------------------------------------------------- #

#: Se intentó aplicar sobre una BD en cuarentena (``ProvisionStatus.error``) sin ``force``. El
#: ``public_context`` trae ``last_failure`` (versión, error saneado y ``request_id`` del último
#: evento fallido) para que el cliente lleve al operador a la recuperación sin otra consulta.
#: Ojo: ``status=error`` también lo escriben el clonado, el cambio de collation y el alta, así
#: que ``last_failure`` puede ser ``None``: la causa no siempre es una migración.
CODE_DATABASE_QUARANTINED = "migration.database_quarantined"

#: Se pidió el diagnóstico de recuperación de una BD sin blueprint (``model_id`` nulo): no hay
#: migraciones, ni manifiesto, ni versión que recuperar. 409 y no 422 porque el request es
#: válido; lo que impide responderlo es el ESTADO del recurso.
CODE_RECOVERY_NO_BLUEPRINT = "migration.recovery_no_blueprint"

ERROR_CODES = frozenset({CODE_DATABASE_QUARANTINED, CODE_RECOVERY_NO_BLUEPRINT})

# --------------------------------------------------------------------------- #
# Acciones de la pantalla de recuperación (``actions[].key``)                  #
# --------------------------------------------------------------------------- #
#: Deshacer lo aplicado según el checkpoint (``POST .../reconcile-partial``).
ACTION_RECONCILE = "reconcile"
#: Corregir el SQL de la versión que falló (``PATCH`` de la versión del blueprint).
ACTION_EDIT_VERSION = "edit_version"
#: Stamp a la versión ANTERIOR con force: borra avance y cuarentena, no deshace nada.
ACTION_CLEAR_STATE = "clear_state"
#: Stamp a la versión que FALLÓ: salta sentencias sin ejecutarlas. Deshabilitada en esta fase.
ACTION_MARK_FAILED_VERSION = "mark_failed_version"
#: Aplicar las pendientes (``POST .../migrations/apply``).
ACTION_APPLY = "apply"

#: Orden fijo en el que viajan las acciones: la SPA las pinta en este orden.
ACTIONS = (
    ACTION_RECONCILE,
    ACTION_EDIT_VERSION,
    ACTION_CLEAR_STATE,
    ACTION_MARK_FAILED_VERSION,
    ACTION_APPLY,
)

# --------------------------------------------------------------------------- #
# Razones de bloqueo (``actions[].blocked_reason``)                            #
# --------------------------------------------------------------------------- #
#: No hay checkpoint incompleto: no hay nada aplicado a medias que deshacer.
REASON_NO_PARTIAL_PROGRESS = "no_partial_progress"
#: Hay avance, pero la versión no tiene manifiesto usable para el motor destino (migración
#: escrita a mano, SQL editado, manifiesto de otro motor o versión borrada): sin el emparejamiento
#: sentencia↔reverso no se sabe qué reverso corresponde a cada sentencia aplicada.
REASON_NO_MANIFEST = "no_manifest"
#: El checkpoint habla de N sentencias y el manifiesto tiene otra cantidad: no se deshace a ciegas.
REASON_MANIFEST_MISMATCH = "manifest_mismatch"
#: Hay manifiesto alineado, pero NINGUNA de las sentencias aplicadas tiene reverso: no hay nada
#: que ejecutar ni siquiera con ``force``. Desviación documentada del contrato original, que no
#: preveía este caso y lo dejaba sin razón.
REASON_NO_REVERSES = "no_reverses"
#: El ``PATCH`` del SQL responde 409 mientras haya avance parcial: un resume interpretaría los
#: índices del checkpoint contra un SQL distinto del que corrió.
REASON_PARTIAL_PROGRESS_BLOCKS_EDIT = "partial_progress_blocks_edit"
#: La BD no está en cuarentena: no hay estado que limpiar.
REASON_NOT_QUARANTINED = "not_quarantined"
#: Hay una vía que SÍ deshace lo aplicado (``reconcile``): limpiar el estado con un stamp no
#: deshace nada y dejaría las sentencias ya corridas en la BD. La regla ya la imponía el
#: interruptor de ``force`` del stamp en la SPA; vive acá para que haya UNA sola fuente.
REASON_RECONCILE_FIRST = "reconcile_first"
#: La BD no tiene ninguna versión aplicada: el stamp «a la versión anterior» no tiene destino.
REASON_NO_PREVIOUS_VERSION = "no_previous_version"
#: Marcar la versión fallida exige comprobar el esquema real objeto por objeto, y esa lectura no
#: existe todavía. Sin ella, el stamp afirmaría que corrieron sentencias que nunca corrieron.
REASON_SCHEMA_NOT_VERIFIED = "schema_not_verified"
#: La BD está en cuarentena: ``apply`` sin ``force`` responde 409 (``CODE_DATABASE_QUARANTINED``).
REASON_QUARANTINED = "quarantined"

BLOCKED_REASONS = frozenset(
    {
        REASON_NO_PARTIAL_PROGRESS,
        REASON_NO_MANIFEST,
        REASON_MANIFEST_MISMATCH,
        REASON_NO_REVERSES,
        REASON_PARTIAL_PROGRESS_BLOCKS_EDIT,
        REASON_NOT_QUARANTINED,
        REASON_RECONCILE_FIRST,
        REASON_NO_PREVIOUS_VERSION,
        REASON_SCHEMA_NOT_VERIFIED,
        REASON_QUARANTINED,
    }
)
