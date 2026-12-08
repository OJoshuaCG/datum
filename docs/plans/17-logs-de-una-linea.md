# Plan 17 — Logs de una línea, filtrables y auditables

Problema: los logs en Dokploy eran difíciles de leer y de auditar (doble timestamp, un 401 normal
como WARNING con ubicación de código, SQL multilínea de sqlglot, tracebacks de varias líneas).

## Qué se copia de omnicanal-api y qué se mejora

Copiado (solo leído, omnicanal no se tocó): un formateador propio centralizado; request id en
cada línea; nivel como dato explícito; enmascarado de campos sensibles; separar errores esperados
del cliente de los errores reales.

Mejorado respecto de lo que Datum tenía: el request id se inyecta **desde el formatter** (ContextVar),
no lo pone cada llamada; el traceback va escapado en **una** línea y solo en ERROR; los eventos de
auditoría tienen formato fijo propio.

## Decisiones

- **Sin timestamp propio.** Dokploy ya antepone el suyo (ISO, con milisegundos): el `asctime` lo duplicaba.
- **`level=<NIVEL>` al final de la línea** (logfmt) y `rid=` / `logger=`: filtrable por texto y Dokploy
  clasifica el nivel por ese token en vez de adivinar.
- **Una línea = un evento**: `\n` escapado como `\\n`, tope de 6000 caracteres; el resumen de una
  excepción fuera de ERROR se corta a 300 (suele traer el SQL entero).
- **Errores del cliente (401/403/404/4xx, validación 422) → INFO**, sin `Loc`. 429 → WARNING.
  5xx → ERROR con `at=archivo:función:línea` y contexto enmascarado. El middleware ya no emite la
  línea `Error:` para 4xx (duplicaba `Response`).
- **Migración fallida → ERROR** con traceback completo en una línea (es lo que alguien debe mirar).
- **sqlglot → ERROR** (sus WARNING de "Falling back to parsing as a 'Command'" son esperados); los
  errores reales de la librería siguen saliendo.
- **Auditoría**: línea `AUDIT action= status= actor= actor_type= target=tipo:id server= object= ip=`
  con logger `audit`, emitida solo después de que la fila se persiste. Nunca lleva `detail` ni credenciales.
- El handler de excepciones tenía `get_logger(level="WARNING")` sobre el mismo nombre que el
  middleware: cada uno le pisaba el nivel al otro. Ahora usa su propio logger.
- Sin dependencias nuevas; sin variables de entorno nuevas.

## Antes / después

```
Antes: 2026-12-04 23:09:05,256 [WARNING] bc95221be1207928 | Exception: AppHttpException | Message: No autenticado. | Status Code: 401 | Context: None | Loc: {'file': 'app/core/auth.py', ...}
Después: event=http_error status=401 code=None type=AppHttpException msg="No autenticado." | rid=bc95221be1207928 logger=app.exceptions.HandlerExceptions level=INFO

Antes: WARNING:sqlglot:'SET STATEMENT lock_wait_timeout = 5 FOR\nCREATE TABLE ...' contains unsupported syntax. Falling back to parsing as a 'Command'.   (3 líneas)
Después: (no se emite)

Después: AUDIT action=database.drop status=success actor=ana target=managed_database:42 server=3 object=dev_db ip=10.0.0.5 | rid=… logger=audit level=INFO
Después: event=unhandled_exception status=500 type=KeyError at=app/x.py:f:10 | traceback=Traceback (most recent call last):\n  File ... | rid=… level=ERROR
```

## Pruebas

`tests/test_one_line_logging.py` (formato, escape, traceback solo en ERROR, truncado, sqlglot, 4xx INFO,
5xx ERROR con contexto enmascarado, línea AUDIT) y `tests/test_logger_middleware.py` ajustado (4xx ya no
genera línea `Error:`).

## Sin verificar

Salida real en Dokploy (cómo clasifica el nivel); el frontend/dashboards que filtraran por `[WARNING]`.
