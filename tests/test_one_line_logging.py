"""
Formato de logs de una línea (plan 17): sin timestamp propio, ``rid=`` y ``level=`` como tokens,
saltos de línea escapados, traceback completo solo en ERROR, errores del cliente en INFO y
silencio de sqlglot sin ocultar sus errores reales.
"""

import asyncio
import logging

from starlette.requests import Request

import app.exceptions.HandlerExceptions as handlers
from app.core.context import current_http_identifier
from app.core.logger import MAX_LINE_CHARS, OneLineFormatter, get_logger
from app.exceptions import AppHttpException


class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(OneLineFormatter())
        self.lines: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append((record.levelname, self.format(record)))


def _capture(logger_name: str) -> _ListHandler:
    logger = get_logger(logger_name)
    handler = _ListHandler()
    logger.addHandler(handler)
    return handler


def _request() -> Request:
    return Request(
        {"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b""}
    )


def test_line_has_request_id_and_level_tokens_and_no_timestamp():
    handler = _capture("test.format.tokens")
    current_http_identifier.set("abc123")
    get_logger("test.format.tokens").info("hola")
    _, line = handler.lines[0]
    assert line == "hola | rid=abc123 logger=test.format.tokens level=INFO"


def test_multiline_message_is_escaped_to_one_line():
    handler = _capture("test.format.multiline")
    get_logger("test.format.multiline").info("CREATE TABLE x (\n  id INT\n)")
    _, line = handler.lines[0]
    assert "\n" not in line
    assert "CREATE TABLE x (\\n  id INT\\n)" in line


def test_traceback_only_at_error_level():
    handler = _capture("test.format.traceback")
    logger = get_logger("test.format.traceback")
    try:
        raise ValueError("boom\nsegunda linea")
    except ValueError:
        logger.warning("fallo suave", exc_info=True)
        logger.error("fallo duro", exc_info=True)
    warning_line = handler.lines[0][1]
    error_line = handler.lines[1][1]
    assert "exc=ValueError: boom\\nsegunda linea" in warning_line
    assert "traceback=" not in warning_line
    assert "traceback=Traceback" in error_line
    assert "\n" not in warning_line and "\n" not in error_line


def test_very_long_message_is_truncated():
    handler = _capture("test.format.long")
    get_logger("test.format.long").info("x" * (MAX_LINE_CHARS * 2))
    assert "...[+" in handler.lines[0][1]


def test_sqlglot_warnings_are_silenced_but_errors_survive():
    get_logger("test.format.sqlglot")  # configurar los loggers ruidosos
    sqlglot_logger = logging.getLogger("sqlglot")
    assert not sqlglot_logger.isEnabledFor(logging.WARNING)
    assert sqlglot_logger.isEnabledFor(logging.ERROR)


def test_client_errors_log_at_info_without_code_location(monkeypatch):
    monkeypatch.setattr(handlers, "LOGGER_EXCEPTIONS_ENABLED", True)
    handler = _capture(handlers.logger.name)
    asyncio.run(
        handlers.app_exception_handler(
            _request(), AppHttpException("No autenticado.", 401)
        )
    )
    level, line = handler.lines[-1]
    assert level == "INFO"
    assert "status=401" in line
    assert "at=" not in line and "Loc" not in line


def test_server_errors_log_at_error_with_location_and_masked_context(monkeypatch):
    monkeypatch.setattr(handlers, "LOGGER_EXCEPTIONS_ENABLED", True)
    handler = _capture(handlers.logger.name)
    asyncio.run(
        handlers.app_exception_handler(
            _request(),
            AppHttpException("Falló", 500, {"password": "s3cret", "server_id": 7}),
        )
    )
    level, line = handler.lines[-1]
    assert level == "ERROR"
    assert " at=" in line
    assert "s3cret" not in line
    assert "'server_id': 7" in line


def test_audit_line_has_fixed_filterable_format_and_no_detail(monkeypatch):
    from app.services import audit

    entry = audit._build(
        "database.drop",
        status="success",
        admin={"id": 1, "username": "ana lopez"},
        target_type="managed_database",
        target_id=42,
        server_id=3,
        touched_engine=True,
        detail="contiene s3cret",
        grantee=None,
        privilege=None,
        object_level=None,
        object_name="dev_db",
        with_grant_option=None,
        grantor=None,
    )
    line = audit._format_audit_line(entry)
    assert line.startswith("AUDIT action=database.drop status=success actor=ana_lopez")
    assert "target=managed_database:42" in line
    assert "server=3" in line
    assert "s3cret" not in line
