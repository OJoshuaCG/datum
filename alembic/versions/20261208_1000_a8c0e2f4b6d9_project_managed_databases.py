"""project_managed_databases: pertenencia directa base→proyecto para bases sin blueprint

El gate del MCP decide a qué proyecto pertenece una base solo por su blueprint, así que una base
adoptada sin blueprint (``managed_databases.model_id`` nulo) era invisible para todo token. Esta
tabla permite asignarla EXPLÍCITAMENTE a un solo proyecto (``managed_database_id`` UNIQUE). Nunca
hay un "visible para todos".

**Idempotente**: MySQL/MariaDB no tienen DDL transaccional; si la migración muere a mitad, el
reintento no puede chocar con lo ya creado. Se lee el estado real antes de cada paso.

**Downgrade**: borra la tabla. Las asignaciones directas se pierden y esas bases vuelven a ser
invisibles para los agentes (el estado previo a esta migración); no toca ninguna otra tabla.

Revision ID: a8c0e2f4b6d9
Revises: f7b9d1e3a5c8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a8c0e2f4b6d9"
down_revision: Union[str, None] = "f7b9d1e3a5c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "project_managed_databases"
_PROJECT_INDEX = "ix_project_managed_databases_project_id"
_UNIQUE_DATABASE = "uq_project_managed_databases_managed_database_id"


def _tables(bind) -> set[str]:
    # Inspector nuevo en cada llamada: cachea, y el esquema cambia entre pasos.
    return set(sa.inspect(bind).get_table_names())


def _index_names(bind) -> set[str]:
    return {index["name"] for index in sa.inspect(bind).get_indexes(_TABLE)}


def upgrade() -> None:
    bind = op.get_bind()

    if _TABLE not in _tables(bind):
        op.create_table(
            _TABLE,
            sa.Column(
                "id", sa.Integer(), autoincrement=True, nullable=False, comment="ID único del vínculo"
            ),
            sa.Column(
                "project_id", sa.Integer(), nullable=False, comment="Proyecto dueño de la base"
            ),
            sa.Column(
                "managed_database_id",
                sa.Integer(),
                nullable=False,
                comment="Base asignada. UNIQUE: pertenece a exactamente un proyecto",
            ),
            sa.Column(
                "created_by",
                sa.String(length=100),
                nullable=True,
                comment="Usuario del gateway que hizo la asignación (rastro rápido; el detalle está en la auditoría)",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
                comment="Fecha y hora de creación del registro",
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
                comment="Fecha y hora de última actualización del registro",
            ),
            # Nombres cortos explícitos: los de la convención superan los 64 caracteres de MySQL
            # y quedarían truncados con un hash que el modelo no conoce.
            sa.ForeignKeyConstraint(
                ["project_id"], ["projects.id"], ondelete="CASCADE", name="fk_pmd_project_id_projects"
            ),
            sa.ForeignKeyConstraint(
                ["managed_database_id"],
                ["managed_databases.id"],
                ondelete="CASCADE",
                name="fk_pmd_managed_database_id_managed_databases",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("managed_database_id", name=_UNIQUE_DATABASE),
            comment=(
                "Pertenencia directa base→proyecto para bases sin blueprint (visibilidad de "
                "agentes MCP). Una base, un proyecto"
            ),
        )

    if _PROJECT_INDEX not in _index_names(bind):
        op.create_index(_PROJECT_INDEX, _TABLE, ["project_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    if _TABLE in _tables(bind):
        op.drop_table(_TABLE)
