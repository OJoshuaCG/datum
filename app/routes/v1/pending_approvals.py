"""
Bandeja «Pendientes» (``/pending-approvals``): todo lo que hoy espera una aprobación, en un solo
lugar y con contador. **Solo lectura.**

Aprobar o rechazar NO se hace acá: cada ítem trae, en ``actions``, el endpoint EXISTENTE que
decide (con su permiso, su step-up, su auditoría y su compare-and-set). Un tipo solo aparece si la
persona tiene la capacidad que exige ese endpoint; por eso la ruta pide únicamente sesión
(``SelfRead``) y filtra por tipo en el controller, igual que ``GET /operations/active``.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.controllers.pending_approval_controller import PendingApprovalController
from app.core.authz import SelfRead
from app.schemas.pending_approval import (
    DestructiveMigrationDetailOut,
    PendingApprovalCountOut,
    PendingApprovalOut,
)
from app.services.pending_approval_catalog import PENDING_APPROVAL_TYPES
from app.utils.pagination import PaginationDep
from app.utils.response import ApiResponse, paginated, success

router = APIRouter(prefix="/pending-approvals", tags=["Pending approvals"])


@router.get("", response_model=ApiResponse[list[PendingApprovalOut]])
def list_pending_approvals(
    actor: SelfRead,
    pagination: PaginationDep,
    type: Annotated[
        str | None,
        Query(
            pattern="^(" + "|".join(PENDING_APPROVAL_TYPES) + ")$",
            description="Filtra por tipo: " + ", ".join(PENDING_APPROVAL_TYPES) + ".",
        ),
    ] = None,
):
    """
    Pendientes que la persona puede decidir, más recientes primero, de los tipos que ve
    (`destructive_migration`, `access_elevation`, `capability_grant`, `data_access`).

    Un ítem con `detail_path` (migraciones destructivas) hay que abrirlo ANTES de aprobar: el
    detalle trae el SQL y la huella (`sql_hash`) que se va a aprobar. Un token (máquina) recibe
    la lista vacía: nunca aprueba.
    """
    items, total = PendingApprovalController().list_items(
        actor, pending_type=type, offset=pagination.offset, limit=pagination.size
    )
    return paginated(items, total=total, pagination=pagination)


@router.get("/count", response_model=ApiResponse[PendingApprovalCountOut])
def count_pending_approvals(actor: SelfRead):
    """Contador del menú lateral: total y por tipo. `types_visible` distingue «nada» de «no lo ves»."""
    return success(data=PendingApprovalController().count(actor))


@router.get(
    "/destructive-migrations/{migration_id}",
    response_model=ApiResponse[DestructiveMigrationDetailOut],
)
def get_destructive_migration_detail(
    actor: SelfRead,
    migration_id: Annotated[int, Path(ge=1, description="ID de la versión (`migration_id`).")],
):
    """
    SQL fuente, motivos de destructividad por motor, bases afectadas y la huella `sql_hash` que
    hay que reenviar como `expected_sql_hash` al aprobar. `actions.approve` apunta al endpoint de
    aprobación por blueprint; si el SQL cambió desde que se leyó, ese endpoint responde 409
    `destructive_approval.sql_changed`. Errores: 403 `access.forbidden`; 404
    `destructive_approval.not_found` (no existe o ya no hay nada pendiente).
    """
    return success(data=PendingApprovalController().destructive_detail(actor, migration_id))
