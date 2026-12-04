"""
Schemas de la bandeja «Pendientes»: ítems unificados de cuatro tipos y el contador del menú.

La bandeja es de SOLO LECTURA. Cada ítem dice, en ``actions``, qué endpoint EXISTENTE aprueba o
rechaza (método, ruta y qué campos hay que completar): aprobar sigue siendo ese endpoint, con su
permiso, su step-up, su auditoría y su compare-and-set.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class PendingActionOut(BaseModel):
    """Un endpoint existente que decide el pendiente."""

    method: str = Field(description="'POST' o 'DELETE'.")
    path: str = Field(description="Ruta completa bajo /api/v1, lista para llamar.")
    body_template: dict[str, Any] | None = Field(
        None,
        description=(
            "Cuerpo a enviar. Los valores en null los completa la persona (p. ej. 'reason'); los "
            "demás (p. ej. 'expected_sql_hash') hay que enviarlos tal cual."
        ),
    )
    requires_step_up: bool = Field(
        description="True si el endpoint exige la ventana de step-up (re-ingresar la contraseña)."
    )


class PendingActionsOut(BaseModel):
    approve: PendingActionOut | None = None
    reject: PendingActionOut | None = Field(
        None, description="Null si el flujo actual no permite rechazar (migraciones destructivas)."
    )


class PersonRefOut(BaseModel):
    id: int | None = None
    username: str | None = None


class PendingApprovalOut(BaseModel):
    key: str = Field(description="Identificador estable del ítem: '<type>:<id>'.")
    type: str = Field(
        description="destructive_migration | access_elevation | capability_grant | data_access."
    )
    title: str
    summary: str
    requested_by: PersonRefOut | None = Field(
        None, description="Quien pidió o escribió lo que espera aprobación."
    )
    created_at: datetime | None = None
    expires_at: datetime | None = Field(None, description="Solo en los tipos que vencen.")
    can_decide: bool = Field(
        description="Pista para la SPA: el endpoint de aprobar sigue siendo la autoridad."
    )
    blocked_reason: str | None = Field(
        None, description="Código estable de por qué no puede decidir (solo si can_decide=false)."
    )
    reinforced_confirmation: bool = Field(
        description="True en lo destructivo: la SPA exige una confirmación reforzada."
    )
    detail_path: str | None = Field(
        None,
        description=(
            "Si viene, hay que leer ese detalle ANTES de aprobar: trae el SQL y la huella que se "
            "va a aprobar. Las acciones del ítem de lista quedan en null."
        ),
    )
    actions: PendingActionsOut
    detail: dict[str, Any] = Field(description="Datos propios de cada tipo, para mostrar.")


class PendingApprovalCountOut(BaseModel):
    total: int
    by_type: dict[str, int] = Field(description="Cuántos pendientes hay de cada tipo visible.")
    types_visible: list[str] = Field(
        description="Tipos que la persona puede ver: distingue «nada pendiente» de «no lo ves»."
    )


class AffectedDatabaseOut(BaseModel):
    id: int
    name: str
    environment_slug: str | None = None
    cached_version: str | None = None


class DestructiveMigrationDetailOut(BaseModel):
    """El SQL y los motivos de una migración destructiva pendiente, con la huella a aprobar."""

    migration_id: int
    model_id: int
    model_name: str
    version: str
    name: str
    direction: str
    sql_hash: str = Field(description="Es el 'expected_sql_hash' al aprobar.")
    sql: str = Field(description="SQL fuente de la dirección: lo que el aprobador tiene que leer.")
    sql_mysql: str | None = Field(None, description="Override para MySQL/MariaDB, si existe.")
    sql_postgresql: str | None = Field(None, description="Override para PostgreSQL, si existe.")
    reasons_by_engine: dict[str, list[str]]
    approval_status: str = Field(
        description="approved | unapproved | revoked | stale_hash, contra el alcance blueprint."
    )
    author: PersonRefOut
    last_sql_editor: PersonRefOut
    affected_databases: list[AffectedDatabaseOut]
    affected_databases_total: int
    can_decide: bool
    blocked_reason: str | None = None
    actions: PendingActionsOut
