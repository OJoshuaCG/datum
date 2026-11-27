"""Historial de migraciones: sentencia fallida, versión del motor y nombre de la versión

Tres columnas NUEVAS y nulas en ``database_migration_history`` para la pantalla de recuperación
de una BD con migración fallida (``GET /managed-databases/{id}/migrations/recovery``).

**Por qué en el historial y no derivadas al leer.** Las tres se PIERDEN si no se congelan en el
momento del intento:

- ``failed_statement_index``: "falló en la sentencia 3 de 7" vive hoy en el checkpoint
  (``migration_statement_progress``), y ese checkpoint se BORRA con un stamp con ``force`` o con
  una reconciliación completa. Después de recuperar la BD, el historial ya no podría decir dónde
  murió el intento.
- ``engine_version``: la versión del motor sobre la que corrió. Leerla después exige abrir
  conexión, y el motor pudo actualizarse entre el fallo y la consulta.
- ``applied_name``: el nombre de la versión. El join a ``model_migrations`` devuelve el nombre
  ACTUAL, que un renombrado cambia retroactivamente (mismo motivo que ``applied_version``).

**Todas nacen NULL y se quedan NULL para las filas existentes**: no hay dato histórico que
inventar. ``engine_version`` también queda NULL cuando el intento no llegó a abrir conexión.

**Idempotente paso a paso** (MySQL/MariaDB no tienen DDL transaccional: una migración que muere a
mitad deja aplicado lo que ya corrió con ``alembic_version`` atrasado, y el reintento la corre
entera otra vez). Cada columna se agrega solo si falta, con un inspector NUEVO por consulta.

**Downgrade** introspectivo: borra cada columna solo si existe. Bajar esto pierde el dato de esas
tres columnas, no datos de las bases administradas.

Los ``comment=`` replican los del modelo: sin ellos ``alembic check`` reporta drift permanente.

Revision ID: e6a8c0d2f4b7
Revises: d5f7b9c1e3a5
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e6a8c0d2f4b7"
down_revision: Union[str, None] = "d5f7b9c1e3a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "database_migration_history"


def _columnas_nuevas() -> list[sa.Column]:
    return [
        sa.Column(
            "failed_statement_index",
            sa.Integer(),
            nullable=True,
            comment=(
                "Sentencia (1-based, en la dirección del evento) en la que murió el intento. "
                "NULL si no falló o si no había checkpoint"
            ),
        ),
        sa.Column(
            "engine_version",
            sa.String(length=40),
            nullable=True,
            comment=(
                "Versión numérica del motor sobre la que corrió (mayor.menor.parche). NULL si "
                "no se abrió conexión o en filas previas a esta columna"
            ),
        ),
        sa.Column(
            "applied_name",
            sa.String(length=255),
            nullable=True,
            comment="Nombre de la versión al momento del intento (congelado: el renombrado no lo mueve)",
        ),
    ]


def _columnas(bind) -> set[str]:
    # Inspector NUEVO en cada llamada: cachea, y entre pasos de esta migración el esquema cambia.
    return {c["name"] for c in sa.inspect(bind).get_columns(_TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    for columna in _columnas_nuevas():
        if columna.name not in _columnas(bind):
            op.add_column(_TABLE, columna)


def downgrade() -> None:
    bind = op.get_bind()
    for columna in reversed(_columnas_nuevas()):
        if columna.name in _columnas(bind):
            op.drop_column(_TABLE, columna.name)
