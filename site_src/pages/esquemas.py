"""Esquemas y versiones. Fuente: docs/features/model-migrations.md, projects.md,
adoption-reconcile-snapshot.md, schema-comparison.md, release-channels.md, environments.md y
docs/development/decisiones-e-incidentes.md."""

from detail import DetailPage, render_detail
from layout import Feature, Page, Shot, T, area, section_head, timeline

AREA = area("esquemas")

FEATURES = (
    Feature(
        "blueprints",
        T(
            "Blueprints: la plantilla que comparten muchas bases",
            "Blueprints: the template many databases share",
        ),
        T(
            "Un blueprint es el esquema versionado de un tipo de base, que replican N bases gestionadas. Los proyectos agrupan blueprints de una misma iniciativa sin tocar ningún motor, y borrar uno nunca arrastra al otro.",
            "A blueprint is the versioned schema of a kind of database, replicated by N managed databases. Projects group blueprints of the same initiative without touching any engine, and deleting one never drags the other along.",
        ),
        (
            T(
                "Relación N:M entre proyectos y blueprints.",
                "Many-to-many relation between projects and blueprints.",
            ),
            T(
                "El slug nombra la tabla de versión dentro de cada base, así que se renombra con su propia vista previa.",
                "The slug names the version table inside each database, so it is renamed with its own preview.",
            ),
            T(
                "Crear o editar un blueprint no abre ninguna conexión a un motor.",
                "Creating or editing a blueprint opens no engine connection.",
            ),
        ),
        (),
        Shot(
            "blueprints.webp",
            T(
                "Listado de blueprints con su versión actual",
                "List of blueprints with their current version",
            ),
            "/database-models",
        ),
        extra_shots=(
            Shot(
                "project-detail.webp",
                T(
                    "Proyecto con los blueprints que agrupa",
                    "A project with the blueprints it groups",
                ),
                "/projects/1",
            ),
        ),
    ),
    Feature(
        "versiones",
        T(
            "Escribe en estilo MySQL; Datum lo traduce a PostgreSQL",
            "Write in MySQL style; Datum translates it to PostgreSQL",
        ),
        T(
            "Cada versión es un delta SQL. Datum lo traduce con sqlglot, te muestra el SQL exacto que correrá en cada motor y te sugiere el rollback para que lo revises. Si la traducción no alcanza, escribes un override por motor.",
            "Each version is an SQL delta. Datum translates it with sqlglot, shows you the exact SQL that will run on each engine and suggests the rollback for you to review. If the translation falls short, you write a per-engine override.",
        ),
        (
            T(
                "Número autoasignado y orden numérico, no alfabético.",
                "Auto-assigned number and numeric, not alphabetical, ordering.",
            ),
            T(
                "Un checksum SHA-256 cubre SQL y versión, y se revalida antes de aplicar.",
                "A SHA-256 checksum covers SQL and version, and is revalidated before applying.",
            ),
            T(
                "Sin un <code>down_sql</code> confirmado, esa versión no se puede revertir.",
                "Without a confirmed <code>down_sql</code>, that version cannot be rolled back.",
            ),
            T(
                "Búsqueda literal dentro del SQL de todas las versiones, sin abrirlas una por una.",
                "Literal search inside every version's SQL, without opening them one by one.",
            ),
        ),
        (
            ("256 KB", T("por campo SQL", "per SQL field")),
            ("4–10", T("dígitos de versión", "version digits")),
        ),
        Shot(
            "migration-new.webp",
            T(
                "Editor de una versión nueva con el SQL del delta",
                "Editor for a new version with the delta's SQL",
            ),
            "/database-models/1/migrations/new",
        ),
        extra_shots=(
            Shot(
                "blueprint-versions.webp",
                T("Lista de versiones de un blueprint", "A blueprint's list of versions"),
                "/database-models/1/migrations?tab=versions",
            ),
        ),
    ),
    Feature(
        "fuente-de-verdad",
        T("La versión vive dentro de cada base", "The version lives inside each database"),
        T(
            "La fuente de verdad no es una planilla ni la base del gateway: es Alembic embebido, que escribe la versión en una tabla propia dentro de cada base gestionada. El gateway guarda además un historial espejo para consultar N bases sin abrir N conexiones.",
            "The source of truth is not a spreadsheet or the gateway's database: it is embedded Alembic, which writes the version to its own table inside each managed database. The gateway also keeps a mirror history to query N databases without opening N connections.",
        ),
        (
            T(
                "Aplicar, revertir y marcar toman un advisory lock por base.",
                "Apply, roll back and stamp take an advisory lock per database.",
            ),
            T(
                "«Contabilidad de versiones» compara, base por base, lo esperado con lo que hay en el motor.",
                "“Version accounting” compares, database by database, what is expected with what the engine has.",
            ),
            T(
                "Si detecta contabilidad huérfana, deshabilita aplicar y revertir en vez de adivinar.",
                "If it detects orphaned accounting, it disables apply and rollback instead of guessing.",
            ),
        ),
        (),
        Shot(
            "blueprint-migrations.webp",
            T(
                "Estado de cada base frente a las versiones de un blueprint",
                "Each database's status against a blueprint's versions",
            ),
            "/database-models/1/migrations",
            dark_image="blueprint-migrations-dark.webp",
        ),
    ),
    Feature(
        "aplicar",
        T("Dry-run, aplicar, revertir y marcar", "Dry run, apply, roll back and stamp"),
        T(
            "Antes de tocar nada ves qué versiones están pendientes y qué las bloquea. Aplicar recorre las versiones en orden hasta la última o hasta una concreta; revertir exige confirmar la versión actual; marcar registra una versión sin ejecutar SQL para bases que ya tienen ese esquema.",
            "Before touching anything you see which versions are pending and what blocks them. Apply walks versions in order up to the latest or a specific one; rollback requires confirming the current version; stamp records a version without running SQL for databases that already have that schema.",
        ),
        (
            T(
                "Si la base no existe en el motor, se detiene antes de tocar nada.",
                "If the database does not exist on the engine, it stops before touching anything.",
            ),
            T(
                "Revertir a una versión anterior falla si algún paso del camino no tiene rollback confirmado.",
                "Rolling back to an earlier version fails if any step on the way has no confirmed rollback.",
            ),
            T(
                "<code>apply-all</code> lleva un blueprint a todas sus bases o a un entorno, y sigue si una falla.",
                "<code>apply-all</code> takes a blueprint to all its databases or one environment, and continues if one fails.",
            ),
            T(
                "Los lotes grandes corren en segundo plano, con un solo job activo por blueprint.",
                "Large batches run in the background, with a single active job per blueprint.",
            ),
        ),
        (
            ("1–100", T("bases por apply-all", "databases per apply-all")),
            ("60 s", T("espera máxima del lock", "maximum lock wait")),
        ),
        Shot(
            "database-detail.webp",
            T(
                "Pestaña de migraciones de una base con su versión actual y las pendientes",
                "A database's migrations tab with its current version and pending ones",
            ),
            "/servers/1/databases/tienda_co?tab=migrations",
        ),
    ),
    Feature(
        "cuarentena",
        T(
            "Fallos a medias: checkpoint por sentencia y cuarentena",
            "Half-applied failures: per-statement checkpoint and quarantine",
        ),
        T(
            "En MySQL y MariaDB cada DDL se confirma solo, así que una migración puede quedar a medias. Datum guarda un checkpoint por sentencia y el siguiente intento sigue desde donde quedó, nunca salta una sentencia. En PostgreSQL el DDL es transaccional y el motor revierte todo.",
            "On MySQL and MariaDB each DDL commits on its own, so a migration can end up half-applied. Datum saves a checkpoint per statement and the next attempt resumes where it stopped, never skipping a statement. On PostgreSQL DDL is transactional and the engine rolls everything back.",
        ),
        (
            T(
                "<code>on_failure=auto</code> deshace lo aplicado solo si puede deshacerlo todo.",
                "<code>on_failure=auto</code> undoes what was applied only if it can undo all of it.",
            ),
            T(
                "Si no puede, la base queda en cuarentena y el siguiente aplicar responde 409.",
                "If it cannot, the database is quarantined and the next apply answers 409.",
            ),
            T(
                "<code>force</code> reintenta la sentencia que falló; no la saltea nunca.",
                "<code>force</code> retries the statement that failed; it never skips it.",
            ),
            T(
                "Con un checkpoint pendiente, el SQL de esa versión no se puede editar.",
                "With a pending checkpoint, that version's SQL cannot be edited.",
            ),
        ),
        (),
        callout=T(
            "Una sentencia realmente rota vuelve a fallar igual: <code>force</code> reintenta, no corrige. Para decidir qué hacer está el panel de recuperación.",
            "A truly broken statement fails the same way again: <code>force</code> retries, it does not fix. The recovery panel is there to decide what to do.",
        ),
    ),
    Feature(
        "recuperacion",
        T(
            "Un panel que explica qué pasó y qué hacer",
            "A panel that explains what happened and what to do",
        ),
        T(
            "Cuando una base queda en cuarentena, «Recuperar» te dice qué falló, en qué sentencia, cuánto quedó aplicado y qué acciones tienen sentido ahora. El diagnóstico no abre conexión al motor, porque el motor puede ser justo lo que falla.",
            "When a database is quarantined, “Recover” tells you what failed, at which statement, how much was applied and which actions make sense now. The diagnosis opens no engine connection, because the engine may be exactly what is failing.",
        ),
        (
            T(
                "El SQL numerado sentencia por sentencia, con la que falló abierta.",
                "The SQL numbered statement by statement, with the failing one expanded.",
            ),
            T(
                "«Comprobar esquema real» lee <code>INFORMATION_SCHEMA</code> y distingue presente, distinto o ausente.",
                "“Check real schema” reads <code>INFORMATION_SCHEMA</code> and tells present, different or missing apart.",
            ),
            T(
                "Cerrar una deriva vuelve a verificar en el servidor y audita la intención antes de mutar.",
                "Closing a drift re-verifies on the server and audits the intent before mutating.",
            ),
            T(
                "«Texto para una IA»: un resumen para pegar en un asistente, sin credenciales ni el error crudo.",
                "“Text for an AI”: a summary to paste into an assistant, without credentials or the raw error.",
            ),
        ),
        (("200", T("sentencias por diagnóstico", "statements per diagnosis")),),
        Shot(
            "recovery.webp",
            T(
                "Base en cuarentena con el panel de recuperación y la sentencia que falló",
                "A quarantined database with the recovery panel and the failing statement",
            ),
            "/managed-databases/7/migrations",
        ),
    ),
    Feature(
        "aprobaciones",
        T("Lo destructivo necesita otra persona", "Destructive changes need someone else"),
        T(
            "En un entorno protegido, una versión destructiva solo se ejecuta si otra persona la aprobó antes. Y una vez que una versión corre en alguna base, su SQL queda congelado: la corrección se hace con una versión nueva.",
            "In a protected environment, a destructive version only runs if someone else approved it first. And once a version runs on any database, its SQL is frozen: the fix is a new version.",
        ),
        (
            T(
                "Cuenta como destructivo: <code>DROP</code>, <code>TRUNCATE</code>, <code>DELETE</code> sin <code>WHERE</code> y <code>ALTER … DROP COLUMN</code>.",
                "Counted as destructive: <code>DROP</code>, <code>TRUNCATE</code>, <code>DELETE</code> without <code>WHERE</code> and <code>ALTER … DROP COLUMN</code>.",
            ),
            T(
                "No aprueba quien creó la versión ni quien editó su SQL por última vez.",
                "Neither the version's author nor whoever last edited its SQL can approve it.",
            ),
            T(
                "La aprobación se ata al hash del SQL: si cambia, vuelve a pedirse.",
                "The approval is bound to the SQL hash: if it changes, it must be requested again.",
            ),
            T(
                "Ejecutar exige el token del dry-run y volver a escribir el nombre de la base.",
                "Running it requires the dry-run token and retyping the database name.",
            ),
        ),
        (("5 min", T("vida del token de confirmación", "confirmation token lifetime")),),
        Shot(
            "destructive-approvals.webp",
            T(
                "Versiones con SQL destructivo esperando la aprobación de otra persona",
                "Versions with destructive SQL waiting for someone else's approval",
            ),
            "/database-models/2/migrations?tab=approvals",
        ),
    ),
    Feature(
        "snapshot",
        T("De una base existente a un blueprint", "From an existing database to a blueprint"),
        T(
            "Fotografía la estructura de una base para crear un blueprint versionado, en una sola versión, por clase de objeto o a tu medida. Opcionalmente incluye datos semilla de tablas de catálogo como upsert idempotente.",
            "Snapshot a database's structure to create a versioned blueprint, as a single version, by object class or your own way. Optionally include seed data from catalog tables as an idempotent upsert.",
        ),
        (
            T(
                "Solo estructura por defecto; los datos semilla son opt-in por tabla.",
                "Structure only by default; seed data is opt-in per table.",
            ),
            T(
                "Una tabla sin clave primaria no se incluye en los datos semilla.",
                "A table without a primary key is left out of the seed data.",
            ),
            T(
                "Todo lo generado nace sin revisar y espera aprobación.",
                "Everything generated is born unreviewed and awaits approval.",
            ),
        ),
        (
            ("1,000", T("filas por tabla", "rows per table")),
            ("25", T("tablas con datos", "tables with data")),
            ("4 MB", T("de SQL por versión", "of SQL per version")),
        ),
        Shot(
            "snapshot-objects.webp",
            T(
                "Asistente para crear un blueprint desde el snapshot de una base",
                "Wizard to create a blueprint from a database snapshot",
            ),
            "/database-models/from-snapshot",
        ),
    ),
    Feature(
        "comparacion",
        T(
            "Compara dos bases y adopta la diferencia",
            "Compare two databases and adopt the difference",
        ),
        T(
            "Detecta drift entre dos bases, por ejemplo staging contra producción. La comparación trabaja en tres capas (introspección, diff puro y DDL por dialecto) y empareja objetos por definición, no por nombres autogenerados.",
            "Detect drift between two databases, such as staging against production. The comparison works in three layers (introspection, pure diff and per-dialect DDL) and matches objects by definition, not by auto-generated names.",
        ),
        (
            T(
                "Lo que no se puede demostrar aditivo se clasifica como destructivo.",
                "Anything that cannot be proven additive is classified as destructive.",
            ),
            T(
                "Adopta el diff como versión nueva del blueprint o ejecútalo directo en una base sin blueprint.",
                "Adopt the diff as a new blueprint version or run it directly on a database without a blueprint.",
            ),
            T(
                "Antes de actuar vuelve a tomar el snapshot para que nada cambie entre lo visto y lo ejecutado.",
                "Before acting it re-takes the snapshot so nothing changes between what was seen and what runs.",
            ),
        ),
        (
            ("24 h", T("vida de una comparación", "comparison lifetime")),
            ("2,000", T("ítems por diff", "items per diff")),
            ("8 MB", T("de DDL", "of DDL")),
        ),
        Shot(
            "schema-comparison.webp",
            T(
                "DDL generado al comparar dos bases, con su rollback",
                "DDL generated by comparing two databases, with its rollback",
            ),
            "/schema-comparisons",
            dark_image="schema-comparison-dark.webp",
        ),
        extra_shots=(
            Shot(
                "schema-comparison-summary.webp",
                T(
                    "Resumen de una comparación con la composición del diff",
                    "Summary of a comparison with the diff's composition",
                ),
                "/schema-comparisons",
            ),
        ),
    ),
    Feature(
        "canales",
        T("Canales de liberación", "Release channels"),
        T(
            "Los canales deciden qué versión consumen las bases nuevas y los lotes, en modo manual, derivado o siempre la última. El puntero nunca cae sobre una versión sin revisar, y las bases que ya están por encima del tope del canal no retroceden.",
            "Channels decide which version new databases and batches consume, in manual, derived or always-latest mode. The pointer never lands on an unreviewed version, and databases already above the channel's cap do not go backwards.",
        ),
        (
            T(
                "Promover un canal manual es una acción explícita y auditada.",
                "Promoting a manual channel is an explicit, audited action.",
            ),
            T(
                "<code>apply-all</code> puede apuntar a un canal en lugar de a una versión fija.",
                "<code>apply-all</code> can target a channel instead of a fixed version.",
            ),
        ),
        (),
        Shot(
            "release-channels.webp",
            T("Canales de liberación de un blueprint", "A blueprint's release channels"),
            "/database-models/1/migrations?tab=channels",
        ),
    ),
)

TOC = {
    "blueprints": T("Blueprints", "Blueprints"),
    "versiones": T("Versiones", "Versions"),
    "fuente-de-verdad": T("Fuente de verdad", "Source of truth"),
    "aplicar": T("Aplicar", "Apply"),
    "cuarentena": T("Cuarentena", "Quarantine"),
    "recuperacion": T("Recuperación", "Recovery"),
    "aprobaciones": T("Aprobaciones", "Approvals"),
    "snapshot": T("Snapshot", "Snapshot"),
    "comparacion": T("Comparación", "Comparison"),
    "canales": T("Canales", "Channels"),
}

LIFECYCLE = (
    (
        T("Escribes la versión", "You write the version"),
        T(
            "En estilo MySQL. Datum le asigna número y checksum, la traduce a PostgreSQL y sugiere un rollback.",
            "In MySQL style. Datum assigns a number and checksum, translates it to PostgreSQL and suggests a rollback.",
        ),
    ),
    (
        T("Confirmas el rollback", "You confirm the rollback"),
        T(
            "Revisas el <code>down_sql</code> sugerido. Sin ese paso no vas a poder revertir.",
            "You review the suggested <code>down_sql</code>. Without that step you will not be able to roll back.",
        ),
    ),
    (
        T("Otra persona aprueba lo destructivo", "Someone else approves destructive changes"),
        T(
            "Si toca un entorno protegido, la aprobación se ata al hash del SQL.",
            "If it reaches a protected environment, the approval is bound to the SQL hash.",
        ),
    ),
    (
        T("Dry-run", "Dry run"),
        T(
            "Ves qué está pendiente, qué lo bloquea, y obtienes el token de confirmación.",
            "You see what is pending and what blocks it, and get the confirmation token.",
        ),
    ),
    (
        T("Aplicas", "You apply"),
        T(
            "A una base o a muchas, filtrando por entorno, por ids o por canal.",
            "To one database or many, filtering by environment, by ids or by channel.",
        ),
    ),
    (
        T("Si falla a medias", "If it fails halfway"),
        T(
            "Se deshace sola cuando puede; si no, la base entra en cuarentena con su checkpoint.",
            "It undoes itself when it can; otherwise the database is quarantined with its checkpoint.",
        ),
    ),
    (
        T("Recuperas con guía", "You recover with guidance"),
        T(
            "Diagnóstico, comprobación del esquema real y la acción que corresponda: reconciliar, cerrar la deriva o reintentar.",
            "Diagnosis, a check of the real schema and the right action: reconcile, close the drift or retry.",
        ),
    ),
    (
        T("Promueves el canal", "You promote the channel"),
        T(
            "Las bases nuevas y los lotes consumen la versión que el canal indique.",
            "New databases and batches consume the version the channel points to.",
        ),
    ),
)


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="ciclo"><div class="container" style="max-width:52rem">'
        + section_head(
            page,
            T("Ciclo de vida", "Lifecycle"),
            T(
                "De escribir una versión a tenerla en N bases",
                "From writing a version to having it on N databases",
            ),
        )
        + timeline(page, LIFECYCLE)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Datum guarda el esquema de cada tipo de base como una cadena de versiones SQL y lo aplica, revierte o marca en muchas bases reales, sabiendo siempre en qué versión está cada una. Cada paso que toca el motor tiene vista previa, confirmación y registro, y deja un rastro para recuperarse si algo falla a medias.",
            "Datum keeps each kind of database's schema as a chain of SQL versions and applies, rolls back or stamps it across many real databases, always knowing which version each one is on. Every step that touches the engine has a preview, a confirmation and a record, and leaves a trail to recover if something fails halfway.",
        ),
        Shot(
            "blueprint-migrations.webp",
            T(
                "Estado de las bases de un blueprint, con una en cuarentena",
                "Status of a blueprint's databases, with one quarantined",
            ),
            "/database-models/1/migrations",
            dark_image="blueprint-migrations-dark.webp",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Esquemas y versiones · Datum", "Schemas and versions · Datum")
DESCRIPTION = T(
    "Blueprints versionados, aplicación con checkpoint por sentencia, cuarentena y recuperación guiada, aprobación de cambios destructivos y comparación de esquemas.",
    "Versioned blueprints, application with a per-statement checkpoint, quarantine and guided recovery, approval of destructive changes and schema comparison.",
)
