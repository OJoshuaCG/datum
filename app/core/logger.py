import logging
import traceback

from app.core.context import current_http_identifier
from app.core.environments import APP_NAME, LOGGER_LEVEL, STARTUP_WARNINGS

# Tope por línea. Dokploy (y cualquier agregador) parte o descarta líneas enormes; un SQL de
# migración o un traceback completo pueden pasar de decenas de KB.
MAX_LINE_CHARS = 6000
# Resumen de la excepción cuando NO es ERROR: suele traer el SQL completo (p. ej. el 1064 de
# pymysql), que no sirve para auditar y ensucia.
MAX_EXCEPTION_SUMMARY_CHARS = 300
NO_REQUEST_ID = "-"
NOISY_LIBRARY_LOGGERS = ("sqlglot",)
# uvicorn configura estos loggers con su propio handler y ``propagate=False``; hay que
# desarmarlos para que su salida (p. ej. "Exception in ASGI application") llegue al raíz.
UVICORN_LOGGER_NAMES = ("uvicorn", "uvicorn.error", "uvicorn.access")
# Parte del tope que se reserva al INICIO del mensaje cuando se recorta por el medio; el resto
# se conserva del FINAL, donde un traceback dice qué excepción fue.
HEAD_SHARE_OF_LINE = 0.3


def _to_single_line(text: str) -> str:
    """Escapa los saltos de línea: una línea de log = un evento (Dokploy corta por línea)."""
    return text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"{text[:max_chars]}...[+{omitted} chars]"


def _truncate_keeping_tail(text: str, max_chars: int) -> str:
    """
    Recorta por el MEDIO: conserva el inicio (contexto) y el final.

    Un traceback termina en la línea que nombra la excepción; recortar por el final la perdía
    justo cuando el traceback era largo.
    """
    if len(text) <= max_chars:
        return text
    head_chars = int(max_chars * HEAD_SHARE_OF_LINE)
    tail_chars = max_chars - head_chars
    omitted = len(text) - head_chars - tail_chars
    return f"{text[:head_chars]}...[+{omitted} chars omitted]...{text[-tail_chars:]}"


def escape_quoted_value(text: str) -> str:
    """
    Escapa barras y comillas de un valor que se escribe entre comillas en una línea logfmt.

    Sin esto, texto controlado por el cliente podía cerrar la comilla y fingir tokens como
    `` | rid=X logger=audit level=INFO`` dentro de la línea.
    """
    return text.replace("\\", "\\\\").replace('"', '\\"')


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

        message = _truncate_keeping_tail(_to_single_line(message), MAX_LINE_CHARS)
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


_root_configured = False


def configure_root_logging() -> None:
    """
    Pone ``OneLineFormatter`` en el logger RAÍZ, una sola vez por proceso.

    ``get_logger`` solo cubría los loggers que se pedían por ahí; los de
    ``logging.getLogger(__name__)`` y los de librerías caían al handler por defecto de Python
    (multilínea, sin ``rid`` ni ``level``). Los loggers de ``get_logger`` siguen con
    ``propagate=False``, así que no se duplican. uvicorn (se lanza con ``--no-access-log``)
    instala su propio handler en ``uvicorn``/``uvicorn.error`` ANTES de importar la app: se le
    quita para que "Exception in ASGI application" salga por el mismo formato.
    """
    global _root_configured
    if _root_configured:
        return
    _root_configured = True

    root_logger = logging.getLogger()
    for existing_handler in list(root_logger.handlers):
        root_logger.removeHandler(existing_handler)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(OneLineFormatter())
    root_logger.addHandler(console_handler)
    root_logger.setLevel(LOGGER_LEVEL)

    for uvicorn_logger_name in UVICORN_LOGGER_NAMES:
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    _quiet_noisy_libraries()


configure_root_logging()
for _startup_warning in STARTUP_WARNINGS:
    logging.getLogger("app.core.environments").warning(_startup_warning)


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
