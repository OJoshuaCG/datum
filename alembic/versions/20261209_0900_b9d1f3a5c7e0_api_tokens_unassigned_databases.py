"""api_tokens.can_read_unassigned_databases; se retira project_managed_databases

Los proyectos son dueños de BLUEPRINTS, no de bases: una base hereda su proyecto solo por su
blueprint. ``project_managed_databases`` (a8c0e2f4b6d9) era una asignación directa base→proyecto
que contradice esa regla, y se reemplaza por un permiso del TOKEN de agente: las bases sin
blueprint (sin proyecto) las alcanza únicamente un token con ``can_read_unassigned_databases``.

**Supuesto sobre el DROP**: el dueño nunca llamó al endpoint de asignación, así que la tabla debe
estar VACÍA en todo ambiente desplegado. Aun así el ``upgrade`` NO la borra si tiene filas: aborta
con un mensaje, porque borrar en silencio una asignación que alguien hizo es perder un dato.
Quien la encuentre con filas decide qué hacer con ellas y reintenta.

**Idempotente**: MySQL/MariaDB no tienen DDL transaccional; si la migración muere a mitad, el
reintento no puede chocar con lo ya hecho. Se lee el estado real antes de cada paso.

**Downgrade**: recrea la tabla vacía (misma forma que a8c0e2f4b6d9) y quita la columna. Las
asignaciones borradas no se recuperan, igual que el permiso de los tokens.

Revision ID: b9d1f3a5c7e0
Revises: a8c0e2f4b6d9
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b9d1f3a5c7e0"
down_revision: Union[str, None] = "a8c0e2f4b6d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TOKENS_TABLE = "api_tokens"
_COLUMN = "can_read_unassigned_databases"
_COLUMN_COMMENT = (
    "Permiso 'ver bases de datos sin proyecto asignado': las bases sin blueprint no tienen "
    "proyecto y solo un token con esto en 1 las alcanza (entorno, opt-in y veto siguen valiendo). "
    "0 = solo bases con blueprint del proyecto del token"
)

_DIRECT_TABLE = "project_managed_databases"
_PROJECT_INDEX = "ix_project_managed_databases_project_id"
_UNIQUE_DATABASE = "uq_project_managed_databases_managed_database_id"


def _tables(bind) -> set[str]:
    # Inspector nuevo en cada llamada: cachea, y el esquema cambia entre pasos.
    return set(sa.inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()

    if _COLUMN not in _columns(bind, _TOKENS_TABLE):
        op.add_column(
            _TOKENS_TABLE,
            sa.Column(
                _COLUMN,
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
                comment=_COLUMN_COMMENT,
            ),
        )

    if _DIRECT_TABLE in _tables(bind):
        remaining_rows = bind.execute(
            sa.text(f"SELECT COUNT(*) FROM {_DIRECT_TABLE}")  # noqa: S608 (constante, no input)
        ).scalar()
        if remaining_rows:
            raise RuntimeError(
                f"{_DIRECT_TABLE} tiene {remaining_rows} fila(s): se esperaba vacía (la "
                "asignación directa nunca se usó). Revisá esas asignaciones y vaciá la tabla "
                "a mano antes de reintentar; no se borran en silencio."
            )
        op.drop_table(_DIRECT_TABLE)


def downgrade() -> None:
    bind = op.get_bind()

    if _DIRECT_TABLE not in _tables(bind):
        op.create_table(
            _DIRECT_TABLE,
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
        op.create_index(_PROJECT_INDEX, _DIRECT_TABLE, ["project_id"], unique=False)

    if _COLUMN in _columns(bind, _TOKENS_TABLE):
        op.drop_column(_TOKENS_TABLE, _COLUMN)
