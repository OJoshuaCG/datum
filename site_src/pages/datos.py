"""Movimiento de datos. Fuente: docs/features/database-clone.md, database-export.md,
collation-conversion.md, sql-query-console.md y docs/api-reference.md (operaciones en curso).

Es una página de producto, no documentación: se cuenta el beneficio en lenguaje claro y se dejan
fuera variables de entorno, códigos de error y nombres de parámetros (esos viven en docs/).
"""

from detail import DetailPage, render_detail
from layout import Card, Feature, Page, Shot, T, area, cards, section_head

AREA = area("datos")

FEATURES = (
    Feature(
        "clonado",
        T(
            "Copia una base a otro servidor, incluso a otro motor",
            "Copy a database to another server, even another engine",
        ),
        T(
            "¿Necesitas una copia de producción para pruebas o mover una base de servidor? Eliges el origen y el destino, decides si copias solo la estructura o también los datos, y Datum te muestra el plan completo antes de ejecutar nada. El destino ni siquiera necesita existir todavía.",
            "Need a copy of production for testing, or to move a database to another server? You pick the source and target, decide whether to copy only the structure or the data too, and Datum shows you the full plan before running anything. The target does not even need to exist yet.",
        ),
        (
            T(
                "Eliges tablas sueltas y Datum agrega solo lo que dependen de ellas.",
                "You pick individual tables and Datum adds only what they depend on.",
            ),
            T(
                "Entre MySQL y PostgreSQL copia lo que es compatible y te avisa de lo que no.",
                "Between MySQL and PostgreSQL it copies what is compatible and warns you about what is not.",
            ),
            T(
                "Usa el mecanismo de carga masiva de cada motor, mucho más rápido que fila por fila.",
                "It uses each engine's bulk-loading mechanism, much faster than row by row.",
            ),
        ),
        (),
        Shot(
            "clone-wizard-objects.webp",
            T(
                "Asistente de clonado con la selección de tablas y sus dependencias",
                "Clone wizard with table selection and its dependencies",
            ),
            "/database-clones/nuevo",
        ),
        extra_shots=(
            Shot(
                "database-clone.webp",
                T(
                    "Clon completado con cada paso ejecutado",
                    "A completed clone with every executed step",
                ),
                "/database-clones/1",
            ),
        ),
    ),
    Feature(
        "consistencia",
        T(
            "Copias fieles, y muchas bases de una vez",
            "Faithful copies, and many databases at once",
        ),
        T(
            "Todas las tablas se leen del mismo instante del origen, así que la copia queda coherente aunque la base siga recibiendo cambios mientras tanto. Y si necesitas copiar varias bases entre dos servidores, un lote lo hace con una sola confirmación.",
            "Every table is read from the same moment of the source, so the copy stays consistent even if the database keeps receiving changes meanwhile. And if you need to copy several databases between two servers, a batch does it with a single confirmation.",
        ),
        (
            T(
                "Un lote nunca borra lo que ya hay en el destino.",
                "A batch never wipes what is already on the target.",
            ),
            T(
                "Si algo se interrumpe, te separa lo que se puede reintentar de lo que necesita revisión.",
                "If something is interrupted, it separates what can be retried from what needs review.",
            ),
        ),
        (("25", T("bases por lote", "databases per batch")),),
        Shot(
            "clone-batch.webp",
            T(
                "Lote de clonado de varias bases entre dos servidores",
                "A clone batch of several databases between two servers",
            ),
            "/database-clones/lotes/1",
        ),
    ),
    Feature(
        "exportacion",
        T(
            "Exporta una base en el formato que necesites",
            "Export a database in the format you need",
        ),
        T(
            "Saca la estructura, los datos o ambos en SQL, CSV, JSON o NDJSON, sin modificar el origen. El archivo resultante incluye una verificación de integridad, vive poco tiempo y se descarga una sola vez.",
            "Get the structure, the data or both in SQL, CSV, JSON or NDJSON, without modifying the source. The resulting file includes an integrity check, is short-lived and is downloaded only once.",
        ),
        (
            T(
                "Eliges qué tablas exportar y de cuáles incluir filas.",
                "You choose which tables to export and which ones include rows.",
            ),
            T(
                "Antes de descargar puedes ver tamaño, contenido y si el archivo está completo.",
                "Before downloading you can see the size, contents and whether the file is complete.",
            ),
            T(
                "Descargar datos requiere el rol más alto y confirmar tu contraseña.",
                "Downloading data requires the highest role and confirming your password.",
            ),
        ),
        (
            (
                T("4 formatos", "4 formats"),
                T("SQL, CSV, JSON y NDJSON", "SQL, CSV, JSON and NDJSON"),
            ),
            ("5 GB", T("por exportación", "per export")),
        ),
        Shot(
            "export-options.webp",
            T(
                "Asistente de exportación eligiendo qué exportar",
                "Export wizard choosing what to export",
            ),
            "/database-exports",
        ),
        callout=T(
            "Los datos exportados salen tal cual, sin enmascarar. Por eso cada descarga queda registrada y el módulo completo se puede desactivar si tu política lo pide.",
            "Exported data leaves as is, without masking. That is why every download is recorded and the whole module can be switched off if your policy requires it.",
        ),
        extra_shots=(
            Shot(
                "database-export.webp",
                T(
                    "Primer paso de la exportación: origen y formato",
                    "First export step: source and format",
                ),
                "/database-exports",
            ),
        ),
    ),
    Feature(
        "collation",
        T(
            "Cambia la codificación de una base sin dejar nada atrás",
            "Change a database's encoding without leaving anything behind",
        ),
        T(
            "Migrar una base vieja a utf8mb4 suele dejar tablas, vistas o procedimientos con la codificación anterior. Datum hace el inventario de lo que no coincide, te muestra el plan y convierte todo, incluidos los objetos que normalmente se olvidan.",
            "Migrating an old database to utf8mb4 usually leaves tables, views or procedures with the previous encoding. Datum takes inventory of what does not match, shows you the plan and converts everything, including the objects that usually get forgotten.",
        ),
        (
            T(
                "Ves tabla por tabla cuántas columnas no coinciden.",
                "You see, table by table, how many columns do not match.",
            ),
            T(
                "Puedes convertir todas las bases de un blueprint en un solo lote.",
                "You can convert every database of a blueprint in a single batch.",
            ),
            T(
                "Solo admite combinaciones aprobadas en el catálogo global.",
                "It only accepts combinations approved in the global catalog.",
            ),
        ),
        (),
        Shot(
            "collation-preview.webp",
            T("Vista previa de una conversión de collation", "Preview of a collation conversion"),
            "/collation-conversions",
        ),
        extra_shots=(
            Shot(
                "collation-conversion.webp",
                T(
                    "Inventario de tablas y columnas con otra codificación",
                    "Inventory of tables and columns with another encoding",
                ),
                "/collation-conversions",
            ),
        ),
    ),
    Feature(
        "consola",
        T(
            "Una consola SQL para comprobar que los permisos funcionan",
            "An SQL console to check that permissions work",
        ),
        T(
            "Ejecuta consultas como el usuario de base de datos que elijas y comprueba en la práctica qué puede hacer. Las consultas de lectura no pueden modificar nada aunque se intente; las que escriben te muestran cuántas filas afectarán y piden confirmación.",
            "Run queries as the database user you choose and check in practice what it can do. Read queries cannot modify anything even if they try; write queries show you how many rows they will affect and ask for confirmation.",
        ),
        (
            T(
                "Siempre ves como quién vas a ejecutar antes de hacerlo.",
                "You always see who you will run as before doing it.",
            ),
            T(
                "Las sentencias peligrosas se bloquean aunque se confirmen.",
                "Dangerous statements are blocked even if confirmed.",
            ),
            T(
                "El historial guarda qué se ejecutó, nunca los datos que devolvió.",
                "History keeps what was run, never the data it returned.",
            ),
        ),
        (),
        Shot(
            "sql-console.webp",
            T(
                "Consola SQL con una consulta ejecutada y sus resultados",
                "SQL console with an executed query and its results",
            ),
            "/sql-console",
            dark_image="sql-console-dark.webp",
        ),
        extra_shots=(
            Shot(
                "sql-console-write.webp",
                T(
                    "Confirmación de una escritura con las filas que afectará",
                    "Confirming a write with the rows it will affect",
                ),
                "/sql-console",
            ),
        ),
    ),
    Feature(
        "actividad",
        T("Los trabajos largos, siempre a la vista", "Long-running jobs, always in sight"),
        T(
            "Clonar o exportar una base grande puede tardar. Una barra de actividad te muestra lo que sigue en curso desde cualquier pantalla, para que no tengas que quedarte esperando en una sola.",
            "Cloning or exporting a large database can take a while. An activity bar shows what is still running from any screen, so you do not have to wait on a single one.",
        ),
        (
            T(
                "Avisa si un trabajo lleva demasiado tiempo sin avanzar.",
                "It warns you if a job has gone too long without progress.",
            ),
            T(
                "Cada persona ve solo los trabajos que tiene permiso de ver.",
                "Each person only sees the jobs they are allowed to see.",
            ),
        ),
        (),
        Shot(
            "operations.webp",
            T(
                "Barra de actividad con una clonación en curso",
                "Activity bar with a clone in progress",
            ),
            "/database-clones",
        ),
    ),
)

TOC = {
    "clonado": T("Clonado", "Cloning"),
    "consistencia": T("Lotes", "Batches"),
    "exportacion": T("Exportación", "Export"),
    "collation": T("Codificación", "Encoding"),
    "consola": T("Consola SQL", "SQL console"),
    "actividad": T("Actividad", "Activity"),
}

PATTERN = (
    Card(
        "workflow",
        T("Planear", "Plan"),
        T(
            "Datum revisa el origen y el destino y prepara un plan.",
            "Datum checks the source and target and prepares a plan.",
        ),
    ),
    Card(
        "search",
        T("Previsualizar", "Preview"),
        T(
            "Ves exactamente qué se va a ejecutar antes de que pase.",
            "You see exactly what will run before it happens.",
        ),
        teal=True,
    ),
    Card(
        "check-circle",
        T("Confirmar", "Confirm"),
        T(
            "Escribes el nombre del destino; si el plan cambió, hay que verlo otra vez.",
            "You type the target's name; if the plan changed, you have to review it again.",
        ),
    ),
    Card(
        "activity",
        T("Ejecutar", "Run"),
        T(
            "Corre en segundo plano, con progreso visible y registro del resultado.",
            "It runs in the background, with visible progress and a record of the outcome.",
        ),
        teal=True,
    ),
)


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt"><div class="container">'
        + section_head(
            page,
            T("Un mismo patrón", "One pattern"),
            T(
                "Todo lo que mueve datos pasa por los mismos cuatro pasos",
                "Everything that moves data goes through the same four steps",
            ),
            T(
                "Clonar, exportar y convertir siguen el mismo flujo, así que tu equipo lo aprende una vez.",
                "Cloning, exporting and converting follow the same flow, so your team learns it once.",
            ),
        )
        + cards(page, PATTERN, columns=4)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Clona, exporta y convierte bases con un flujo que nunca te sorprende: primero ves el plan, después confirmas y el trabajo corre en segundo plano. Y una consola SQL para comprobar que los permisos hacen lo que esperas.",
            "Clone, export and convert databases with a flow that never surprises you: first you see the plan, then you confirm and the job runs in the background. Plus an SQL console to check that permissions do what you expect.",
        ),
        Shot(
            "database-clone.webp",
            T(
                "Clon completado entre dos bases con sus pasos",
                "A completed clone between two databases with its steps",
            ),
            "/database-clones/1",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Movimiento de datos · Datum", "Moving data · Datum")
DESCRIPTION = T(
    "Clona bases entre servidores y motores, exporta en cuatro formatos, cambia la codificación sin dejar objetos atrás y comprueba permisos con una consola SQL.",
    "Clone databases across servers and engines, export in four formats, change the encoding without leaving objects behind and check permissions with an SQL console.",
)
