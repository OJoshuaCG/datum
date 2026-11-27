"""
Schemas de ``GET /managed-databases/{db_id}/migrations/recovery`` (diagnóstico de recuperación).

Forma EXACTA del contrato compartido con la SPA. Los ``Literal`` salen del módulo puro
``migration_recovery`` (no se redeclaran acá) para que regla y contrato no puedan divergir.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import EngineType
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
    verification: Literal["not_checked"] = Field(
        "not_checked",
        description=(
            "Siempre 'not_checked' en esta fase: la lectura del esquema real por objeto no está "
            "implementada. El campo existe para no romper el contrato cuando exista."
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
        description="Vacío si el solicitante no tiene 'databases.read' (el resumen viaja igual).",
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
    attempts: list[RecoveryAttemptOut] = Field(default_factory=list)
    blueprint_databases: RecoveryBlueprintDatabasesOut
    actions: list[RecoveryActionOut]
