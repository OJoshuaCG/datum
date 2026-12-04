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

#: La confirmación escrita (``confirm_version`` / ``confirm_statement``) no coincide con lo que se pide.
CODE_RECOVERY_CONFIRM_MISMATCH = "migration.recovery_confirm_mismatch"

#: «Dar por hecha la sentencia N» no se puede ejecutar ahora; ``public_context["reason"]`` dice por qué
#: (``SKIP_REASONS``). 409: el request es válido, lo que lo impide es el estado de la BD.
CODE_SKIP_NOT_ALLOWED = "migration.skip_not_allowed"

#: La sentencia NO está comprobada como presente con la misma definición en el esquema real, así que
#: no se da por hecha. El ``public_context`` trae el veredicto y las diferencias.
CODE_SKIP_NOT_VERIFIED = "migration.skip_not_verified"

#: Dar la versión por aplicada exige que TODAS sus sentencias estén ``present_same``.
CODE_MARK_APPLIED_NOT_VERIFIED = "migration.mark_applied_not_verified"

ERROR_CODES = frozenset(
    {
        CODE_DATABASE_QUARANTINED,
        CODE_RECOVERY_NO_BLUEPRINT,
        CODE_RECOVERY_CONFIRM_MISMATCH,
        CODE_SKIP_NOT_ALLOWED,
        CODE_SKIP_NOT_VERIFIED,
        CODE_MARK_APPLIED_NOT_VERIFIED,
    }
)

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
#: Dar por hecha la sentencia N de la versión que falló (``POST .../recovery/skip-statement``):
#: avanza el checkpoint SIN ejecutar la sentencia, porque su efecto YA está en el esquema real (el
#: servidor lo reverifica antes de avanzar). Retoma luego con ``apply_force`` en la N+1.
ACTION_SKIP_STATEMENT = "skip_statement"
#: Reintentar el apply con ``force`` sobre una BD en cuarentena (``POST .../migrations/apply?force``).
#: Retoma en la sentencia SIGUIENTE a la última del checkpoint y REINTENTA la que falló: no la salta.
#: Es el cierre natural de una reconciliación hecha a mano (el objeto que ya existía se quitó o se
#: corrigió) y no tiene sentido sin ella cuando el error es «ya existe».
ACTION_APPLY_FORCE = "apply_force"

#: Orden fijo en el que viajan las acciones: la SPA las pinta en este orden.
ACTIONS = (
    ACTION_RECONCILE,
    ACTION_EDIT_VERSION,
    ACTION_CLEAR_STATE,
    ACTION_SKIP_STATEMENT,
    ACTION_MARK_FAILED_VERSION,
    ACTION_APPLY,
    ACTION_APPLY_FORCE,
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
#: Marcar la versión fallida exige comprobar el esquema real objeto por objeto. Desde que existe
#: ``POST .../recovery/verify`` ya no es una razón del servidor (la comprobación la exige la propia
#: acción, que reverifica); queda en el vocabulario por compatibilidad con clientes anteriores.
REASON_SCHEMA_NOT_VERIFIED = "schema_not_verified"
#: El motor de la BD no es MySQL/MariaDB: la verificación contra el esquema real no existe ahí.
REASON_UNSUPPORTED_ENGINE = "unsupported_engine"
#: La sentencia que falló es la ÚLTIMA: no queda nada que retomar, así que la salida es dar la
#: versión entera por aplicada (``mark_failed_version``), no avanzar el checkpoint.
REASON_LAST_STATEMENT = "last_statement"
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
        REASON_UNSUPPORTED_ENGINE,
        REASON_LAST_STATEMENT,
        REASON_QUARANTINED,
    }
)

# --------------------------------------------------------------------------- #
# Verificación contra el esquema real (``statements[].verification``)          #
# --------------------------------------------------------------------------- #
#: La sentencia no se comprobó (valor por omisión del diagnóstico, que no abre conexión).
VERIFY_NOT_CHECKED = "not_checked"
#: Lo comparado coincide con lo que la sentencia define. NO significa «idéntico»: cada resultado
#: lista ``compared`` y ``not_compared``.
VERIFY_PRESENT_SAME = "present_same"
#: El objeto existe pero algo comparado difiere, o una sentencia de varias acciones está a medias.
VERIFY_PRESENT_DIFFERENT = "present_different"
#: El objeto que la sentencia crea no existe.
VERIFY_MISSING = "missing"
#: No se sabe comprobar (``reason`` dice por qué). Nunca se trata como «presente».
VERIFY_NOT_VERIFIABLE = "not_verifiable"

VERIFICATION_VERDICTS = frozenset(
    {
        VERIFY_NOT_CHECKED,
        VERIFY_PRESENT_SAME,
        VERIFY_PRESENT_DIFFERENT,
        VERIFY_MISSING,
        VERIFY_NOT_VERIFIABLE,
    }
)

#: Razones de ``not_verifiable`` (vocabulario cerrado).
VERIFY_UNSUPPORTED_STATEMENT = "unsupported_statement"
VERIFY_UNSUPPORTED_ENGINE = "unsupported_engine"
VERIFY_PARSE_ERROR = "parse_error"
VERIFY_SCHEMA_QUALIFIED = "schema_qualified"

VERIFY_REASONS = frozenset(
    {
        VERIFY_UNSUPPORTED_STATEMENT,
        VERIFY_UNSUPPORTED_ENGINE,
        VERIFY_PARSE_ERROR,
        VERIFY_SCHEMA_QUALIFIED,
    }
)

#: ``public_context["reason"]`` de ``CODE_SKIP_NOT_ALLOWED`` (vocabulario cerrado).
SKIP_REASON_UNSUPPORTED_ENGINE = "unsupported_engine"
SKIP_REASON_OUT_OF_RANGE = "out_of_range"
SKIP_REASON_LAST_STATEMENT = "last_statement"
SKIP_REASON_NOT_RESUMABLE = "not_resumable"
SKIP_REASON_NOT_FAILED_VERSION = "not_failed_version"
SKIP_REASON_CHECKPOINT_MISMATCH = "checkpoint_mismatch"
SKIP_REASON_CHECKSUM_MISMATCH = "checksum_mismatch"

SKIP_REASONS = frozenset(
    {
        SKIP_REASON_UNSUPPORTED_ENGINE,
        SKIP_REASON_OUT_OF_RANGE,
        SKIP_REASON_LAST_STATEMENT,
        SKIP_REASON_NOT_RESUMABLE,
        SKIP_REASON_NOT_FAILED_VERSION,
        SKIP_REASON_CHECKPOINT_MISMATCH,
        SKIP_REASON_CHECKSUM_MISMATCH,
    }
)

