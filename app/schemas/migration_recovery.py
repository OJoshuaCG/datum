"""
Schemas de ``GET /managed-databases/{db_id}/migrations/recovery`` (diagnóstico de recuperación).

Forma EXACTA del contrato compartido con la SPA. Los ``Literal`` salen del módulo puro
``migration_recovery`` (no se redeclaran acá) para que regla y contrato no puedan divergir.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import EngineType
from app.schemas.model_migration import MigrationStatusOut
from app.services.db_admin.migration_recovery import (
    ActionKey,
    DatabaseState,
    RecoveryState,
    StatementKind,
    StatementProgress,
)


class RecoveryEnvironmentOut(BaseModel):
    id: int
    slug: str
    name: str


class RecoveryServerOut(BaseModel):
    id: int
    name: str
    host: str
    port: int
    engine: EngineType
    engine_version: str | None = Field(
        None,
        description=(
            "Versión numérica del motor observada en el último evento de migración registrado "
            "sobre este servidor. No se abre conexión para leerla: puede estar desactualizada."
        ),
    )


class RecoveryBlueprintOut(BaseModel):
    id: int
    slug: str
    name: str
    latest_version: str | None = None
    latest_version_name: str | None = None


class RecoveryVersionOut(BaseModel):
    version: str
    name: str | None = None


class RecoveryFailureOut(BaseModel):
    """El último intento fallido que dejó la BD en cuarentena."""

    version: str | None = Field(
        ...,
        description=(
            "Versión del intento. Null SOLO en eventos previos a 'applied_version' cuya versión "
            "se borró del blueprint: no hay forma honesta de reconstruirla."
        ),
    )
    version_name: str | None = None
    failed_at: datetime
    actor_username: str | None = None
    execution_ms: int | None = None
    error: str | None = Field(None, description="Texto SANEADO (mismo saneado que el historial).")
    error_code: str | None = None
    request_id: str | None = None
    failed_statement_index: int | None = Field(
        None, description="Sentencia (1-based) en la que murió. Null si no había checkpoint."
    )
    total_statements: int | None = Field(
        None,
        description=(
            "Total de sentencias de la versión: del checkpoint si existe; si no, del manifiesto."
        ),
    )
    applied_checksum: str | None = None
    engine_version: str | None = None


class RecoveryProgressOut(BaseModel):
    """Avance parcial (checkpoint) de la versión: qué sentencias quedaron aplicadas."""

    version: str
    applied_statements: int
    total_statements: int
    manifest_available: bool
    reconcilable: bool
    reconcilable_with_force: bool
    reason: str | None = None


class RecoveryStatementOut(BaseModel):
    seq: int
    kind: StatementKind
    object_type: str | None = None
    object_name: str | None = None
    sql_preview: str
    progress_state: StatementProgress
    reversible: bool
    destructive: bool
    down_confirmed: bool
    op_group: str | None = None
    sql: str | None = Field(
        None, description="SQL completo de la sentencia, recortado (``sql_truncated``)."
    )
    sql_truncated: bool = False
    source: Literal["manifest", "sql"] = Field(
        "sql",
        description=(
            "``manifest``: fila del manifiesto (con tipo de objeto y reverso). ``sql``: sentencia "
            "numerada de una versión SIN manifiesto (sin reverso conocido)."
        ),
    )
    verification: Literal["not_checked"] = Field(
        "not_checked",
        description=(
            "Siempre 'not_checked' en el diagnóstico: el GET no abre conexión al motor. La "
            "comprobación contra el esquema real se pide aparte con "
            "``POST .../migrations/recovery/verify``."
        ),
    )


class RecoveryAttemptOut(BaseModel):
    id: int
    at: datetime
    actor_username: str | None = None
    version: str | None = None
    version_name: str | None = None
    direction: Literal["up", "down"] | None = None
    status: Literal["applied", "failed"]
    applied_checksum: str | None = None
    error: str | None = None
    error_code: str | None = None
    request_id: str | None = None
    failed_statement_index: int | None = None


class RecoverySummaryOut(BaseModel):
    total: int
    up_to_date: int
    behind: int
    never_applied: int
    error: int


class RecoveryDatabaseOut(BaseModel):
    managed_database_id: int
    name: str
    environment_slug: str | None = None
    server_name: str
    engine: str
    engine_version: str | None = None
    version: str | None = None
    version_name: str | None = None
    state: DatabaseState


class RecoveryBlueprintDatabasesOut(BaseModel):
    source: Literal["inventory"] = Field(
        "inventory",
        description="Las versiones salen del inventario del gateway, no de leer cada motor.",
    )
    summary: RecoverySummaryOut
    items: list[RecoveryDatabaseOut] = Field(
        default_factory=list,
        description=(
            "Las primeras por relevancia (con error primero), hasta ``DATABASES_IN_DIAGNOSIS``. "
            "Vacío si el solicitante no tiene 'databases.read' (el resumen viaja igual). La lista "
            "completa, paginada, es ``GET .../recovery/databases``."
        ),
    )
    items_truncated: bool = Field(
        False, description="``true`` si hay más bases de las que trae ``items``."
    )


class RecoveryActionOut(BaseModel):
    key: ActionKey
    available: bool
    blocked_reason: str | None = Field(
        None, description="Código cerrado de migration_recovery_catalog (no prosa)."
    )


class RecoveryOut(BaseModel):
    """Diagnóstico de recuperación de una BD con migración fallida. Lectura pura: no toca el motor."""

    managed_database_id: int
    database_name: str
    environment: RecoveryEnvironmentOut | None = None
    server: RecoveryServerOut
    blueprint: RecoveryBlueprintOut
    state: RecoveryState
    current_version: RecoveryVersionOut | None = None
    failure: RecoveryFailureOut | None = None
    progress: RecoveryProgressOut | None = None
    sql_frozen: bool
    statements: list[RecoveryStatementOut] = Field(default_factory=list)
    statements_truncated: bool = Field(
        False, description="``true`` si la versión tiene más sentencias de las listadas."
    )
    attempts: list[RecoveryAttemptOut] = Field(default_factory=list)
    blueprint_databases: RecoveryBlueprintDatabasesOut
    actions: list[RecoveryActionOut]


# --------------------------------------------------------------------------- #
# POST /managed-databases/{db_id}/migrations/recovery/verify                   #
# --------------------------------------------------------------------------- #
VerificationVerdict = Literal[
    "present_same", "present_different", "missing", "not_verifiable"
]


class RecoveryVerifyIn(BaseModel):
    version: str = Field(
        ...,
        pattern=r"^\d{4,10}$",
        description="Versión del blueprint cuyas sentencias se comprueban (la que falló).",
    )


class RecoveryVerifyDifferenceOut(BaseModel):
    object: str = Field(..., description="``tabla.objeto`` al que se refiere la diferencia.")
    field: str = Field(..., description="Qué difiere: type, nullable, default, comment, columns…")
    expected: str = Field(..., description="Lo que la sentencia define (recortado).")
    actual: str = Field(..., description="Lo que hay en la base (recortado).")


class RecoveryVerifyStatementOut(BaseModel):
    seq: int = Field(..., description="Número de sentencia, 1-based: el índice del checkpoint.")
    sql_preview: str
    verification: VerificationVerdict
    reason: str | None = Field(
        None, description="Solo con ``not_verifiable``: por qué no se sabe comprobar (código)."
    )
    objects: list[str] = Field(default_factory=list)
    differences: list[RecoveryVerifyDifferenceOut] = Field(default_factory=list)
    compared: list[str] = Field(
        default_factory=list, description="Qué se comparó: «misma definición» es solo sobre esto."
    )
    not_compared: list[str] = Field(
        default_factory=list, description="Qué NO se comparó (posición, índices, claves foráneas…)."
    )
    checkpoint_applied: bool | None = Field(
        None,
        description=(
            "Si el checkpoint de la BD registra esta sentencia como ya ejecutada. ``None`` si no "
            "hay checkpoint de esta versión."
        ),
    )


class RecoveryVerifySummaryOut(BaseModel):
    total: int
    present_same: int
    present_different: int
    missing: int
    not_verifiable: int


class RecoveryVerifyOut(BaseModel):
    managed_database_id: int
    database_name: str
    version: str
    engine: EngineType
    verified_at: datetime
    truncated: bool = Field(
        False, description="``true`` si la versión tiene más sentencias que el tope verificado."
    )
    all_present_same: bool = Field(
        ...,
        description=(
            "Todas las sentencias están ``present_same``: lo comparado coincide en cada una. "
            "Es la condición para dar la versión por aplicada."
        ),
    )
    beyond_checkpoint: list[int] = Field(
        default_factory=list,
        description=(
            "Sentencias que YA están en el esquema real más allá de la que toca según el avance "
            "guardado: delatan que el avance va atrasado (el DDL no es transaccional y un intento "
            "previo pudo ejecutar más de lo que registró). Vacío sin checkpoint."
        ),
    )
    summary: RecoveryVerifySummaryOut
    statements: list[RecoveryVerifyStatementOut]


# --------------------------------------------------------------------------- #
# POST .../recovery/skip-statement  y  POST .../recovery/mark-applied          #
# --------------------------------------------------------------------------- #
class RecoverySkipIn(BaseModel):
    version: str = Field(..., pattern=r"^\d{4,10}$")
    statement: int = Field(..., ge=1, description="Sentencia (1-based) que se da por hecha.")
    confirm_version: str = Field(
        ..., description="Tiene que ser EXACTAMENTE ``version`` (confirmación escrita)."
    )
    confirm_statement: int = Field(
        ..., description="Tiene que ser EXACTAMENTE ``statement`` (confirmación escrita)."
    )


class RecoverySkipOut(BaseModel):
    managed_database_id: int
    version: str
    statement: int
    total_statements: int
    last_statement_index: int = Field(
        ..., description="Dónde quedó el checkpoint: la sentencia dada por hecha."
    )
    remaining_statements: int
    next_action: str = Field(
        ..., description="Acción con la que se continúa (``apply_force``: retoma en la siguiente)."
    )


class RecoveryMarkAppliedIn(BaseModel):
    version: str = Field(..., pattern=r"^\d{4,10}$")
    confirm_version: str = Field(
        ..., description="Tiene que ser EXACTAMENTE ``version`` (confirmación escrita)."
    )


class RecoveryMarkAppliedOut(BaseModel):
    verification: RecoveryVerifySummaryOut
    status: MigrationStatusOut

