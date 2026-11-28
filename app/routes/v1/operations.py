from fastapi import APIRouter

from app.controllers.operations_controller import OperationsController
from app.core.authz import SelfRead
from app.schemas.operations import ActiveOperationsOut
from app.utils.response import ApiResponse, success

router = APIRouter(prefix="/operations", tags=["Operations"])


@router.get("/active", response_model=ApiResponse[ActiveOperationsOut])
def active_operations(actor: SelfRead):
    """
    Operaciones en segundo plano en curso (apply-all, clonados y lotes, exportaciones y conversiones
    de collation) para la barra de actividad global de la SPA. **Solo estado**, una consulta por
    tipo y con tope.

    Cada tipo se muestra solo si la persona tiene su capacidad de LECTURA (`blueprints.read`,
    `clones.read`, `exports.read`, `collation.read`): no amplía lo que cada pantalla ya expone.
    `kinds_visible` dice cuáles ve, para distinguir «nada en curso» de «no lo ves». `pending` solo
    cuenta donde es «en cola» (apply-all y lotes); en clonado, exportación y collation solo
    `running`. `stalled` marca una operación sin cambios hace más de 10 minutos: es un aviso, no
    cierra nada. Las operaciones SÍNCRONAS (apply, rollback, stamp de una base) no son jobs y no
    aparecen aquí: la SPA las registra mientras su petición sigue en curso.
    """
    return success(data=OperationsController().active(actor))
