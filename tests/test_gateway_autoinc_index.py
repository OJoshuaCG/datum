"""
Índice de apoyo ``_gw_autoinc_*`` en el clon de MySQL/MariaDB.

Incidente: clonar ``staging_cirox_omni`` fallaba en la fase de índices con
``(1061) Duplicate key name '_gw_autoinc_id'``. ``products`` tiene PK compuesta con ``id``
AUTO_INCREMENT al final, así que el CREATE TABLE del destino ya lleva la KEY de apoyo
``_gw_autoinc_id``; el ORIGEN además traía una igual (resto de una restauración previa) y la
fase de índices intentaba crearla otra vez.

Se prueba el recorrido completo: reflexión (el índice del gateway no entra al snapshot) →
DDL de la tabla destino → diff contra un destino que ya fue clonado.
"""

from app.services.db_admin.dtos import SchemaSnapshot
from app.services.db_admin.identifiers import (
    GATEWAY_AUTOINCREMENT_KEY_PREFIX,
    is_gateway_internal_index,
)
from app.services.db_admin.mysql_adapter import MariaDBAdapter
from app.services.db_admin.schema_diff import diff_snapshots

SUPPORT_KEY_NAME = f"{GATEWAY_AUTOINCREMENT_KEY_PREFIX}id"


def _adapter() -> MariaDBAdapter:
    # Solo se ejercita reflexión y render: sin __init__ (no abre conexión).
    adapter = MariaDBAdapter.__new__(MariaDBAdapter)
    adapter.dialect = "mariadb"
    return adapter


class _FakeInspector:
    """Inspector mínimo: tabla ``products`` con PK compuesta y ``id`` AUTO_INCREMENT al final."""

    def __init__(self, raw_indexes: list[dict]):
        self._raw_indexes = raw_indexes

    def get_columns(self, table, schema=None):
        return [
            {"name": "id_product", "type": "INTEGER", "nullable": False},
            {"name": "id_billing_cycle", "type": "INTEGER", "nullable": False},
            {"name": "id", "type": "INTEGER", "nullable": False, "autoincrement": True},
        ]

    def get_pk_constraint(self, table, schema=None):
        return {
            "constrained_columns": ["id_product", "id_billing_cycle", "id"],
            "name": "PRIMARY",
        }

    def get_foreign_keys(self, table, schema=None):
        return []

    def get_indexes(self, table, schema=None):
        return self._raw_indexes

    def get_check_constraints(self, table, schema=None):
        return []

    def get_unique_constraints(self, table, schema=None):
        return []

    def get_table_comment(self, table, schema=None):
        return {"text": None}


def _reflect(raw_indexes: list[dict]):
    return _adapter()._build_table_schema(
        _FakeInspector(raw_indexes), None, "db", "products", "db", extras={}, storage={}
    )


def _raw_index(name: str, columns: list[str]) -> dict:
    return {"name": name, "column_names": columns, "unique": False}


def _index_names(table) -> list[str]:
    return [ix.name for ix in table.indexes]


def test_is_gateway_internal_index_matches_only_the_gateway_prefix():
    assert is_gateway_internal_index(SUPPORT_KEY_NAME)
    assert is_gateway_internal_index("_GW_autoinc_id")
    assert not is_gateway_internal_index("id")
    assert not is_gateway_internal_index("idx_gw_something")  # contiene _gw_ pero no empieza así
    assert not is_gateway_internal_index(None)
    assert not is_gateway_internal_index("")


def test_reflection_drops_gateway_index_and_keeps_the_real_id_index():
    """El caso del incidente: ``_gw_autoinc_id`` + ``id`` real en el origen."""
    table = _reflect(
        [_raw_index(SUPPORT_KEY_NAME, ["id"]), _raw_index("id", ["id"])]
    )
    assert _index_names(table) == ["id"]


def test_reflection_without_previous_gateway_index_keeps_everything():
    table = _reflect([_raw_index("id", ["id"]), _raw_index("idx_product", ["id_product"])])
    assert _index_names(table) == ["id", "idx_product"]


def test_reflection_with_only_the_gateway_index_leaves_no_indexes():
    table = _reflect([_raw_index(SUPPORT_KEY_NAME, ["id"])])
    assert _index_names(table) == []


def test_user_index_named_id_without_prefix_is_never_filtered():
    """Un índice del usuario llamado ``id`` (sin ``_gw_``) tiene que copiarse."""
    table = _reflect([_raw_index("id", ["id"])])
    assert _index_names(table) == ["id"]


def test_create_table_emits_support_key_once_and_not_the_source_gateway_index():
    """El destino recibe UNA sola ``_gw_autoinc_id`` (inline), y ``id`` sale como índice suelto."""
    table = _reflect([_raw_index(SUPPORT_KEY_NAME, ["id"]), _raw_index("id", ["id"])])
    adapter = _adapter()

    create_table_sql = adapter._render_create_table(table)
    index_sql = [adapter._render_create_index("products", ix) for ix in table.indexes]

    assert create_table_sql.count(SUPPORT_KEY_NAME) == 1
    assert all(SUPPORT_KEY_NAME not in sql for sql in index_sql)
    assert len(index_sql) == 1


def test_diff_does_not_propose_dropping_the_gateway_index_of_a_cloned_target():
    """
    Origen sin índice del gateway vs destino ya clonado (con ``_gw_autoinc_id``): son el mismo
    esquema, no hay nada que sincronizar.
    """
    source_table = _reflect([_raw_index("id", ["id"])])
    cloned_target_table = _reflect(
        [_raw_index(SUPPORT_KEY_NAME, ["id"]), _raw_index("id", ["id"])]
    )
    source = SchemaSnapshot(database="src", source_engine="mariadb", tables=[source_table])
    target = SchemaSnapshot(database="tgt", source_engine="mariadb", tables=[cloned_target_table])

    diff = diff_snapshots(source, target)

    assert diff.items == []
