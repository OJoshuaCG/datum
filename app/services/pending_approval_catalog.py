"""
Vocabulario cerrado de la bandeja «Pendientes» (``GET /api/v1/pending-approvals``).

``type`` es el TIPO de pendiente. Cada uno vive en una tabla distinta del gateway y se aprueba por
su propio endpoint, con su propia regla de quién puede: la bandeja solo LEE y apunta a esos
endpoints (``actions``), nunca aprueba por su cuenta. Si un valor cambia acá, cambia el contrato
que consume la SPA.
"""

#: Migración destructiva (``DROP``/``TRUNCATE``…) esperando la aprobación de una segunda persona
#: para correr en un entorno que bloquea lo destructivo.
TYPE_DESTRUCTIVE_MIGRATION = "destructive_migration"
#: Elevación de acceso (``owner``, una global, un ``sod_override``) esperando a otro access_admin.
TYPE_ACCESS_ELEVATION = "access_elevation"
#: Capacidad puntual solicitada, esperando a otro access_admin.
TYPE_CAPABILITY_GRANT = "capability_grant"
#: Pedido de abrir la lectura de DATOS de una base a agentes, esperando a otro owner.
TYPE_DATA_ACCESS = "data_access"

PENDING_APPROVAL_TYPES: tuple[str, ...] = (
    TYPE_DESTRUCTIVE_MIGRATION,
    TYPE_ACCESS_ELEVATION,
    TYPE_CAPABILITY_GRANT,
    TYPE_DATA_ACCESS,
)

#: Métodos HTTP de las acciones que la bandeja le indica a la SPA. Son los de los endpoints
#: existentes: no hay una ruta de aprobación propia de la bandeja.
HTTP_POST = "POST"
HTTP_DELETE = "DELETE"

#: Tope de bases afectadas que se listan en el detalle de una migración destructiva (el total
#: siempre viaja aparte): el detalle es para decidir, no un inventario.
DETAIL_AFFECTED_DATABASES_LIMIT = 50

#: Tope de versiones que se procesan por consulta para completar veredictos que faltan. Es un
#: freno de costo: lo que no entre se completa en la siguiente consulta (los veredictos se guardan).
VERDICT_BACKFILL_LIMIT = 200

#: Motivo de bloqueo de un pedido de acceso a datos hecho por la misma persona que lo vería aprobar.
#: (La migración destructiva usa ``CODE_SELF_APPROVAL`` del catálogo de capacidades.)
BLOCKED_REASON_OWN_REQUEST = "data_access.self_approval_forbidden"
