"""
Verificación de las sentencias de una migración contra el esquema REAL de una BD.

Responde, objeto por objeto, a una pregunta que el gateway no podía contestar: ¿lo que esta
sentencia crea YA existe en la base, y con la misma definición? Es lo que separa «reintentar y que
vuelva a fallar con "ya existe"» de «dar la sentencia por hecha». Nace de una deriva real: una
columna creada a mano en una BD hizo fallar el ``ADD COLUMN`` de una versión aplicada en otras 10.

Dos mitades, a propósito separadas:

- **PURA** (este módulo salvo ``MySqlSchemaReader``): partir cada sentencia en objetos esperados
  (``plan_statement``) y compararlos con lo que hay (``verify_plan``). Se prueba sin motor.
- **Lectora** (``MySqlSchemaReader``): UNA consulta de catálogo por tabla, con la conexión que le
  pasan, y solo ``SELECT`` sobre ``INFORMATION_SCHEMA``.

**Honestidad por diseño.** Lo que no se sabe comprobar se dice ``not_verifiable`` con su razón; nunca
se afirma «presente» por defecto. Cada resultado trae ``compared`` y ``not_compared``: «misma
definición» significa «lo comparado coincide», no «el objeto es idéntico». Hoy NO se compara: la
posición de la columna (``AFTER``), índices y claves foráneas de un ``CREATE TABLE``, ni el charset
de tabla. Solo MySQL/MariaDB: en otro motor todo es ``not_verifiable`` (``unsupported_engine``).

**Lo que se ve en la respuesta es esquema, no secretos**: tipos, defaults, comentarios y nombres.
Se recorta cada valor a ``MAX_VALUE_LEN``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

import sqlglot
from sqlglot import exp

from app.models.enums import EngineType
from app.services import migration_recovery_catalog as codes

#: Tope de caracteres de un valor devuelto (default, comentario, definición).
MAX_VALUE_LEN = 200

#: Tope de sentencias que se verifican en una llamada: una versión baseline puede tener cientos.
MAX_STATEMENTS = 200

SUPPORTED_ENGINES = frozenset({EngineType.mysql, EngineType.mariadb})

_INT_TYPES = ("tinyint", "smallint", "mediumint", "int", "integer", "bigint")
_INT_WIDTH_RE = re.compile(r"\b(tinyint|smallint|mediumint|int|integer|bigint)\((\d+)\)")
_IDENT = r"`?([A-Za-z0-9_$]+)`?"
_MODIFY_RE = re.compile(
    rf"^\s*ALTER\s+TABLE\s+{_IDENT}\s+MODIFY\s+(?:COLUMN\s+)?{_IDENT}\s+(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_TRAILING_CLAUSE_RE = re.compile(r",\s*(?:ALGORITHM|LOCK)\s*=\s*\w+\s*$", re.IGNORECASE)


# --------------------------------------------------------------------------- #
# Modelo                                                                       #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ColumnSpec:
    """Lo que la sentencia DICE de una columna. ``None`` = la sentencia no lo especifica y NO se
    compara (comparar contra un default implícito del motor daría falsos «distinto»)."""

    name: str
    type_norm: str
    nullable: bool | None = None
    default_specified: bool = False
    default: str | None = None
    comment: str | None = None
    collation: str | None = None


@dataclass(frozen=True)
class ExpectedObject:
    kind: Literal["column", "table", "index"]
    table: str
    name: str
    column: ColumnSpec | None = None
    columns: tuple[ColumnSpec, ...] = ()
    index_columns: tuple[str, ...] = ()
    unique: bool = False


@dataclass(frozen=True)
class StatementPlan:
    seq: int
    sql_preview: str
    objects: tuple[ExpectedObject, ...] = ()
    #: Razón (código cerrado de ``migration_recovery_catalog``) si no se sabe comprobar.
    not_verifiable_reason: str | None = None


@dataclass(frozen=True)
class ActualColumn:
    type_norm: str
    nullable: bool
    default: str | None
    comment: str
    collation: str | None


@dataclass(frozen=True)
class ActualIndex:
    unique: bool
    columns: tuple[str, ...]


@dataclass(frozen=True)
class Difference:
    object: str
    field: str
    expected: str
    actual: str


@dataclass
class StatementVerification:
    seq: int
    sql_preview: str
    verification: str
    objects: list[str] = field(default_factory=list)
    differences: list[Difference] = field(default_factory=list)
    compared: list[str] = field(default_factory=list)
    not_compared: list[str] = field(default_factory=list)
    reason: str | None = None


class SchemaReader(Protocol):
    """Lo mínimo que la verificación le pide al esquema real."""

    def columns(self, table: str) -> dict[str, ActualColumn]: ...

    def indexes(self, table: str) -> dict[str, ActualIndex]: ...


# --------------------------------------------------------------------------- #
# Normalización                                                                #
# --------------------------------------------------------------------------- #
def _clip(value: object) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= MAX_VALUE_LEN else text[: MAX_VALUE_LEN - 1] + "…"


def normalize_type(raw: str) -> str:
    """Tipo canónico comparable entre lo que escribe la sentencia y lo que reporta el motor.

    MySQL 8.0.19+ ya no muestra el ancho de los enteros (salvo ``tinyint(1)``), MariaDB sí: se
    descarta el ancho salvo ``tinyint(1)``. Minúsculas, sin espacios tras las comas (en un ``ENUM``
    las comas separan valores) y ``bool``/``boolean`` equivalen a ``tinyint(1)``.
    """
    text = re.sub(r"\s+", " ", raw.strip().lower())
    text = re.sub(r",\s+", ",", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r"\b(bool|boolean)\b", "tinyint(1)", text)
    text = re.sub(r"\binteger\b", "int", text)

    def _width(match: re.Match[str]) -> str:
        base, width = match.group(1), match.group(2)
        return f"{base}(1)" if base == "tinyint" and width == "1" else base

    return _INT_WIDTH_RE.sub(_width, text)


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1].replace("''", "'")
    return text


def normalize_default(value: str | None) -> str | None:
    """Default comparable. ``NULL`` (literal) y ausencia son lo mismo; sin comillas externas y sin
    los paréntesis vacíos de una función (``current_timestamp()`` ≡ ``current_timestamp``)."""
    if value is None:
        return None
    text = _unquote(str(value)).strip()
    if text.upper() == "NULL":
        return None
    if re.fullmatch(r"[A-Za-z_]+\(\)", text):
        return text[:-2].lower()
    return text


# --------------------------------------------------------------------------- #
# Plan: de sentencia SQL a objetos esperados                                   #
# --------------------------------------------------------------------------- #
def _not_verifiable(seq: int, sql: str, reason: str) -> StatementPlan:
    return StatementPlan(seq=seq, sql_preview=_clip(sql.strip()), not_verifiable_reason=reason)


def _column_from_def(node: exp.ColumnDef) -> ColumnSpec:
    kind = node.args.get("kind")
    nullable: bool | None = None
    default_specified = False
    default: str | None = None
    comment: str | None = None
    collation: str | None = None
    for constraint in node.args.get("constraints") or []:
        spec = constraint.args.get("kind")
        if isinstance(spec, exp.NotNullColumnConstraint):
            nullable = bool(spec.args.get("allow_null"))
        elif isinstance(spec, exp.DefaultColumnConstraint):
            default_specified = True
            this = spec.this
            default = _unquote(this.sql("mysql")) if this is not None else None
        elif isinstance(spec, exp.CommentColumnConstraint):
            comment = _unquote(spec.this.sql("mysql")) if spec.this is not None else None
        elif isinstance(spec, exp.CollateColumnConstraint):
            collation = spec.this.name if spec.this is not None else None
    return ColumnSpec(
        name=node.name,
        type_norm=normalize_type(kind.sql("mysql")) if kind is not None else "",
        nullable=nullable,
        default_specified=default_specified,
        default=normalize_default(default) if default_specified else None,
        comment=comment,
        collation=collation.lower() if collation else None,
    )


def _split_enum_values(body: str) -> list[str] | None:
    """Valores de un ``ENUM('a','b')`` respetando ``''`` dentro de un literal; ``None`` si el
    texto no es una lista de literales bien formada."""
    values: list[str] = []
    i, n = 0, len(body)
    while i < n:
        while i < n and body[i] in " ,":
            i += 1
        if i >= n:
            break
        if body[i] != "'":
            return None
        i += 1
        chunk: list[str] = []
        while i < n:
            if body[i] == "'":
                if i + 1 < n and body[i + 1] == "'":
                    chunk.append("'")
                    i += 2
                    continue
                break
            chunk.append(body[i])
            i += 1
        else:
            return None
        values.append("".join(chunk))
        i += 1
    return values


_ADD_INDEX_RE = re.compile(
    rf"^\s*ALTER\s+TABLE\s+{_IDENT}\s+ADD\s+(UNIQUE\s+)?(?:INDEX|KEY)\s+{_IDENT}\s*\(((?:[^()]|\([^()]*\))*)\)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_TYPE_RE = re.compile(
    r"^([A-Za-z]+(?:\s*\([^)]*\))?(?:\s+(?:unsigned|signed|zerofill))*)\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_DEFAULT_RE = re.compile(r"(?is)\bdefault\s+('(?:[^']|'')*'|[\w.+-]+(?:\(\))?)")
_COMMENT_RE = re.compile(r"(?is)\bcomment\s+'((?:[^']|'')*)'")
_COLLATE_RE = re.compile(r"(?i)\bcollate\s+(\w+)")
_QUOTED_RE = re.compile(r"'(?:[^']|'')*'")


def _has_top_level_comma(text: str) -> bool:
    """¿Hay una coma fuera de literales y de paréntesis? (varias acciones en un mismo ALTER)."""
    depth = 0
    for char in _QUOTED_RE.sub("''", text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            return True
    return False


def _column_spec_from_tail(name: str, type_norm: str, tail: str) -> ColumnSpec:
    """Lo que dice la cola de un ``MODIFY`` tras el tipo: nulabilidad, default, comentario, collation.
    ``AFTER``/``FIRST`` y el resto se ignoran (la posición no se compara)."""
    nullable: bool | None = None
    if re.search(r"(?i)\bnot\s+null\b", tail):
        nullable = False
    elif re.search(r"(?i)\bnull\b", tail):
        nullable = True
    default = _DEFAULT_RE.search(tail)
    comment = _COMMENT_RE.search(tail)
    collate = _COLLATE_RE.search(tail)
    return ColumnSpec(
        name=name,
        type_norm=type_norm,
        nullable=nullable,
        default_specified=default is not None,
        default=normalize_default(default.group(1)) if default else None,
        comment=comment.group(1).replace("''", "'") if comment else None,
        collation=collate.group(1).lower() if collate else None,
    )


def _plan_modify(seq: int, sql: str, table: str, column: str, rest: str) -> StatementPlan:
    """``MODIFY [COLUMN] c <definición>``: sqlglot lo degrada a ``Command`` con un ``ENUM`` o con
    ``ALGORITHM``, así que se lee a mano y SOLO se acepta lo que se puede afirmar: una sola acción
    con un tipo reconocible. En un ``ENUM`` el tipo es la lista de valores en su orden."""
    text = rest
    while _TRAILING_CLAUSE_RE.search(text):
        text = _TRAILING_CLAUSE_RE.sub("", text)
    unsupported = _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
    if _has_top_level_comma(text):
        return unsupported
    enum = re.match(r"(?is)^enum\s*\((.*?)\)\s*(.*)$", text)
    if enum:
        values = _split_enum_values(enum.group(1))
        if values is None:
            return unsupported
        type_norm = "enum(" + ",".join("'" + v.replace("'", "''") + "'" for v in values) + ")"
        tail = enum.group(2)
    else:
        typed = _TYPE_RE.match(text)
        if not typed:
            return unsupported
        type_norm = normalize_type(typed.group(1))
        tail = typed.group(2)
    spec = _column_spec_from_tail(column, type_norm, tail)
    return StatementPlan(
        seq=seq,
        sql_preview=_clip(sql.strip()),
        objects=(ExpectedObject(kind="column", table=table, name=column, column=spec),),
    )


def _plan_add_index(seq: int, sql: str, match: re.Match[str]) -> StatementPlan:
    table, unique, name, raw_cols = match.groups()
    cols = tuple(
        part.strip().strip("`").split("(")[0].strip("`").strip()
        for part in raw_cols.split(",")
        if part.strip()
    )
    if not cols or not all(re.fullmatch(r"[A-Za-z0-9_$]+", c) for c in cols):
        return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
    return StatementPlan(
        seq=seq,
        sql_preview=_clip(sql.strip()),
        objects=(
            ExpectedObject(
                kind="index", table=table, name=name, index_columns=cols, unique=bool(unique)
            ),
        ),
    )


def plan_statement(seq: int, sql: str) -> StatementPlan:
    """Objetos que ``sql`` espera encontrar creados, o la razón por la que no se sabe comprobar."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)

    modify = _MODIFY_RE.match(text)
    if modify:
        return _plan_modify(seq, sql, modify.group(1), modify.group(2), modify.group(3))
    add_index = _ADD_INDEX_RE.match(text)
    if add_index:
        return _plan_add_index(seq, sql, add_index)

    try:
        node = sqlglot.parse_one(text, read="mysql")
    except Exception:  # noqa: BLE001 — sqlglot lanza varios tipos; no importa cuál
        return _not_verifiable(seq, sql, codes.VERIFY_PARSE_ERROR)

    if isinstance(node, exp.Alter) and node.args.get("kind") == "TABLE":
        table = node.this
        if not isinstance(table, exp.Table) or table.args.get("db"):
            return _not_verifiable(seq, sql, codes.VERIFY_SCHEMA_QUALIFIED)
        objects: list[ExpectedObject] = []
        for action in node.args.get("actions") or []:
            if not isinstance(action, exp.ColumnDef):
                return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
            spec = _column_from_def(action)
            objects.append(
                ExpectedObject(kind="column", table=table.name, name=spec.name, column=spec)
            )
        if not objects:
            return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
        return StatementPlan(seq=seq, sql_preview=_clip(text), objects=tuple(objects))

    if isinstance(node, exp.Create) and node.args.get("kind") == "TABLE":
        schema = node.this
        table = schema.this if isinstance(schema, exp.Schema) else None
        if not isinstance(table, exp.Table):
            return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
        if table.args.get("db"):
            return _not_verifiable(seq, sql, codes.VERIFY_SCHEMA_QUALIFIED)
        columns = tuple(
            _column_from_def(e) for e in schema.expressions if isinstance(e, exp.ColumnDef)
        )
        if not columns:
            return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
        return StatementPlan(
            seq=seq,
            sql_preview=_clip(text),
            objects=(
                ExpectedObject(kind="table", table=table.name, name=table.name, columns=columns),
            ),
        )

    if isinstance(node, exp.Create) and node.args.get("kind") == "INDEX":
        index = node.this
        table = index.args.get("table") if isinstance(index, exp.Index) else None
        if not isinstance(table, exp.Table) or table.args.get("db"):
            return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
        params = index.args.get("params")
        cols = tuple(
            c.this.name if isinstance(c, exp.Ordered) else c.name
            for c in (params.args.get("columns") if params is not None else None) or []
        )
        if not index.name or not cols or not all(cols):
            return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)
        return StatementPlan(
            seq=seq,
            sql_preview=_clip(text),
            objects=(
                ExpectedObject(
                    kind="index",
                    table=table.name,
                    name=index.name,
                    index_columns=cols,
                    unique=bool(node.args.get("unique")),
                ),
            ),
        )

    return _not_verifiable(seq, sql, codes.VERIFY_UNSUPPORTED_STATEMENT)


# --------------------------------------------------------------------------- #
# Comparación                                                                  #
# --------------------------------------------------------------------------- #
def _compare_column(
    label: str, expected: ColumnSpec, actual: ActualColumn
) -> tuple[list[Difference], list[str]]:
    diffs: list[Difference] = []
    compared = ["type"]
    if expected.type_norm != actual.type_norm:
        diffs.append(Difference(label, "type", _clip(expected.type_norm), _clip(actual.type_norm)))
    if expected.nullable is not None:
        compared.append("nullable")
        if expected.nullable != actual.nullable:
            diffs.append(
                Difference(
                    label,
                    "nullable",
                    "NULL" if expected.nullable else "NOT NULL",
                    "NULL" if actual.nullable else "NOT NULL",
                )
            )
    if expected.default_specified:
        compared.append("default")
        if expected.default != normalize_default(actual.default):
            diffs.append(
                Difference(
                    label,
                    "default",
                    _clip(expected.default),
                    _clip(normalize_default(actual.default)),
                )
            )
    if expected.comment is not None:
        compared.append("comment")
        if expected.comment != actual.comment:
            diffs.append(Difference(label, "comment", _clip(expected.comment), _clip(actual.comment)))
    if expected.collation is not None:
        compared.append("collation")
        if expected.collation != (actual.collation or "").lower():
            diffs.append(
                Difference(label, "collation", expected.collation, _clip(actual.collation or ""))
            )
    return diffs, compared


def _verify_object(
    obj: ExpectedObject, reader: SchemaReader
) -> tuple[str, list[Difference], list[str], list[str]]:
    """``(veredicto, diferencias, comparado, no_comparado)`` de UN objeto."""
    if obj.kind in ("column", "table"):
        actual_columns = reader.columns(obj.table)
        if not actual_columns:
            return codes.VERIFY_MISSING, [], [], []
        if obj.kind == "column":
            assert obj.column is not None
            actual = actual_columns.get(obj.column.name)
            if actual is None:
                return codes.VERIFY_MISSING, [], [], []
            diffs, compared = _compare_column(f"{obj.table}.{obj.name}", obj.column, actual)
            return (
                codes.VERIFY_PRESENT_DIFFERENT if diffs else codes.VERIFY_PRESENT_SAME,
                diffs,
                compared,
                ["position"],
            )
        diffs = []
        compared: list[str] = ["columns"]
        for column in obj.columns:
            actual = actual_columns.get(column.name)
            label = f"{obj.table}.{column.name}"
            if actual is None:
                diffs.append(Difference(label, "column", "present", "missing"))
                continue
            column_diffs, column_compared = _compare_column(label, column, actual)
            diffs.extend(column_diffs)
            compared.extend(f for f in column_compared if f not in compared)
        return (
            codes.VERIFY_PRESENT_DIFFERENT if diffs else codes.VERIFY_PRESENT_SAME,
            diffs,
            compared,
            ["indexes", "foreign_keys", "table_options"],
        )

    actual_indexes = reader.indexes(obj.table)
    actual_index = actual_indexes.get(obj.name)
    if actual_index is None:
        return codes.VERIFY_MISSING, [], [], []
    label = f"{obj.table}.{obj.name}"
    diffs = []
    if actual_index.columns != obj.index_columns:
        diffs.append(
            Difference(
                label, "columns", ",".join(obj.index_columns), ",".join(actual_index.columns)
            )
        )
    if actual_index.unique != obj.unique:
        diffs.append(
            Difference(
                label,
                "unique",
                "UNIQUE" if obj.unique else "no único",
                "UNIQUE" if actual_index.unique else "no único",
            )
        )
    return (
        codes.VERIFY_PRESENT_DIFFERENT if diffs else codes.VERIFY_PRESENT_SAME,
        diffs,
        ["columns", "unique"],
        [],
    )


def verify_plan(plan: StatementPlan, reader: SchemaReader) -> StatementVerification:
    """Veredicto de una sentencia contra el esquema real.

    Precedencia: todo ``present_same`` → ``present_same``; todo ``missing`` → ``missing``; cualquier
    otra mezcla (incluida una sentencia de varias acciones a medias) → ``present_different``, que es
    la lectura segura: no se puede dar por hecha ni reintentar sin mirar.
    """
    if plan.not_verifiable_reason:
        return StatementVerification(
            seq=plan.seq,
            sql_preview=plan.sql_preview,
            verification=codes.VERIFY_NOT_VERIFIABLE,
            reason=plan.not_verifiable_reason,
        )
    verdicts: list[str] = []
    differences: list[Difference] = []
    compared: list[str] = []
    not_compared: list[str] = []
    for obj in plan.objects:
        verdict, diffs, comp, not_comp = _verify_object(obj, reader)
        verdicts.append(verdict)
        differences.extend(diffs)
        compared.extend(f for f in comp if f not in compared)
        not_compared.extend(f for f in not_comp if f not in not_compared)
    if all(v == codes.VERIFY_PRESENT_SAME for v in verdicts):
        overall = codes.VERIFY_PRESENT_SAME
    elif all(v == codes.VERIFY_MISSING for v in verdicts):
        overall = codes.VERIFY_MISSING
    else:
        overall = codes.VERIFY_PRESENT_DIFFERENT
    return StatementVerification(
        seq=plan.seq,
        sql_preview=plan.sql_preview,
        verification=overall,
        objects=[f"{o.table}.{o.name}" if o.kind != "table" else o.table for o in plan.objects],
        differences=differences,
        compared=compared,
        not_compared=not_compared,
    )


def verify_statements(
    statements: list[str], engine: EngineType, reader: SchemaReader | None
) -> list[StatementVerification]:
    """Verifica las sentencias numeradas (1-based, el índice del checkpoint)."""
    supported = engine in SUPPORTED_ENGINES and reader is not None
    results: list[StatementVerification] = []
    for seq, sql in enumerate(statements[:MAX_STATEMENTS], start=1):
        if not supported:
            results.append(
                StatementVerification(
                    seq=seq,
                    sql_preview=_clip(sql.strip()),
                    verification=codes.VERIFY_NOT_VERIFIABLE,
                    reason=codes.VERIFY_UNSUPPORTED_ENGINE,
                )
            )
            continue
        results.append(verify_plan(plan_statement(seq, sql), reader))  # type: ignore[arg-type]
    return results


# --------------------------------------------------------------------------- #
# Lector real (MySQL/MariaDB)                                                  #
# --------------------------------------------------------------------------- #
_COLUMNS_SQL = (
    "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, COLLATION_NAME, COLUMN_COMMENT "
    "FROM INFORMATION_SCHEMA.COLUMNS "
    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table"
)
_INDEXES_SQL = (
    "SELECT INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME "
    "FROM INFORMATION_SCHEMA.STATISTICS "
    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table "
    "ORDER BY INDEX_NAME, SEQ_IN_INDEX"
)


class MySqlSchemaReader:
    """Lee ``INFORMATION_SCHEMA`` de la base de la conexión. Una consulta por tabla y solo
    ``SELECT`` con parámetros enlazados: el nombre de tabla viene de SQL de blueprint y nunca se
    concatena. Memoiza por tabla dentro de una verificación."""

    def __init__(self, connection) -> None:
        self._conn = connection
        self._columns: dict[str, dict[str, ActualColumn]] = {}
        self._indexes: dict[str, dict[str, ActualIndex]] = {}

    def columns(self, table: str) -> dict[str, ActualColumn]:
        if table not in self._columns:
            from sqlalchemy import text

            rows = self._conn.execute(text(_COLUMNS_SQL), {"table": table}).fetchall()
            self._columns[table] = {
                str(row[0]): ActualColumn(
                    type_norm=normalize_type(str(row[1])),
                    nullable=str(row[2]).upper() == "YES",
                    default=None if row[3] is None else str(row[3]),
                    comment="" if row[5] is None else str(row[5]),
                    collation=None if row[4] is None else str(row[4]),
                )
                for row in rows
            }
        return self._columns[table]

    def indexes(self, table: str) -> dict[str, ActualIndex]:
        if table not in self._indexes:
            from sqlalchemy import text

            rows = self._conn.execute(text(_INDEXES_SQL), {"table": table}).fetchall()
            grouped: dict[str, tuple[bool, list[str]]] = {}
            for name, non_unique, _seq, column in rows:
                unique, cols = grouped.setdefault(str(name), (int(non_unique) == 0, []))
                cols.append(str(column))
            self._indexes[table] = {
                name: ActualIndex(unique=unique, columns=tuple(cols))
                for name, (unique, cols) in grouped.items()
            }
        return self._indexes[table]
