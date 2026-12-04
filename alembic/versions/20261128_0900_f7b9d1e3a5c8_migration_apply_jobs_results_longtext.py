"""migration_apply_jobs.results: TEXT a LONGTEXT (el apply-all de una base nueva rebasa 64 KB)

``results`` acumula un ítem JSON (~230 B) por base terminada, y cada ítem lleva el resultado de
TODAS las versiones que se aplicaron a esa base. Una base NUEVA recibe el blueprint completo: con
158 versiones son ~36 KB por base, así que dos bases nuevas en el mismo job rebasan los 64 KB de
``TEXT`` en MySQL/MariaDB. Con ``sql_mode`` estricto (el default de MariaDB) el ``UPDATE`` del
worker falla con 1406 y el job queda ``failed`` a la mitad, sin procesar las bases restantes.

Solo cambia el tipo en MySQL/MariaDB; en PostgreSQL y SQLite ``TEXT`` ya es ilimitado.

**Idempotente**: se lee el tipo real de la columna y solo se altera si todavía no es LONGTEXT.
MySQL/MariaDB no tienen DDL transaccional: una migración que muere a mitad deja lo aplicado y
``alembic_version`` atrasado, y el reintento la corre entera.

**Sin downgrade destructivo**: volver a ``TEXT`` truncaría (o rechazaría) los resultados que ya
superan 64 KB. Ensanchar una columna es inofensivo de conservar, así que ``downgrade`` no la
revierte.

Revision ID: f7b9d1e3a5c8
Revises: e6a8c0d2f4b7
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "f7b9d1e3a5c8"
down_revision: Union[str, None] = "e6a8c0d2f4b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "migration_apply_jobs"
_COLUMN = "results"
_LONGTEXT = sa.Text().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")
# MySQL/MariaDB reescriben la columna entera en un ``MODIFY``: sin repetir el COMMENT, el cambio
# de tipo lo borraría. Replica el del modelo (``app/models/migration_apply_job.py``).
_COMMENT = (
    "JSON: lista de ítems con el MISMO formato que results[] del apply-all síncrono, "
    "uno por base terminada, en orden de recorrido"
)


def _is_longtext(bind) -> bool:
    columns = {c["name"]: c for c in sa.inspect(bind).get_columns(_TABLE)}
    column = columns.get(_COLUMN)
    return column is not None and isinstance(column["type"], mysql.LONGTEXT)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name not in ("mysql", "mariadb"):
        return  # TEXT ya es ilimitado en PostgreSQL/SQLite
    if _COLUMN not in {c["name"] for c in sa.inspect(bind).get_columns(_TABLE)}:
        return  # tabla en un estado que esta migración no conoce: no se inventa la columna
    if _is_longtext(bind):
        return
    _widen()


def _widen() -> None:
    op.alter_column(
        _TABLE,
        _COLUMN,
        existing_type=sa.Text(),
        type_=_LONGTEXT,
        existing_nullable=False,
        existing_comment=_COMMENT,
    )


def downgrade() -> None:
    # Ensanchar es inofensivo de conservar; volver a TEXT perdería datos. Ver el docstring.
    pass
