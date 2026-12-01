"""Servidores e inventario. Fuente: docs/features/server-management.md, remote-connections.md,
adoption-reconcile-snapshot.md, server-database-lifecycle.md, engine-users-management.md y
permissions.md."""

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
            "Cada servidor guarda cómo conectarse: host, puerto, motor y una credencial pseudo-root. La contraseña se cifra al guardarla, solo se descifra en memoria al operar y nunca vuelve en una respuesta.",
            "Each server stores how to connect: host, port, engine and a pseudo-root credential. The password is encrypted on save, only decrypted in memory to operate, and never comes back in a response.",
        ),
        (
            T(
                "Motores <code>mysql</code>, <code>mariadb</code> y <code>postgresql</code> detrás de una interfaz común.",
                "<code>mysql</code>, <code>mariadb</code> and <code>postgresql</code> engines behind a common interface.",
            ),
            T(
                "Un mismo <code>(host, port)</code> no se puede registrar dos veces.",
                "The same <code>(host, port)</code> cannot be registered twice.",
            ),
            T(
                "La respuesta solo dice <code>has_root_password: true</code>: el secreto no sale nunca.",
                "The response only says <code>has_root_password: true</code>: the secret never leaves.",
            ),
            T(
                "«Probar conexión» deja el servidor <code>active</code> o <code>unreachable</code> y devuelve dialecto y versión.",
                "“Test connection” sets the server to <code>active</code> or <code>unreachable</code> and returns dialect and version.",
            ),
        ),
        (
            ("Fernet", T("cifrado en reposo", "encryption at rest")),
            ("HKDF-SHA256", T("derivación de clave", "key derivation")),
        ),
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
            "TLS por servidor y una credencial que no puede escribir",
            "Per-server TLS and a credential that cannot write",
        ),
        T(
            "Cada servidor tiene su política TLS, con la global como valor por defecto. Aparte de la pseudo-root puedes registrar una credencial de solo lectura, que es la única que usan los agentes de IA: el gateway la verifica intentando escribir y confirmando que el motor lo rechaza.",
            "Each server has its own TLS policy, with the global one as the default. Besides the pseudo-root you can register a read-only credential, the only one AI agents use: the gateway verifies it by trying to write and confirming the engine refuses.",
        ),
        (
            T(
                "Modos <code>require</code>, <code>verify-ca</code>, <code>verify-full</code>, <code>prefer</code>, <code>allow</code> y <code>disable</code>.",
                "<code>require</code>, <code>verify-ca</code>, <code>verify-full</code>, <code>prefer</code>, <code>allow</code> and <code>disable</code> modes.",
            ),
            T(
                "La credencial de solo lectura se crea con un clic o se carga a mano.",
                "The read-only credential is provisioned in one click or entered by hand.",
            ),
            T(
                "Sin esa credencial verificada, el servidor queda fuera del alcance de los agentes.",
                "Without that verified credential, the server stays out of the agents' reach.",
            ),
        ),
        (
            ("10 s", T("timeout de conexión", "connection timeout")),
            ("15 s", T("timeout por sentencia", "per-statement timeout")),
            ("REMOTE_SSL_MODE", T("política global", "global policy")),
        ),
    ),
    Feature(
        "introspeccion",
        T(
            "Introspección: toda la estructura, ninguna fila",
            "Introspection: all the structure, no rows",
        ),
        T(
            "Datum lista bases, usuarios y tablas, y te muestra el esquema de cada tabla sin leer un solo dato de negocio. Los nombres pasan por una lista blanca antes de tocar el motor y los errores del motor se traducen a respuestas claras.",
            "Datum lists databases, users and tables and shows you each table's schema without reading a single business row. Names go through an allowlist before touching the engine and engine errors are translated into clear responses.",
        ),
        (
            T(
                "Columnas, clave primaria, claves foráneas e índices de cada tabla.",
                "Columns, primary key, foreign keys and indexes of each table.",
            ),
            T(
                "Usa el Inspector de SQLAlchemy: solo consulta y funciona igual en los tres motores.",
                "It uses SQLAlchemy's Inspector: it only reads and works the same on all three engines.",
            ),
            T(
                "Motor inalcanzable, timeout o sin permiso responden 502, 504 y 403 respectivamente.",
                "An unreachable engine, a timeout or missing permission answer 502, 504 and 403 respectively.",
            ),
        ),
        (),
        Shot(
            "server-introspection.webp",
            T(
                "Pestaña de introspección con el esquema de una tabla: columnas, claves e índices",
                "Introspection tab with a table's schema: columns, keys and indexes",
            ),
            "/servers/1?tab=introspection",
        ),
    ),
    Feature(
        "reconciliacion",
        T(
            "Adopta lo que ya existe, sin recrearlo",
            "Adopt what already exists, without recreating it",
        ),
        T(
            "La reconciliación compara lo que hay en el motor con lo que el gateway tiene registrado y clasifica cada base y cada usuario. Adoptar mete en el inventario algo que ya existe sin ejecutar DDL, y puede marcar en qué versión de su blueprint está.",
            "Reconciliation compares what is on the engine with what the gateway has on record and classifies every database and user. Adopting brings something that already exists into the inventory without running DDL, and can record which blueprint version it is on.",
        ),
        (
            T(
                "Estados: gestionada, sin gestionar (adoptable) y huérfana (borrada por fuera del gateway).",
                "States: managed, unmanaged (adoptable) and orphaned (dropped outside the gateway).",
            ),
            T(
                "Una base adoptada puede convertirse en blueprint con un snapshot de su estructura.",
                "An adopted database can become a blueprint with a snapshot of its structure.",
            ),
            T(
                "Lo generado por snapshot nace sin revisar y no se aplica hasta que alguien lo aprueba.",
                "Anything generated by a snapshot is born unreviewed and cannot be applied until someone approves it.",
            ),
        ),
        (),
        Shot(
            "server-reconcile.webp",
            T(
                "Pestaña de reconciliación del servidor con bases y usuarios clasificados",
                "Server reconciliation tab with classified databases and users",
            ),
            "/servers/1?tab=reconcile",
        ),
    ),
    Feature(
        "bases",
        T(
            "Crea y elimina bases con doble confirmación",
            "Create and drop databases with double confirmation",
        ),
        T(
            "Puedes crear y eliminar bases directo en el motor, estén o no en el inventario. El charset y la collation salen de un catálogo global, no de texto libre, y crear una base no otorga ningún privilegio a nadie.",
            "You can create and drop databases straight on the engine, whether or not they are in the inventory. Charset and collation come from a global catalog, not free text, and creating a database grants nobody any privilege.",
        ),
        (
            T(
                "Eliminar pide una vista previa que emite un token firmado y, luego, el nombre exacto de la base.",
                "Dropping requires a preview that issues a signed token, and then the database's exact name.",
            ),
            T(
                "Las bases de sistema (<code>mysql</code>, <code>sys</code>, <code>postgres</code>, <code>template0</code>…) están protegidas.",
                "System databases (<code>mysql</code>, <code>sys</code>, <code>postgres</code>, <code>template0</code>…) are protected.",
            ),
            T(
                "En PostgreSQL, las conexiones activas se pueden cortar antes del <code>DROP</code> de forma explícita.",
                "In PostgreSQL, active connections can be explicitly terminated before the <code>DROP</code>.",
            ),
        ),
        (
            ("2 min", T("vida del token de borrado", "drop token lifetime")),
            ("3/min", T("borrados por minuto", "drops per minute")),
        ),
        Shot(
            "charsets-catalog.webp",
            T(
                "Catálogo global de charsets y collations habilitados por motor",
                "Global catalog of enabled charsets and collations per engine",
            ),
            "/admin?tab=charsets",
        ),
    ),
    Feature(
        "usuarios",
        T("Usuarios del motor por identidad física", "Engine users by physical identity"),
        T(
            "Los usuarios del motor se gestionan por usuario y host, estén adoptados o no. Puedes crearlos, agregarles hosts, cambiar su contraseña en uno o en todos los hosts, y revelar una contraseña solo si la fijó el propio gateway, con la intención auditada antes de entregarla.",
            "Engine users are managed by user and host, whether adopted or not. You can create them, add hosts, change their password on one or every host, and reveal a password only if the gateway set it, with the intent audited before it is handed over.",
        ),
        (
            T(
                "MySQL usa <code>'usuario'@'host'</code>; PostgreSQL usa roles sin host.",
                "MySQL uses <code>'user'@'host'</code>; PostgreSQL uses host-less roles.",
            ),
            T(
                "«Definir contraseña» la guarda en el gateway sin tocar el motor.",
                "“Set password” stores it in the gateway without touching the engine.",
            ),
            T(
                "La cuenta pseudo-root del propio gateway está protegida contra cambios.",
                "The gateway's own pseudo-root account is protected against changes.",
            ),
        ),
        (),
        Shot(
            "server-users.webp",
            T(
                "Usuarios del motor de un servidor agrupados por nombre con sus hosts",
                "A server's engine users grouped by name with their hosts",
            ),
            "/servers/1?tab=users",
        ),
        extra_shots=(
            Shot(
                "engine-user-identity.webp",
                T(
                    "Ficha de un usuario del motor con su identidad y permisos efectivos",
                    "An engine user's page with its identity and effective permissions",
                ),
                "/servers/1/users/app_tienda/%25",
            ),
        ),
    ),
    Feature(
        "privilegios",
        T(
            "Privilegios con catálogo cerrado y delegación comprobada",
            "Privileges with a closed catalog and verified delegation",
        ),
        T(
            "Cada privilegio se valida contra un catálogo antes de llegar al motor, y Datum comprueba que su propia credencial pueda delegarlo. Los perfiles de permisos son plantillas por motor que aplicas a una base o a cien de una vez.",
            "Every privilege is validated against a catalog before it reaches the engine, and Datum checks that its own credential can delegate it. Permission profiles are per-engine templates you apply to one database or a hundred at once.",
        ),
        (
            T(
                "Niveles: base, tabla, columna y rutina, más schema y secuencia en PostgreSQL.",
                "Levels: database, table, column and routine, plus schema and sequence in PostgreSQL.",
            ),
            T(
                "Tres clases: permitido, auditado y denegado; <code>SUPER</code> o <code>FILE</code> se rechazan siempre.",
                "Three classes: allowed, audited and denied; <code>SUPER</code> or <code>FILE</code> are always rejected.",
            ),
            T(
                "Si no puede delegar, responde 403 antes de enviar un solo DCL.",
                "If it cannot delegate, it answers 403 before sending a single DCL statement.",
            ),
            T(
                "<code>WITH GRANT OPTION</code> se trata como privilegio sensible.",
                "<code>WITH GRANT OPTION</code> is treated as a sensitive privilege.",
            ),
        ),
        (("1–100", T("bases por aplicación de perfil", "databases per profile application")),),
        Shot(
            "privileges.webp",
            T(
                "Pestaña para otorgar o revocar privilegios a un usuario del motor",
                "Tab to grant or revoke privileges for an engine user",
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
    "tls": T("TLS y solo lectura", "TLS and read-only"),
    "introspeccion": T("Introspección", "Introspection"),
    "reconciliacion": T("Adopción", "Adoption"),
    "bases": T("Bases", "Databases"),
    "usuarios": T("Usuarios del motor", "Engine users"),
    "privilegios": T("Privilegios", "Privileges"),
}

PARITY = (
    Card(
        "users",
        T("Usuarios", "Users"),
        T(
            "<code>'u'@'host'</code> en MySQL y MariaDB; un ROLE sin host en PostgreSQL.",
            "<code>'u'@'host'</code> on MySQL and MariaDB; a host-less ROLE on PostgreSQL.",
        ),
    ),
    Card(
        "database",
        T("Dueño de una base", "Database owner"),
        T(
            "Lógico en MySQL; <code>OWNER</code> nativo en PostgreSQL.",
            "Logical on MySQL; native <code>OWNER</code> on PostgreSQL.",
        ),
        teal=True,
    ),
    Card(
        "languages",
        T("Collation", "Collation"),
        T(
            "En PostgreSQL es un locale del sistema y la base se crea desde <code>template0</code>.",
            "On PostgreSQL it is an OS locale and the database is created from <code>template0</code>.",
        ),
    ),
    Card(
        "layers",
        T("Una sola interfaz", "One interface"),
        T(
            "Una fábrica elige el adaptador por motor; el resto del gateway no distingue.",
            "A factory picks the adapter per engine; the rest of the gateway does not care.",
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
                "Las diferencias de cada motor quedan dentro de su adaptador; tú operas igual.",
                "Each engine's differences stay inside its adapter; you operate the same way.",
            ),
        )
        + cards(page, PARITY, columns=4)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Datum registra cada servidor MySQL, MariaDB o PostgreSQL con una credencial pseudo-root cifrada y solo se conecta cuando hace falta. Compara lo que existe de verdad en el motor con lo que gestiona, y te deja adoptar, crear y otorgar sin regalar privilegios por defecto.",
            "Datum registers each MySQL, MariaDB or PostgreSQL server with an encrypted pseudo-root credential and only connects when needed. It compares what really exists on the engine with what it manages, and lets you adopt, create and grant without handing out privileges by default.",
        ),
        Shot(
            "server-detail.webp",
            T(
                "Ficha de un servidor con sus bases y el estado de adopción de cada una",
                "A server page with its databases and the adoption status of each",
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
    "Registro cifrado de servidores, introspección sin leer filas, adopción, usuarios del motor y privilegios con paridad entre MySQL, MariaDB y PostgreSQL.",
    "Encrypted server registration, introspection without reading rows, adoption, engine users and privileges with parity across MySQL, MariaDB and PostgreSQL.",
)
