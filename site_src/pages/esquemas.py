"""Esquemas y versiones. Fuente: docs/features/model-migrations.md, projects.md,
adoption-reconcile-snapshot.md, schema-comparison.md, release-channels.md, environments.md y
docs/development/decisiones-e-incidentes.md.

Es una página de producto, no documentación: se cuenta el beneficio en lenguaje claro y se dejan
fuera variables de entorno, códigos de error y nombres de parámetros (esos viven en docs/).
"""

from detail import DetailPage, render_detail
from layout import Feature, Page, Shot, T, area, section_head, timeline

AREA = area("esquemas")

FEATURES = (
    Feature(
        "blueprints",
        T(
            "Una plantilla para todas las bases que se parecen",
            "One template for every database that looks alike",
        ),
        T(
            "Si tienes muchas bases con la misma estructura, por ejemplo una por cliente o por país, un blueprint las representa a todas. Describes el esquema una vez y Datum se encarga de que cada base lo siga.",
            "If you have many databases with the same structure, say one per customer or per country, a blueprint represents all of them. You describe the schema once and Datum makes sure each database follows it.",
        ),
        (
            T(
                "Los proyectos agrupan blueprints de una misma iniciativa.",
                "Projects group the blueprints of the same initiative.",
            ),
            T(
                "Organizar blueprints y proyectos nunca toca tus servidores.",
                "Organizing blueprints and projects never touches your servers.",
            ),
            T(
                "Borrar un proyecto no arrastra a sus blueprints, ni al revés.",
                "Deleting a project does not drag its blueprints along, nor the other way around.",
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
            "Escribe el cambio una vez; vale para MySQL y para PostgreSQL",
            "Write the change once; it works for MySQL and PostgreSQL",
        ),
        T(
            "Cada cambio de esquema es una versión numerada escrita en SQL. Datum la traduce automáticamente para cada motor, te muestra exactamente qué se va a ejecutar en cada uno y te propone cómo deshacerla para que solo tengas que revisarla.",
            "Each schema change is a numbered version written in SQL. Datum translates it automatically for each engine, shows you exactly what will run on each one and proposes how to undo it so you only have to review it.",
        ),
        (
            T(
                "Las versiones se numeran solas y se ordenan sin ambigüedad.",
                "Versions are numbered automatically and ordered without ambiguity.",
            ),
            T(
                "Una huella de cada versión detecta si alguien la alteró por fuera.",
                "A fingerprint of each version detects if anyone altered it from outside.",
            ),
            T(
                "Si un caso no se traduce bien, escribes la variante para ese motor.",
                "If a case does not translate well, you write the variant for that engine.",
            ),
            T(
                "Puedes buscar un texto dentro de todas las versiones sin abrirlas una a una.",
                "You can search for text across every version without opening them one by one.",
            ),
        ),
        (),
        Shot(
            "migration-new.webp",
            T("Editor de una versión nueva con su SQL", "Editor for a new version with its SQL"),
            "/database-models/1/migrations/new",
        ),
        extra_shots=(
            Shot(
                "blueprint-versions.webp",
                T(
                    "Versiones de un blueprint con su estado",
                    "A blueprint's versions with their status",
                ),
                "/database-models/1/migrations?tab=versions",
            ),
        ),
    ),
    Feature(
        "fuente-de-verdad",
        T(
            "Siempre sabes en qué versión está cada base",
            "You always know which version each database is on",
        ),
        T(
            "La versión de cada base se guarda dentro de la propia base, no en una planilla que alguien olvida actualizar. Datum la lee de ahí y te muestra, base por base, cuáles están al día, cuáles atrasadas y cuáles necesitan atención.",
            "Each database's version is stored inside the database itself, not in a spreadsheet someone forgets to update. Datum reads it from there and shows you, database by database, which are up to date, which are behind and which need attention.",
        ),
        (
            T(
                "Dos personas no pueden migrar la misma base al mismo tiempo.",
                "Two people cannot migrate the same database at the same time.",
            ),
            T(
                "Puedes comparar lo que Datum espera con lo que realmente hay en cada servidor.",
                "You can compare what Datum expects with what is really on each server.",
            ),
            T(
                "Si algo no cuadra, Datum detiene la operación en lugar de adivinar.",
                "If something does not add up, Datum stops the operation instead of guessing.",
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
        T(
            "Ensaya, aplica y, si hace falta, da marcha atrás",
            "Rehearse, apply and, if needed, go back",
        ),
        T(
            "Antes de tocar nada, un ensayo te muestra qué versiones faltan y si algo lo impide. Luego aplicas a una base, a todo un entorno o a todas las bases de un blueprint. Si necesitas volver atrás, revertir te pide confirmar en qué versión estás para no equivocarte de base.",
            "Before touching anything, a rehearsal shows you which versions are missing and whether something prevents it. Then you apply to one database, to a whole environment or to every database of a blueprint. If you need to go back, rolling back asks you to confirm which version you are on so you do not pick the wrong database.",
        ),
        (
            T(
                "Si una base falla, las demás siguen su camino.",
                "If one database fails, the others carry on.",
            ),
            T(
                "Los lotes grandes corren en segundo plano mientras sigues trabajando.",
                "Large batches run in the background while you keep working.",
            ),
            T(
                "Una base que ya tiene el esquema se puede marcar en su versión sin ejecutar nada.",
                "A database that already has the schema can be marked at its version without running anything.",
            ),
        ),
        (),
        Shot(
            "database-detail.webp",
            T(
                "Migraciones de una base con su versión actual y las pendientes",
                "A database's migrations with its current version and pending ones",
            ),
            "/servers/1/databases/tienda_co?tab=migrations",
        ),
    ),
    Feature(
        "cuarentena",
        T(
            "Si algo falla a la mitad, no queda a la deriva",
            "If something fails halfway, it is not left adrift",
        ),
        T(
            "En MySQL y MariaDB un cambio de estructura no se puede deshacer en bloque, así que una migración puede quedar a medias. Datum recuerda hasta qué paso llegó, intenta deshacerlo solo cuando es seguro y, si no puede, aparta la base para que nadie la toque hasta resolverlo.",
            "In MySQL and MariaDB a structural change cannot be undone as a block, so a migration can end up half-applied. Datum remembers how far it got, tries to undo it only when that is safe and, if it cannot, sets the database aside so nobody touches it until it is resolved.",
        ),
        (
            T(
                "El reintento sigue desde donde quedó, sin repetir ni saltarse pasos.",
                "A retry resumes where it stopped, without repeating or skipping steps.",
            ),
            T(
                "Una base en cuarentena no acepta más cambios hasta que alguien decida.",
                "A quarantined database accepts no more changes until someone decides.",
            ),
            T(
                "En PostgreSQL el propio motor deshace todo ante un error.",
                "In PostgreSQL the engine itself undoes everything on an error.",
            ),
        ),
        (),
    ),
    Feature(
        "recuperacion",
        T(
            "Un panel que te explica qué pasó y qué hacer",
            "A panel that explains what happened and what to do",
        ),
        T(
            "Cuando una base queda apartada, el panel de recuperación te dice qué falló, en qué paso, cuánto llegó a aplicarse y qué opciones tienes. Puedes comprobar el estado real de la base antes de decidir, sin adivinar.",
            "When a database is set aside, the recovery panel tells you what failed, at which step, how much was applied and what your options are. You can check the database's real state before deciding, without guessing.",
        ),
        (
            T(
                "El SQL de la versión, paso por paso, con el que falló resaltado.",
                "The version's SQL, step by step, with the failing one highlighted.",
            ),
            T(
                "Una comprobación de solo lectura confirma qué partes del cambio ya existen.",
                "A read-only check confirms which parts of the change already exist.",
            ),
            T(
                "Un resumen listo para pegar en un asistente de IA y pedirle ayuda, sin datos sensibles.",
                "A summary ready to paste into an AI assistant and ask for help, without sensitive data.",
            ),
        ),
        (),
        Shot(
            "recovery.webp",
            T(
                "Base en cuarentena con el panel de recuperación",
                "A quarantined database with the recovery panel",
            ),
            "/managed-databases/7/migrations",
        ),
    ),
    Feature(
        "aprobaciones",
        T("Lo destructivo necesita otra persona", "Destructive changes need someone else"),
        T(
            "En producción, un cambio que borra tablas, columnas o datos no se ejecuta hasta que una segunda persona lo aprueba. Y una versión que ya corre en alguna base queda congelada: si hay que corregirla, se hace con una versión nueva y queda la historia.",
            "In production, a change that drops tables, columns or data does not run until a second person approves it. And a version already running on any database is frozen: if it needs fixing, that is done with a new version and the history is kept.",
        ),
        (
            T(
                "Datum detecta solo qué cambios son destructivos.",
                "Datum detects on its own which changes are destructive.",
            ),
            T(
                "Quien escribió el cambio no puede aprobarlo.",
                "Whoever wrote the change cannot approve it.",
            ),
            T(
                "Si el SQL cambia después de aprobado, la aprobación se pierde y hay que pedirla de nuevo.",
                "If the SQL changes after approval, the approval is lost and must be requested again.",
            ),
        ),
        (),
        Shot(
            "destructive-approvals.webp",
            T(
                "Versiones destructivas esperando la aprobación de otra persona",
                "Destructive versions waiting for someone else's approval",
            ),
            "/database-models/2/migrations?tab=approvals",
        ),
    ),
    Feature(
        "snapshot",
        T("Convierte una base existente en plantilla", "Turn an existing database into a template"),
        T(
            "¿Ya tienes una base que funciona como quieres? Datum toma una foto de su estructura y la convierte en un blueprint versionado, listo para replicarse. Si lo necesitas, también incluye los datos de catálogo, como listas de países o estados.",
            "Already have a database that works the way you want? Datum takes a snapshot of its structure and turns it into a versioned blueprint, ready to be replicated. If you need it, it also includes catalog data, such as lists of countries or states.",
        ),
        (
            T(
                "Por defecto copia solo la estructura, nunca los datos de negocio.",
                "By default it copies only the structure, never business data.",
            ),
            T(
                "Eliges qué objetos entran y cómo se reparten en versiones.",
                "You choose which objects go in and how they are split into versions.",
            ),
            T(
                "El resultado espera tu revisión antes de poder aplicarse.",
                "The result waits for your review before it can be applied.",
            ),
        ),
        (),
        Shot(
            "snapshot-objects.webp",
            T(
                "Asistente para crear un blueprint desde una base existente",
                "Wizard to create a blueprint from an existing database",
            ),
            "/database-models/from-snapshot",
        ),
    ),
    Feature(
        "comparacion",
        T(
            "Descubre en qué se diferencian dos bases",
            "Find out how two databases differ",
        ),
        T(
            "Staging y producción deberían ser iguales, pero con el tiempo se separan. Datum compara dos bases, te muestra cada diferencia con su nivel de riesgo y genera el SQL exacto para alinearlas. Ese cambio lo puedes guardar como una versión nueva del blueprint o aplicarlo directamente.",
            "Staging and production should match, but over time they drift apart. Datum compares two databases, shows you every difference with its risk level and generates the exact SQL to align them. You can save that change as a new blueprint version or apply it directly.",
        ),
        (
            T(
                "Compara por lo que cada objeto es, no por su nombre.",
                "It compares by what each object is, not by its name.",
            ),
            T(
                "Ante la duda, un cambio se marca como riesgoso.",
                "When in doubt, a change is flagged as risky.",
            ),
            T(
                "Justo antes de actuar vuelve a comparar, por si algo cambió mientras tanto.",
                "Right before acting it compares again, in case something changed in the meantime.",
            ),
        ),
        (),
        Shot(
            "schema-comparison.webp",
            T(
                "SQL generado al comparar dos bases, con cómo deshacerlo",
                "SQL generated by comparing two databases, with how to undo it",
            ),
            "/schema-comparisons",
            dark_image="schema-comparison-dark.webp",
        ),
        extra_shots=(
            Shot(
                "schema-comparison-summary.webp",
                T(
                    "Resumen de una comparación con la composición de las diferencias",
                    "Summary of a comparison with the breakdown of differences",
                ),
                "/schema-comparisons",
            ),
        ),
    ),
    Feature(
        "canales",
        T(
            "Decide qué versión reciben las bases nuevas",
            "Decide which version new databases receive",
        ),
        T(
            "Con los canales de liberación eliges qué versión es la «estable» para las bases nuevas y para las actualizaciones masivas. Puedes moverlo a mano cuando estés listo o dejar que siga siempre a la última versión revisada.",
            "With release channels you choose which version is the “stable” one for new databases and bulk updates. You can move it by hand when you are ready or let it always follow the latest reviewed version.",
        ),
        (
            T(
                "Un canal nunca apunta a una versión sin revisar.",
                "A channel never points to an unreviewed version.",
            ),
            T(
                "Las bases que ya van por delante del canal no retroceden.",
                "Databases already ahead of the channel do not go backwards.",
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
    "fuente-de-verdad": T("Estado por base", "Per-database status"),
    "aplicar": T("Aplicar", "Apply"),
    "cuarentena": T("Fallos a medias", "Half-applied failures"),
    "recuperacion": T("Recuperación", "Recovery"),
    "aprobaciones": T("Aprobaciones", "Approvals"),
    "snapshot": T("Desde una base", "From a database"),
    "comparacion": T("Comparación", "Comparison"),
    "canales": T("Canales", "Channels"),
}

LIFECYCLE = (
    (
        T("Escribes el cambio", "You write the change"),
        T(
            "En SQL, una sola vez. Datum lo numera, lo traduce para cada motor y propone cómo deshacerlo.",
            "In SQL, once. Datum numbers it, translates it for each engine and proposes how to undo it.",
        ),
    ),
    (
        T("Revisas cómo deshacerlo", "You review how to undo it"),
        T(
            "Confirmas la propuesta de vuelta atrás, para tener una salida si algo sale mal.",
            "You confirm the proposed way back, so you have an exit if something goes wrong.",
        ),
    ),
    (
        T("Otra persona aprueba lo delicado", "Someone else approves the risky parts"),
        T(
            "Si el cambio borra algo y va a producción, necesita el visto bueno de alguien más.",
            "If the change deletes something and goes to production, it needs someone else's sign-off.",
        ),
    ),
    (
        T("Ensayas", "You rehearse"),
        T(
            "Ves qué bases lo recibirán y si algo lo impide, sin ejecutar nada.",
            "You see which databases will receive it and whether something prevents it, without running anything.",
        ),
    ),
    (
        T("Aplicas", "You apply"),
        T(
            "A una base o a muchas, eligiendo por entorno o por canal.",
            "To one database or many, choosing by environment or by channel.",
        ),
    ),
    (
        T("Si falla, se contiene", "If it fails, it is contained"),
        T(
            "Se deshace solo cuando es seguro; si no, la base queda apartada con su avance guardado.",
            "It undoes itself when it is safe; otherwise the database is set aside with its progress saved.",
        ),
    ),
    (
        T("Recuperas con guía", "You recover with guidance"),
        T(
            "El panel te explica qué pasó y te ofrece solo las acciones que tienen sentido.",
            "The panel explains what happened and offers only the actions that make sense.",
        ),
    ),
    (
        T("Lo liberas", "You release it"),
        T(
            "Mueves el canal estable y las bases nuevas nacen con la versión correcta.",
            "You move the stable channel and new databases are born with the right version.",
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
                "De escribir un cambio a tenerlo en todas tus bases",
                "From writing a change to having it on all your databases",
            ),
        )
        + timeline(page, LIFECYCLE)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Lleva el esquema de muchas bases de datos como si fuera código: versionado, revisado y aplicado de forma controlada. Siempre sabes en qué versión está cada base, y si algo falla a la mitad, tienes un camino claro para recuperarte.",
            "Manage the schema of many databases as if it were code: versioned, reviewed and applied in a controlled way. You always know which version each database is on, and if something fails halfway, you have a clear path to recover.",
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
    "Versiona el esquema de muchas bases como código: ensayos, aprobación de cambios delicados, recuperación guiada ante fallos y comparación entre bases.",
    "Version the schema of many databases like code: rehearsals, approval of risky changes, guided recovery from failures and comparison between databases.",
)
