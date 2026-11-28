"""Schemas de ``GET /api/v1/operations/active``: la barra de actividad global de la SPA."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

OperationKind = Literal["apply_all", "clone", "clone_batch", "export", "collation"]


class ActiveOperationOut(BaseModel):
    """Una operación en segundo plano en curso. Solo ESTADO: nunca tokens, resultados ni SQL."""

    kind: OperationKind
    id: int = Field(..., description="Id del job (o del lote) según ``kind``.")
    status: Literal["pending", "running"]
    phase: str | None = Field(None, description="Fase actual, si el tipo la tiene.")
    done: int | None = Field(None, description="Unidades terminadas (bases del apply-all o del lote).")
    total: int | None = Field(None, description="Unidades totales; ``null`` si el tipo no las cuenta.")
    failed: int | None = Field(None, description="Unidades que ya fallaron (apply-all).")
    started_at: datetime | None = None
    last_progress_at: datetime = Field(
        ..., description="Último latido de la fila (``updated_at``). No es una medida de avance real."
    )
    stalled: bool = Field(
        False,
        description=(
            "Sin cambios hace más de 10 minutos: «posiblemente colgada». Solo un aviso; no cierra nada."
        ),
    )
    cancel_requested: bool = False
    created_by_username: str | None = Field(None, description="Quién la lanzó, si el tipo lo guarda.")
    # Destino: lo que la SPA necesita para nombrar la operación y armar su enlace «Ver».
    model_id: int | None = None
    model_name: str | None = None
    server_id: int | None = None
    database_name: str | None = None
    source_server_id: int | None = None
    source_database_name: str | None = None
    target_server_id: int | None = None
    target_database_name: str | None = None
    target_version: str | None = None
    batch_id: int | None = Field(None, description="Lote al que pertenece (collation).")


class ActiveOperationsOut(BaseModel):
    operations: list[ActiveOperationOut]
    kinds_visible: list[OperationKind] = Field(
        ...,
        description=(
            "Tipos que ESTA persona puede ver (por su capacidad de lectura). Una lista vacía de "
            "``operations`` con un tipo aquí significa «no hay nada en curso», no «no lo ves»."
        ),
    )
