"""Servidores e inventario. Fuente: docs/features/server-management.md, remote-connections.md,
adoption-reconcile-snapshot.md, server-database-lifecycle.md, engine-users-management.md y
permissions.md.

Es una página de producto, no documentación: se cuenta el beneficio en lenguaje claro y se dejan
fuera variables de entorno, códigos de error y nombres de parámetros (esos viven en docs/).
"""

from detail import DetailPage, render_detail
from layout import Card, Feature, Page, Shot, T, area, cards, section_head

AREA = area("servidores")

FEATURES = (
    Feature(
        "registro",
        T(
            "Registra un servidor una vez, con la credencial bajo llave",
            "Register a server once, with the credential under lock",
        ),
        T(
            "Das de alta cada servidor MySQL, MariaDB o PostgreSQL con su dirección y una credencial de administración. A partir de ahí nadie más necesita conocer esa contraseña: Datum la guarda cifrada, la usa solo en el momento de operar y nunca la vuelve a mostrar.",
            "You add each MySQL, MariaDB or PostgreSQL server with its address and an administration credential. From then on nobody else needs to know that password: Datum stores it encrypted, only uses it at the moment of operating and never shows it again.",
        ),
        (
            T(
                "Los tres motores se administran desde la misma pantalla y de la misma forma.",
                "All three engines are managed from the same screen and in the same way.",
            ),
            T(
                "Un botón prueba la conexión y te dice al instante si el servidor responde y qué versión tiene.",
                "One button tests the connection and tells you right away whether the server responds and which version it runs.",
            ),
            T(
                "Un mismo servidor no se puede registrar dos veces por error.",
                "The same server cannot be registered twice by mistake.",
            ),
        ),
        (),
        Shot(
            "server-register.webp",
            T(
                "Formulario para registrar un servidor con host, puerto, motor y credencial",
                "Form to register a server with host, port, engine and credential",
            ),
            "/servers",
        ),
    ),
    Feature(
        "tls",
        T(
            "Conexiones cifradas y una llave aparte que solo puede leer",
            "Encrypted connections and a separate key that can only read",
        ),
        T(
            "Puedes exigir conexiones cifradas con TLS servidor por servidor. Y para los asistentes de IA existe una credencial distinta, de solo lectura: Datum comprueba que de verdad no pueda escribir antes de dejarla usar.",
            "You can require TLS-encrypted connections server by server. And for AI assistants there is a separate, read-only credential: Datum checks that it really cannot write before letting it be used.",
        ),
        (
            T(
                "Cada servidor puede tener su propio nivel de exigencia de cifrado.",
                "Each server can have its own level of encryption requirements.",
            ),
            T(
                "La credencial de solo lectura se crea con un clic.",
                "The read-only credential is created in one click.",
            ),
            T(
                "Sin esa credencial verificada, los agentes de IA no ven el servidor.",
                "Without that verified credential, AI agents do not see the server.",
            ),
        ),
    ),
    Feature(
        "introspeccion",
        T(
            "Mira la estructura completa sin tocar un solo dato",
            "See the whole structure without touching a single row",
        ),
        T(
            "Datum te muestra las bases, los usuarios, las tablas y cómo está construida cada una: columnas, claves e índices. Todo eso sin leer información de negocio, así que puedes explorar una base de producción sin exponer lo que contiene.",
            "Datum shows you the databases, the users, the tables and how each one is built: columns, keys and indexes. All without reading business data, so you can explore a production database without exposing what it holds.",
        ),
        (
            T(
                "Columnas, clave primaria, relaciones con otras tablas e índices, en una sola vista.",
                "Columns, primary key, relations to other tables and indexes, in a single view.",
            ),
            T(
                "Funciona igual en los tres motores.",
                "It works the same on all three engines.",
            ),
            T(
                "Si el servidor no responde o no hay permiso, te lo dice con un mensaje claro.",
                "If the server does not respond or there is no permission, it tells you with a clear message.",
            ),
        ),
        (),
        Shot(
            "server-introspection.webp",
            T(
                "Estructura de una tabla: columnas, clave primaria, índices y claves foráneas",
                "A table's structure: columns, primary key, indexes and foreign keys",
            ),
            "/servers/1?tab=introspection",
        ),
    ),
    Feature(
        "reconciliacion",
        T(
            "Ordena lo que ya existe, sin volver a crearlo",
            "Bring order to what already exists, without recreating it",
        ),
        T(
            "Casi nunca se empieza de cero. Datum compara lo que hay realmente en cada servidor con lo que tiene registrado y te dice qué está gestionado, qué todavía no y qué desapareció por fuera. Adoptar una base la suma al inventario sin ejecutar nada sobre ella.",
            "You almost never start from scratch. Datum compares what is really on each server with what it has on record and tells you what is managed, what is not yet and what disappeared outside of it. Adopting a database adds it to the inventory without running anything on it.",
        ),
        (
            T(
                "Tres estados claros: gestionada, pendiente de adoptar y huérfana.",
                "Three clear states: managed, pending adoption and orphaned.",
            ),
            T(
                "Una base adoptada puede convertirse en la plantilla de muchas otras.",
                "An adopted database can become the template for many others.",
            ),
            T(
                "Lo generado automáticamente espera la revisión de una persona antes de usarse.",
                "Anything generated automatically waits for a person's review before it is used.",
            ),
        ),
        (),
        Shot(
            "server-reconcile.webp",
            T(
                "Reconciliación del servidor con bases adoptadas y pendientes",
                "Server reconciliation with adopted and pending databases",
            ),
            "/servers/1?tab=reconcile",
        ),
    ),
    Feature(
        "bases",
        T(
            "Crea y elimina bases sin sustos",
            "Create and drop databases without scares",
        ),
        T(
            "Crear una base es un formulario; eliminarla pide dos confirmaciones, incluido escribir su nombre exacto. Las bases del propio sistema están protegidas, y el juego de caracteres sale de un catálogo aprobado en lugar de escribirse a mano.",
            "Creating a database is a form; dropping one requires two confirmations, including typing its exact name. The system's own databases are protected, and the character set comes from an approved catalog instead of being typed by hand.",
        ),
        (
            T(
                "Una base nueva no le da permisos a nadie por defecto.",
                "A new database grants nobody permissions by default.",
            ),
            T(
                "Puedes crear la base solo en el motor o también registrarla en el inventario.",
                "You can create the database only on the engine or also register it in the inventory.",
            ),
            T(
                "Un catálogo global define qué combinaciones de charset y collation se pueden usar.",
                "A global catalog defines which charset and collation combinations can be used.",
            ),
        ),
        (),
        Shot(
            "charsets-catalog.webp",
            T(
                "Catálogo global de charsets y collations habilitados",
                "Global catalog of enabled charsets and collations",
            ),
            "/admin?tab=charsets",
        ),
    ),
    Feature(
        "usuarios",
        T(
            "Usuarios de la base de datos, sin pasar contraseñas por chat",
            "Database users, without passing passwords around in chat",
        ),
        T(
            "Crea los usuarios con los que tus aplicaciones se conectan, agrégales accesos desde otros hosts y cambia o rota sus contraseñas desde la misma ficha. Si una contraseña la generó Datum, se puede revelar a quien tenga permiso, y ese momento queda registrado.",
            "Create the users your applications connect with, give them access from other hosts and change or rotate their passwords from the same page. If Datum generated a password, it can be revealed to whoever is allowed, and that moment is recorded.",
        ),
        (
            T(
                "Ves en un solo lugar qué puede hacer cada usuario y sobre qué bases.",
                "You see in one place what each user can do and on which databases.",
            ),
            T(
                "Rotar una contraseña en todos los hosts a la vez es una sola acción.",
                "Rotating a password on every host at once is a single action.",
            ),
            T(
                "La cuenta de administración que usa Datum está protegida contra cambios accidentales.",
                "The administration account Datum uses is protected against accidental changes.",
            ),
        ),
        (),
        Shot(
            "server-users.webp",
            T(
                "Usuarios del motor de un servidor agrupados con sus hosts",
                "A server's engine users grouped with their hosts",
            ),
            "/servers/1?tab=users",
        ),
        extra_shots=(
            Shot(
                "engine-user-identity.webp",
                T(
                    "Permisos efectivos de un usuario del motor sobre cada base",
                    "An engine user's effective permissions on each database",
                ),
                "/servers/1/users/app_tienda/%25",
            ),
        ),
    ),
    Feature(
        "privilegios",
        T(
            "Permisos precisos, aplicados a una base o a cien",
            "Precise permissions, applied to one database or a hundred",
        ),
        T(
            "Otorgas y revocas permisos eligiendo de una lista validada, no escribiendo comandos. Los perfiles guardan combinaciones de permisos que se repiten y los aplicas a muchas bases de una sola vez. Los permisos peligrosos se rechazan siempre.",
            "You grant and revoke permissions by choosing from a validated list, not by typing commands. Profiles save permission combinations you repeat, and you apply them to many databases at once. Dangerous permissions are always rejected.",
        ),
        (
            T(
                "Permisos por base, tabla, columna o rutina.",
                "Permissions per database, table, column or routine.",
            ),
            T(
                "Antes de otorgar, Datum comprueba que de verdad pueda hacerlo, para no dejarte a medias.",
                "Before granting, Datum checks that it really can, so it never leaves you halfway.",
            ),
            T(
                "Dar a alguien la capacidad de repartir permisos se trata como algo sensible.",
                "Giving someone the ability to hand out permissions is treated as sensitive.",
            ),
        ),
        (("1–100", T("bases por perfil, de una vez", "databases per profile, at once")),),
        Shot(
            "privileges.webp",
            T(
                "Otorgar o revocar privilegios a un usuario del motor",
                "Granting or revoking privileges for an engine user",
            ),
            "/servers/1/users/app_tienda/%25?tab=grants",
        ),
        extra_shots=(
            Shot(
                "permission-profiles.webp",
                T(
                    "Perfiles de permisos reutilizables por motor",
                    "Reusable permission profiles per engine",
                ),
                "/permission-profiles",
            ),
        ),
    ),
)

TOC = {
    "registro": T("Registro", "Registration"),
    "tls": T("Cifrado", "Encryption"),
    "introspeccion": T("Estructura", "Structure"),
    "reconciliacion": T("Adopción", "Adoption"),
    "bases": T("Bases", "Databases"),
    "usuarios": T("Usuarios", "Users"),
    "privilegios": T("Permisos", "Permissions"),
}

PARITY = (
    Card(
        "users",
        T("Usuarios", "Users"),
        T(
            "En MySQL un usuario va atado a un host; en PostgreSQL es un rol. Tú los gestionas igual.",
            "In MySQL a user is tied to a host; in PostgreSQL it is a role. You manage them the same way.",
        ),
    ),
    Card(
        "database",
        T("Dueños de las bases", "Database owners"),
        T(
            "Cada motor entiende la propiedad a su manera; Datum la traduce por ti.",
            "Each engine understands ownership its own way; Datum translates it for you.",
        ),
        teal=True,
    ),
    Card(
        "languages",
        T("Idioma y orden", "Language and ordering"),
        T(
            "Charsets y collations se eligen de un catálogo que respeta las reglas de cada motor.",
            "Charsets and collations are chosen from a catalog that follows each engine's rules.",
        ),
    ),
    Card(
        "layers",
        T("Una sola forma de trabajar", "One way of working"),
        T(
            "Las diferencias quedan dentro de Datum; tu equipo aprende una herramienta, no tres.",
            "The differences stay inside Datum; your team learns one tool, not three.",
        ),
        teal=True,
    ),
)


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt"><div class="container">'
        + section_head(
            page,
            T("Paridad", "Parity"),
            T("Tres motores, una sola forma de trabajar", "Three engines, one way of working"),
            T(
                "MySQL, MariaDB y PostgreSQL no se comportan igual. Con Datum no tienes que recordarlo.",
                "MySQL, MariaDB and PostgreSQL do not behave the same. With Datum you do not have to remember how.",
            ),
        )
        + cards(page, PARITY, columns=4)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Todos tus servidores MySQL, MariaDB y PostgreSQL en un solo inventario, con sus credenciales protegidas. Ves lo que existe de verdad en cada uno y gestionas bases, usuarios y permisos sin entrar al servidor.",
            "All your MySQL, MariaDB and PostgreSQL servers in a single inventory, with their credentials protected. You see what really exists on each one and manage databases, users and permissions without logging into the server.",
        ),
        Shot(
            "server-detail.webp",
            T(
                "Ficha de un servidor con sus bases y el estado de cada una",
                "A server page with its databases and the status of each",
            ),
            "/servers/1",
            dark_image="server-detail-dark.webp",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Servidores e inventario · Datum", "Servers and inventory · Datum")
DESCRIPTION = T(
    "Un inventario de servidores MySQL, MariaDB y PostgreSQL con credenciales protegidas: estructura sin exponer datos, adopción de lo existente, usuarios y permisos.",
    "An inventory of MySQL, MariaDB and PostgreSQL servers with protected credentials: structure without exposing data, adoption of what exists, users and permissions.",
)
