import logging
import traceback

from app.core.context import current_http_identifier
from app.core.environments import APP_NAME, LOGGER_LEVEL

# Tope por línea. Dokploy (y cualquier agregador) parte o descarta líneas enormes; un SQL de
# migración o un traceback completo pueden pasar de decenas de KB.
MAX_LINE_CHARS = 6000
# Resumen de la excepción cuando NO es ERROR: suele traer el SQL completo (p. ej. el 1064 de
# pymysql), que no sirve para auditar y ensucia.
MAX_EXCEPTION_SUMMARY_CHARS = 300
NO_REQUEST_ID = "-"
NOISY_LIBRARY_LOGGERS = ("sqlglot",)


def _to_single_line(text: str) -> str:
    """Escapa los saltos de línea: una línea de log = un evento (Dokploy corta por línea)."""
    return text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"{text[:max_chars]}...[+{omitted} chars]"


class OneLineFormatter(logging.Formatter):
    """
    Formato de una sola línea, sin timestamp propio y con el nivel como token logfmt.

    - Sin ``asctime``: Dokploy ya antepone su propio timestamp ISO a cada línea; duplicarlo
      era la mitad del ruido visual.
    - ``level=<NIVEL>`` al FINAL: Dokploy infiere el nivel por regex sobre la línea y con un
      ``[WARNING]`` al inicio clasificaba mal; el token explícito es filtrable y estable.
    - ``rid=`` sale del ContextVar de la request, así que TODA línea de una request lo lleva
      sin que cada llamada tenga que acordarse de pasarlo.
    - El traceback completo solo aparece en ERROR o superior (escapado en una línea). En
      niveles menores solo se resume el tipo y mensaje, truncado.
    """

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()

        if record.exc_info and record.exc_info[0] is not None:
            exception_type, exception_value, _ = record.exc_info
            if record.levelno >= logging.ERROR:
                full_traceback = "".join(traceback.format_exception(*record.exc_info))
                message = f"{message} | traceback={full_traceback}"
            else:
                summary = _truncate(
                    _to_single_line(str(exception_value)), MAX_EXCEPTION_SUMMARY_CHARS
                )
                message = f"{message} | exc={exception_type.__name__}: {summary}"

        message = _truncate(_to_single_line(message), MAX_LINE_CHARS)
        request_id = current_http_identifier.get() or NO_REQUEST_ID
        return f"{message} | rid={request_id} logger={record.name} level={record.levelname}"


def _quiet_noisy_libraries() -> None:
    """
    ``sqlglot`` avisa en WARNING "Falling back to parsing as a 'Command'" con el SQL completo
    (multilínea) cada vez que ve sintaxis de MariaDB que no modela; el gateway ya maneja ese
    caso. Subirlo a ERROR conserva los errores reales de la librería.
    """
    for library_name in NOISY_LIBRARY_LOGGERS:
        logging.getLogger(library_name).setLevel(logging.ERROR)


def get_logger(
    name: str | None = None, level: str | int | None = None
) -> logging.Logger:
    """
    Obtiene o crea un logger configurado con las opciones del proyecto.

    Args:
        name: Nombre del logger. Si es None, usa APP_NAME.
        level: Nivel de logging. Si es None, usa LOGGER_LEVEL.
               Puede ser un string ("INFO", "WARNING", etc.) o un int (logging.INFO).

    Returns:
        Logger configurado y listo para usar.
    """
    logger_name = name or APP_NAME
    logger_level = level or LOGGER_LEVEL

    logger = logging.getLogger(logger_name)
    logger.setLevel(logger_level)
    logger.propagate = False  # Evita que se duplique en el logger raíz

    # Solo agregar handlers si no existen (evita duplicados)
    if not logger.hasHandlers():
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(OneLineFormatter())
        logger.addHandler(console_handler)

    _quiet_noisy_libraries()
    return logger
