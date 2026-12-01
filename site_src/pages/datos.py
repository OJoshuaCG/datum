"""Movimiento de datos. Fuente: docs/features/database-clone.md, database-export.md,
collation-conversion.md, sql-query-console.md, docs/api-reference.md (operaciones en curso) y
app/core/environments.py para los valores por defecto."""

from detail import DetailPage, render_detail
from layout import Card, Feature, Page, Shot, T, area, cards, section_head

AREA = area("datos")

FEATURES = (
    Feature(
        "clonado",
        T(
            "Clona entre servidores, incluso entre motores",
            "Clone across servers, even across engines",
        ),
        T(
            "Copias la estructura, y si quieres también los datos, de una base a otra en el mismo servidor o en otro, con el mismo motor o con uno distinto. El destino no necesita estar adoptado ni existir todavía, y nada se ejecuta hasta que confirmas el plan que viste.",
            "You copy the structure, and the data if you want, from one database to another on the same server or a different one, on the same engine or another. The target does not need to be adopted or even exist yet, and nothing runs until you confirm the plan you saw.",
        ),
        (
            T(
                "Plan, selección de objetos con su cierre de dependencias, vista previa y ejecución en segundo plano.",
                "Plan, object selection with its dependency closure, preview and background execution.",
            ),
            T(
                "La confirmación ata el nombre del destino a un token del plan y a una huella del origen.",
                "Confirmation binds the target name to a plan token and a source fingerprint.",
            ),
            T(
                "Entre motores distintos copia tablas y vistas cuando puede; lo no portable se omite y se reporta.",
                "Across different engines it copies tables and views when it can; what is not portable is skipped and reported.",
            ),
            T(
                "Copia bulk nativa: <code>COPY FROM STDIN</code> en PostgreSQL y <code>LOAD DATA LOCAL INFILE</code> en MySQL.",
                "Native bulk copy: <code>COPY FROM STDIN</code> on PostgreSQL and <code>LOAD DATA LOCAL INFILE</code> on MySQL.",
            ),
        ),
        (
            ("24 h", T("vida del plan", "plan lifetime")),
            ("1,000", T("filas por lote", "rows per batch")),
            ("1 h", T("timeout de copia masiva", "bulk copy timeout")),
        ),
        Shot(
            "clone-wizard-objects.webp",
            T(
                "Asistente de clonado con la selección de objetos y sus dependencias",
                "Clone wizard with object selection and its dependencies",
            ),
            "/database-clones/nuevo",
        ),
        extra_shots=(
            Shot(
                "database-clone.webp",
                T(
                    "Clon completado con la tabla de pasos ejecutados",
                    "A completed clone with the table of executed steps",
                ),
                "/database-clones/1",
            ),
        ),
    ),
    Feature(
        "consistencia",
        T(
            "Una sola foto del origen, y lotes de bases",
            "One snapshot of the source, and batches of databases",
        ),
        T(
            "Todas las tablas se leen de una sola foto del origen, como <code>mysqldump --single-transaction</code>, para que un padre y su hijo insertados durante el clon no dejen filas huérfanas. Un lote clona N bases entre dos servidores con una sola confirmación.",
            "Every table is read from a single snapshot of the source, like <code>mysqldump --single-transaction</code>, so a parent and child inserted during the clone do not leave orphan rows. A batch clones N databases between two servers with a single confirmation.",
        ),
        (
            T(
                "El lote nunca borra el destino y procesa las bases de a una.",
                "A batch never wipes the target and processes databases one at a time.",
            ),
            T(
                "Se confirma escribiendo el nombre del servidor destino.",
                "It is confirmed by typing the target server's name.",
            ),
            T(
                "Tras un reinicio separa las filas reintentables de las que necesitan intervención.",
                "After a restart it separates retryable rows from those needing intervention.",
            ),
        ),
        (("25", T("bases por lote", "databases per batch")),),
        Shot(
            "clone-batch.webp",
            T(
                "Lote de clonado con varias bases origen y destino",
                "A clone batch with several source and target databases",
            ),
            "/database-clones/lotes/1",
        ),
    ),
    Feature(
        "exportacion",
        T(
            "Exporta en cuatro formatos, con manifiesto y checksum",
            "Export in four formats, with a manifest and checksum",
        ),
        T(
            "Exportas estructura, datos o ambos a un artefacto descargable, con solo lecturas sobre el origen. El artefacto vive poco, se descarga una vez y su manifiesto te dice checksum, tamaño y si está completo sin abrirlo.",
            "You export structure, data or both to a downloadable artifact, with only reads on the source. The artifact is short-lived, downloaded once, and its manifest tells you checksum, size and completeness without opening it.",
        ),
        (
            T(
                "<code>sql</code> (el único ejecutable), <code>csv</code> en zip, <code>json</code> y <code>ndjson</code>.",
                "<code>sql</code> (the only executable one), <code>csv</code> in a zip, <code>json</code> and <code>ndjson</code>.",
            ),
            T(
                "Lectura consistente en REPEATABLE READ de solo lectura.",
                "Consistent read in read-only REPEATABLE READ.",
            ),
            T(
                "Descargar es exclusivo de owner, pide step-up y la intención se audita antes de entregar.",
                "Downloading is owner-only, requires step-up and the intent is audited before delivery.",
            ),
        ),
        (
            ("30 min", T("vida del artefacto", "artifact lifetime")),
            ("5 GiB", T("tamaño máximo", "maximum size")),
            ("2", T("exportaciones simultáneas", "concurrent exports")),
        ),
        Shot(
            "export-options.webp",
            T(
                "Asistente de exportación con la selección de qué exportar",
                "Export wizard choosing what to export",
            ),
            "/database-exports",
        ),
        callout=T(
            "Riesgo declarado: la exportación no enmascara datos. El control compensatorio es la auditoría, y el módulo completo se apaga con <code>EXPORT_ENABLED=False</code>.",
            "Declared risk: export does not mask data. The compensating control is the audit log, and the whole module is switched off with <code>EXPORT_ENABLED=False</code>.",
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
            "Convierte charset y collation sin dejar objetos atrás",
            "Convert charset and collation without leaving objects behind",
        ),
        T(
            "Cambia el charset o la collation de una base y recrea los objetos que se quedaron con la anterior. En MySQL y MariaDB convierte base, tablas, rutinas, triggers, eventos y vistas; en PostgreSQL ajusta columna por columna, porque el encoding de una base no cambia después de crearla.",
            "Change a database's charset or collation and recreate the objects left with the old one. On MySQL and MariaDB it converts the database, tables, routines, triggers, events and views; on PostgreSQL it adjusts column by column, because a database's encoding cannot change after creation.",
        ),
        (
            T(
                "Inventario de lo que no coincide, vista previa del plan y monitor de la ejecución.",
                "An inventory of what does not match, a plan preview and an execution monitor.",
            ),
            T(
                "Lote por blueprint con confirmación reforzada para las bases protegidas.",
                "A per-blueprint batch with reinforced confirmation for protected databases.",
            ),
            T(
                "Solo acepta pares charset/collation habilitados en el catálogo global.",
                "It only accepts charset/collation pairs enabled in the global catalog.",
            ),
        ),
        (("24 h", T("vida del plan", "plan lifetime")),),
        Shot(
            "collation-preview.webp",
            T("Vista previa de una conversión de collation", "Preview of a collation conversion"),
            "/collation-conversions",
        ),
        extra_shots=(
            Shot(
                "collation-conversion.webp",
                T(
                    "Inventario de tablas y columnas con collation distinta",
                    "Inventory of tables and columns with a different collation",
                ),
                "/collation-conversions",
            ),
        ),
    ),
    Feature(
        "consola",
        T("Consola SQL que prueba permisos reales", "An SQL console that tests real permissions"),
        T(
            "Ejecutas SQL como el usuario del motor que elijas, para comprobar qué puede hacer de verdad. Las lecturas corren dentro de una transacción de solo lectura, así que es el motor el que impide que escriban; las escrituras y el DDL piden confirmación, y hay sentencias bloqueadas aunque confirmes.",
            "You run SQL as the engine user you choose, to check what it can really do. Reads run inside a read-only transaction, so the engine itself prevents writes; writes and DDL ask for confirmation, and some statements stay blocked even if you confirm.",
        ),
        (
            T(
                "Identidad: admin, credencial guardada, contraseña al vuelo o <code>SET ROLE</code> en PostgreSQL.",
                "Identity: admin, stored credential, password on the fly or <code>SET ROLE</code> on PostgreSQL.",
            ),
            T(
                "Clasifica con el árbol de sqlglot, no con palabras clave, y ante la duda bloquea.",
                "It classifies with sqlglot's syntax tree, not keywords, and blocks when in doubt.",
            ),
            T(
                "El token de confirmación se ata al SQL, al usuario y a la base.",
                "The confirmation token is bound to the SQL, the user and the database.",
            ),
            T("El historial guarda metadatos, nunca filas.", "History keeps metadata, never rows."),
        ),
        (
            ("1,000", T("filas máximas", "maximum rows")),
            ("30 s", T("timeout por defecto", "default timeout")),
            ("256 KB", T("de SQL", "of SQL")),
        ),
        Shot(
            "sql-console.webp",
            T(
                "Consola SQL con una consulta ejecutada y su tabla de resultados",
                "SQL console with an executed query and its result table",
            ),
            "/sql-console",
            dark_image="sql-console-dark.webp",
        ),
        extra_shots=(
            Shot(
                "sql-console-write.webp",
                T(
                    "Sentencia de escritura esperando confirmación en la consola SQL",
                    "A write statement awaiting confirmation in the SQL console",
                ),
                "/sql-console",
            ),
        ),
    ),
    Feature(
        "actividad",
        T("Los trabajos largos, siempre a la vista", "Long-running jobs, always in sight"),
        T(
            "Una barra de actividad global muestra los trabajos en segundo plano que siguen vivos, en cualquier pantalla: aplicaciones masivas, clones, lotes, exportaciones y conversiones. Cada tipo aparece solo si tienes permiso para verlo.",
            "A global activity bar shows background jobs still running, on any screen: bulk applies, clones, batches, exports and conversions. Each kind only shows up if you are allowed to see it.",
        ),
        (
            T(
                "Un trabajo sin avance por más de 10 minutos se marca como estancado, sin cancelarlo.",
                "A job with no progress for over 10 minutes is flagged as stalled, without cancelling it.",
            ),
            T("Nunca expone tokens, SQL ni errores.", "It never exposes tokens, SQL or errors."),
            T(
                "Consulta cada 5 s con actividad, cada 60 s sin ella, y se pausa con la pestaña oculta.",
                "It polls every 5 s with activity, every 60 s without, and pauses when the tab is hidden.",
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
    "collation": T("Collation", "Collation"),
    "consola": T("Consola SQL", "SQL console"),
    "actividad": T("Actividad", "Activity"),
}

PATTERN = (
    Card(
        "workflow",
        T("Planear", "Plan"),
        T(
            "El servidor resuelve origen y destino y congela un plan con vida limitada.",
            "The server resolves source and target and freezes a time-limited plan.",
        ),
    ),
    Card(
        "search",
        T("Previsualizar", "Preview"),
        T(
            "Ves exactamente qué se va a ejecutar, en el dialecto del destino.",
            "You see exactly what will run, in the target's dialect.",
        ),
        teal=True,
    ),
    Card(
        "check-circle",
        T("Confirmar dos veces", "Confirm twice"),
        T(
            "Nombre del destino más un token atado a ese plan exacto.",
            "The target name plus a token bound to that exact plan.",
        ),
    ),
    Card(
        "activity",
        T("Ejecutar en segundo plano", "Run in the background"),
        T(
            "Con progreso, cancelación y estado final auditado.",
            "With progress, cancellation and an audited final state.",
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
                "Todo lo que mueve datos sigue los mismos cuatro pasos",
                "Everything that moves data follows the same four steps",
            ),
            T(
                "Clonar, exportar y convertir collations comparten el mismo flujo seguro: el servidor es la única fuente de verdad.",
                "Cloning, exporting and converting collations share the same safe flow: the server is the only source of truth.",
            ),
        )
        + cards(page, PATTERN, columns=4)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Clonar, exportar y convertir collations siguen el mismo patrón: planear, previsualizar, confirmar dos veces y ejecutar en segundo plano. La consola SQL ejecuta las lecturas en una transacción de solo lectura y pide confirmación para cualquier escritura.",
            "Cloning, exporting and converting collations follow the same pattern: plan, preview, confirm twice and run in the background. The SQL console runs reads in a read-only transaction and asks for confirmation before any write.",
        ),
        Shot(
            "database-clone.webp",
            T(
                "Clon completado entre dos bases con los pasos ejecutados",
                "A completed clone between two databases with the executed steps",
            ),
            "/database-clones/1",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Movimiento de datos · Datum", "Moving data · Datum")
DESCRIPTION = T(
    "Clonado entre servidores y motores, exportación verificable, conversión de collation y una consola SQL que prueba permisos reales.",
    "Cloning across servers and engines, verifiable export, collation conversion and an SQL console that tests real permissions.",
)
