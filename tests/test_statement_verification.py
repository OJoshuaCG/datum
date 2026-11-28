"""
Verificación de sentencias contra el esquema real (módulo puro + lector con conexión falsa).

El caso testigo es la versión 0150 de ``cirox-tenant``: tres sentencias, de las cuales la 2
(``ADD COLUMN``) chocó porque la columna ya existía. La verificación tiene que poder decir, sin
tocar nada: sentencia 1 presente, sentencia 2 presente (misma definición), sentencia 3 falta.

Correr: ``.venv/bin/python scripts/run_tests_direct.py tests.test_statement_verification``
"""

from app.models.enums import EngineType
from app.services import migration_recovery_catalog as codes
from app.services.db_admin import statement_verification as sv

ADD_COLUMN = (
    "ALTER TABLE `messenger_page_accounts`\n"
    "  ADD COLUMN `automation_pause_when_assigned` tinyint(1) NOT NULL DEFAULT 1\n"
    "    COMMENT '1 = con un agente humano asignado (sí aplican etiqueta).'\n"
    "    AFTER `last_verified_at`"
)
MODIFY_ENUM = (
    "ALTER TABLE `conversation_events`\n"
    "  MODIFY COLUMN `event_type` enum('assigned','note','automation_applied') NOT NULL,\n"
    "  ALGORITHM=INSTANT"
)
CREATE_TABLE = (
    "CREATE TABLE IF NOT EXISTS `messenger_button_actions` ("
    "`id` bigint(20) unsigned NOT NULL AUTO_INCREMENT, "
    "`source` enum('a','b') NOT NULL, "
    "`label` varchar(120) DEFAULT NULL, PRIMARY KEY (`id`)) ENGINE=InnoDB"
)


class FakeReader:
    def __init__(self, columns=None, indexes=None):
        self._columns = columns or {}
        self._indexes = indexes or {}
        self.calls: list[tuple[str, str]] = []

    def columns(self, table):
        self.calls.append(("columns", table))
        return self._columns.get(table, {})

    def indexes(self, table):
        self.calls.append(("indexes", table))
        return self._indexes.get(table, {})


def col(type_norm, nullable=True, default=None, comment="", collation=None):
    return sv.ActualColumn(type_norm, nullable, default, comment, collation)


REAL_COLUMN = col(
    "tinyint(1)", nullable=False, default="1", comment="1 = con un agente humano asignado (sí aplican etiqueta)."
)


# --------------------------------------------------------------------------- #
# normalize_*                                                                  #
# --------------------------------------------------------------------------- #
def test_normalize_type_iguala_mariadb_y_mysql8():
    assert sv.normalize_type("BIGINT(20) UNSIGNED") == sv.normalize_type("bigint unsigned")
    assert sv.normalize_type("int(11)") == sv.normalize_type("int")
    assert sv.normalize_type("tinyint(1)") == "tinyint(1)"
    assert sv.normalize_type("BOOLEAN") == "tinyint(1)"
    assert sv.normalize_type("enum('a', 'b')") == "enum('a','b')"
    assert sv.normalize_type("decimal(10, 2)") == "decimal(10,2)"


def test_normalize_default_es_comparable_entre_motores():
    assert sv.normalize_default("'abc'") == "abc"
    assert sv.normalize_default("abc") == "abc"
    assert sv.normalize_default("NULL") is None
    assert sv.normalize_default(None) is None
    assert sv.normalize_default("current_timestamp()") == "current_timestamp"
    assert sv.normalize_default("1") == "1"


# --------------------------------------------------------------------------- #
# plan_statement                                                               #
# --------------------------------------------------------------------------- #
def test_plan_add_column_extrae_tipo_nulabilidad_default_y_comentario():
    plan = sv.plan_statement(2, ADD_COLUMN)
    [obj] = plan.objects
    assert (obj.kind, obj.table, obj.name) == (
        "column", "messenger_page_accounts", "automation_pause_when_assigned",
    )
    spec = obj.column
    assert spec.type_norm == "tinyint(1)"
    assert spec.nullable is False
    assert spec.default_specified and spec.default == "1"
    assert spec.comment == "1 = con un agente humano asignado (sí aplican etiqueta)."


def test_plan_modify_enum_aunque_sqlglot_lo_degrade_a_command():
    plan = sv.plan_statement(3, MODIFY_ENUM)
    [obj] = plan.objects
    assert (obj.table, obj.name) == ("conversation_events", "event_type")
    assert obj.column.type_norm == "enum('assigned','note','automation_applied')"
    assert obj.column.nullable is False


def test_plan_create_table_lista_sus_columnas():
    [obj] = sv.plan_statement(1, CREATE_TABLE).objects
    assert obj.kind == "table" and obj.name == "messenger_button_actions"
    assert [c.name for c in obj.columns] == ["id", "source", "label"]


def test_plan_create_index():
    [obj] = sv.plan_statement(1, "CREATE UNIQUE INDEX idx_a ON t (a, b)").objects
    assert (obj.kind, obj.table, obj.name, obj.index_columns, obj.unique) == (
        "index", "t", "idx_a", ("a", "b"), True,
    )


def test_lo_que_no_se_sabe_comprobar_lo_dice_con_su_razon():
    unsupported = [
        "DROP TABLE t",
        "INSERT INTO t VALUES (1)",
        "ALTER TABLE t ADD CONSTRAINT fk FOREIGN KEY (a) REFERENCES u (id)",  # clave foránea
        "ALTER TABLE t MODIFY COLUMN c enum('a'), ADD COLUMN d INT",  # varias acciones
        "ALTER TABLE t MODIFY COLUMN c decimal(10,2), MODIFY COLUMN d int",  # coma entre acciones
        "",
    ]
    for sql in unsupported:
        plan = sv.plan_statement(1, sql)
        assert plan.not_verifiable_reason == codes.VERIFY_UNSUPPORTED_STATEMENT, sql
    qualified = sv.plan_statement(1, "ALTER TABLE otra_bd.t ADD COLUMN c INT")
    assert qualified.not_verifiable_reason == codes.VERIFY_SCHEMA_QUALIFIED


# --------------------------------------------------------------------------- #
# verify_plan                                                                  #
# --------------------------------------------------------------------------- #
def test_add_column_presente_con_la_misma_definicion():
    reader = FakeReader({"messenger_page_accounts": {"automation_pause_when_assigned": REAL_COLUMN}})
    result = sv.verify_plan(sv.plan_statement(2, ADD_COLUMN), reader)
    assert result.verification == codes.VERIFY_PRESENT_SAME
    assert result.differences == []
    assert set(result.compared) == {"type", "nullable", "default", "comment"}
    # Honestidad: «misma definición» no incluye la posición, y se dice.
    assert "position" in result.not_compared


def test_add_column_presente_pero_distinta():
    other = col("tinyint(1)", nullable=True, default="0", comment="otro")
    reader = FakeReader({"messenger_page_accounts": {"automation_pause_when_assigned": other}})
    result = sv.verify_plan(sv.plan_statement(2, ADD_COLUMN), reader)
    assert result.verification == codes.VERIFY_PRESENT_DIFFERENT
    assert {d.field for d in result.differences} == {"nullable", "default", "comment"}


def test_add_column_ausente_o_tabla_ausente():
    no_column = FakeReader({"messenger_page_accounts": {"otra": col("int")}})
    assert sv.verify_plan(sv.plan_statement(2, ADD_COLUMN), no_column).verification == codes.VERIFY_MISSING
    no_table = FakeReader({})
    assert sv.verify_plan(sv.plan_statement(2, ADD_COLUMN), no_table).verification == codes.VERIFY_MISSING


def test_modify_enum_compara_la_lista_completa_y_en_orden():
    full = col("enum('assigned','note','automation_applied')", nullable=False)
    assert (
        sv.verify_plan(
            sv.plan_statement(3, MODIFY_ENUM), FakeReader({"conversation_events": {"event_type": full}})
        ).verification
        == codes.VERIFY_PRESENT_SAME
    )
    without_value = col("enum('assigned','note')", nullable=False)
    diff = sv.verify_plan(
        sv.plan_statement(3, MODIFY_ENUM),
        FakeReader({"conversation_events": {"event_type": without_value}}),
    )
    assert diff.verification == codes.VERIFY_PRESENT_DIFFERENT
    assert diff.differences[0].field == "type"
    reordered = col("enum('note','assigned','automation_applied')", nullable=False)
    assert (
        sv.verify_plan(
            sv.plan_statement(3, MODIFY_ENUM),
            FakeReader({"conversation_events": {"event_type": reordered}}),
        ).verification
        == codes.VERIFY_PRESENT_DIFFERENT
    )


def test_create_table_presente_aunque_despues_se_agregaron_columnas():
    actual = {
        "id": col("bigint unsigned", nullable=False),
        "source": col("enum('a','b')", nullable=False),
        "label": col("varchar(120)"),
        "agregada_despues": col("int"),
    }
    result = sv.verify_plan(sv.plan_statement(1, CREATE_TABLE), FakeReader({"messenger_button_actions": actual}))
    assert result.verification == codes.VERIFY_PRESENT_SAME
    assert "indexes" in result.not_compared  # no se compararon índices ni claves foráneas


def test_create_table_con_una_columna_que_falta_es_distinta():
    actual = {"id": col("bigint unsigned", nullable=False), "source": col("enum('a','b')", nullable=False)}
    result = sv.verify_plan(sv.plan_statement(1, CREATE_TABLE), FakeReader({"messenger_button_actions": actual}))
    assert result.verification == codes.VERIFY_PRESENT_DIFFERENT
    assert any(d.field == "column" for d in result.differences)


def test_indice_presente_ausente_y_distinto():
    plan = sv.plan_statement(1, "CREATE UNIQUE INDEX idx_a ON t (a, b)")
    same = FakeReader(indexes={"t": {"idx_a": sv.ActualIndex(True, ("a", "b"))}})
    assert sv.verify_plan(plan, same).verification == codes.VERIFY_PRESENT_SAME
    assert sv.verify_plan(plan, FakeReader()).verification == codes.VERIFY_MISSING
    other = FakeReader(indexes={"t": {"idx_a": sv.ActualIndex(False, ("a",))}})
    result = sv.verify_plan(plan, other)
    assert result.verification == codes.VERIFY_PRESENT_DIFFERENT
    assert {d.field for d in result.differences} == {"columns", "unique"}


def test_alter_de_varias_acciones_a_medias_no_se_da_por_hecho():
    sql = "ALTER TABLE t ADD COLUMN a INT, ADD COLUMN b INT"
    reader = FakeReader({"t": {"a": col("int"), "x": col("int")}})
    result = sv.verify_plan(sv.plan_statement(1, sql), reader)
    assert result.verification == codes.VERIFY_PRESENT_DIFFERENT


# --------------------------------------------------------------------------- #
# verify_statements: el caso 0150 completo                                     #
# --------------------------------------------------------------------------- #
def test_caso_0150_sentencia_1_y_2_presentes_y_la_3_falta():
    reader = FakeReader(
        {
            "messenger_button_actions": {
                "id": col("bigint unsigned", nullable=False),
                "source": col("enum('a','b')", nullable=False),
                "label": col("varchar(120)"),
            },
            "messenger_page_accounts": {"automation_pause_when_assigned": REAL_COLUMN},
            "conversation_events": {
                "event_type": col("enum('assigned','note')", nullable=False)
            },
        }
    )
    results = sv.verify_statements([CREATE_TABLE, ADD_COLUMN, MODIFY_ENUM], EngineType.mariadb, reader)
    assert [r.seq for r in results] == [1, 2, 3]
    assert [r.verification for r in results] == [
        codes.VERIFY_PRESENT_SAME,
        codes.VERIFY_PRESENT_SAME,
        codes.VERIFY_PRESENT_DIFFERENT,  # el ENUM existe pero todavía no trae 'automation_applied'
    ]


def test_otro_motor_nunca_afirma_nada():
    results = sv.verify_statements([ADD_COLUMN], EngineType.postgresql, None)
    assert results[0].verification == codes.VERIFY_NOT_VERIFIABLE
    assert results[0].reason == codes.VERIFY_UNSUPPORTED_ENGINE


def test_los_valores_devueltos_se_recortan():
    long = "x" * 1000
    other = col("tinyint(1)", nullable=False, default="1", comment=long)
    reader = FakeReader({"messenger_page_accounts": {"automation_pause_when_assigned": other}})
    result = sv.verify_plan(sv.plan_statement(2, ADD_COLUMN), reader)
    comment_diff = next(d for d in result.differences if d.field == "comment")
    assert len(comment_diff.actual) <= sv.MAX_VALUE_LEN


def test_tope_de_sentencias():
    statements = ["DROP TABLE t"] * (sv.MAX_STATEMENTS + 50)
    assert len(sv.verify_statements(statements, EngineType.mysql, FakeReader())) == sv.MAX_STATEMENTS


# --------------------------------------------------------------------------- #
# MySqlSchemaReader: solo SELECT con parámetros enlazados                       #
# --------------------------------------------------------------------------- #
class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, columns_rows=(), index_rows=()):
        self.statements: list[tuple[str, dict]] = []
        self._columns_rows = list(columns_rows)
        self._index_rows = list(index_rows)

    def execute(self, statement, params=None):
        text = str(statement)
        self.statements.append((text, params or {}))
        return _Result(self._columns_rows if "COLUMNS" in text else self._index_rows)


def test_el_lector_solo_hace_select_y_enlaza_el_nombre_de_tabla():
    conn = _FakeConn(
        columns_rows=[("c", "BIGINT(20) UNSIGNED", "NO", None, None, "")],
        index_rows=[("idx_a", 0, 1, "a"), ("idx_a", 0, 2, "b")],
    )
    reader = sv.MySqlSchemaReader(conn)
    columns = reader.columns("t'; DROP TABLE x; --")
    indexes = reader.indexes("t")
    assert columns["c"].type_norm == "bigint unsigned" and columns["c"].nullable is False
    assert indexes["idx_a"] == sv.ActualIndex(True, ("a", "b"))
    for statement, _params in conn.statements:
        assert statement.lstrip().upper().startswith("SELECT")
        assert "DROP" not in statement.upper()
    # El nombre peligroso viajó como PARÁMETRO, nunca dentro del SQL.
    assert conn.statements[0][1] == {"table": "t'; DROP TABLE x; --"}


def test_el_lector_memoiza_por_tabla():
    conn = _FakeConn(columns_rows=[("c", "int", "YES", None, None, "")])
    reader = sv.MySqlSchemaReader(conn)
    reader.columns("t")
    reader.columns("t")
    assert len(conn.statements) == 1


# --------------------------------------------------------------------------- #
# MODIFY de tipos que no son ENUM, y ADD INDEX                                  #
# --------------------------------------------------------------------------- #
def test_modify_de_un_varchar_compara_tipo_nulabilidad_default_y_comentario():
    sql = "ALTER TABLE t MODIFY COLUMN name varchar(120) NOT NULL DEFAULT 'x' COMMENT 'nombre'"
    [obj] = sv.plan_statement(1, sql).objects
    assert obj.column.type_norm == "varchar(120)" and obj.column.nullable is False
    assert obj.column.default == "x" and obj.column.comment == "nombre"
    same = col("varchar(120)", nullable=False, default="x", comment="nombre")
    assert (
        sv.verify_plan(sv.plan_statement(1, sql), FakeReader({"t": {"name": same}})).verification
        == codes.VERIFY_PRESENT_SAME
    )
    other = col("varchar(60)", nullable=False, default="x", comment="nombre")
    result = sv.verify_plan(sv.plan_statement(1, sql), FakeReader({"t": {"name": other}}))
    assert result.verification == codes.VERIFY_PRESENT_DIFFERENT
    assert [d.field for d in result.differences] == ["type"]


def test_modify_con_decimal_no_confunde_la_coma_del_tipo_con_dos_acciones():
    [obj] = sv.plan_statement(1, "ALTER TABLE t MODIFY c decimal(10, 2) NULL").objects
    assert obj.column.type_norm == "decimal(10,2)" and obj.column.nullable is True


def test_modify_con_tipo_sin_signo_y_posicion_ignora_la_posicion():
    plan = sv.plan_statement(1, "ALTER TABLE t MODIFY COLUMN n bigint(20) unsigned NOT NULL AFTER id")
    [obj] = plan.objects
    assert obj.column.type_norm == "bigint unsigned"
    assert (
        sv.verify_plan(plan, FakeReader({"t": {"n": col("bigint unsigned", nullable=False)}})).verification
        == codes.VERIFY_PRESENT_SAME
    )


def test_add_index_y_add_unique_key():
    [obj] = sv.plan_statement(1, "ALTER TABLE `t` ADD INDEX `idx_a` (`a`, `b`)").objects
    assert (obj.kind, obj.table, obj.name, obj.index_columns, obj.unique) == (
        "index", "t", "idx_a", ("a", "b"), False,
    )
    [uniq] = sv.plan_statement(1, "ALTER TABLE t ADD UNIQUE KEY uk_a (a)").objects
    assert uniq.unique is True
    reader = FakeReader(indexes={"t": {"idx_a": sv.ActualIndex(False, ("a", "b"))}})
    assert (
        sv.verify_plan(sv.plan_statement(1, "ALTER TABLE t ADD INDEX idx_a (a, b)"), reader).verification
        == codes.VERIFY_PRESENT_SAME
    )


def test_add_index_con_longitud_de_prefijo_o_basura_no_se_inventa():
    prefixed = sv.plan_statement(1, "ALTER TABLE t ADD INDEX i (name(10))")
    assert prefixed.objects[0].index_columns == ("name",)
    junk = sv.plan_statement(1, "ALTER TABLE t ADD INDEX i (a; DROP TABLE x)")
    assert junk.not_verifiable_reason == codes.VERIFY_UNSUPPORTED_STATEMENT

