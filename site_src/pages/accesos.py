"""Accesos y gobierno. Fuente: docs/features/authorization.md, authentication.md, environments.md,
encryption.md, docs/api-reference.md §13 y §25, y en el frontend docs/authorization.md,
capability-grants.md y separation-of-duties.md.

Es una página de producto, no documentación: se cuenta el beneficio en lenguaje claro y se dejan
fuera variables de entorno, códigos de error y nombres de parámetros (esos viven en docs/).
"""

from detail import DetailPage, render_detail
from layout import Feature, Page, Shot, T, area, section_head

AREA = area("accesos")

FEATURES = (
    Feature(
        "usuarios",
        T("Cada persona con su propia cuenta", "Every person with their own account"),
        T(
            "Nada de cuentas compartidas. Cada persona entra a Datum con su usuario, que se activa con una invitación de un solo uso: nadie recibe una contraseña elegida por otra persona. Cuando alguien se va, su cuenta se desactiva y su historial se conserva.",
            "No shared accounts. Each person signs in to Datum with their own user, activated through a single-use invitation: nobody receives a password chosen by someone else. When someone leaves, their account is deactivated and their history is kept.",
        ),
        (
            T(
                "Solo quien administra accesos puede dar de alta personas.",
                "Only whoever manages access can add people.",
            ),
            T(
                "Una cuenta nunca se borra, así que ningún nombre de usuario se reutiliza.",
                "An account is never deleted, so no username is ever reused.",
            ),
            T(
                "Siempre queda al menos un administrador de accesos activo.",
                "There is always at least one active access administrator.",
            ),
        ),
        ((T("48 h", "48 h"), T("para aceptar una invitación", "to accept an invitation")),),
        Shot(
            "gateway-users.webp",
            T("Personas con acceso a Datum y su rol", "People with access to Datum and their role"),
            "/gateway-users",
            dark_image="gateway-users-dark.webp",
        ),
    ),
    Feature(
        "roles",
        T("Roles claros, de menor a mayor", "Clear roles, from least to most"),
        T(
            "Hay tres niveles para operar: quien solo consulta, quien crea y modifica sin poder borrar, y quien puede hacerlo todo. Aparte existen dos funciones especiales, una para administrar accesos y otra para la seguridad, que no se mezclan con la operación diaria.",
            "There are three levels to operate: whoever only looks, whoever creates and changes without being able to delete, and whoever can do everything. Separately there are two special functions, one to manage access and one for security, which do not mix with day-to-day operations.",
        ),
        (
            T(
                "Administrar accesos no da permiso para tocar las bases.",
                "Managing access does not grant permission to touch the databases.",
            ),
            T(
                "La función de seguridad define las reglas y revisa la auditoría, pero no administra personas.",
                "The security function defines the rules and reviews the audit log, but does not manage people.",
            ),
            T(
                "Cada acción del sistema exige un permiso concreto y declarado.",
                "Every action in the system requires a specific, declared permission.",
            ),
        ),
        (("46", T("permisos distintos, uno por acción", "distinct permissions, one per action")),),
        Shot(
            "roles-capabilities.webp",
            T("Roles y lo que permite cada uno", "Roles and what each one allows"),
            "/gateway-users?tab=roles",
        ),
    ),
    Feature(
        "alcance",
        T(
            "Permisos que dependen de dónde trabajas",
            "Permissions that depend on where you work",
        ),
        T(
            "Una persona puede ser responsable en staging y solo observadora en producción. Los permisos se asignan por entorno o por servidor, y Datum revisa en cada acción si se pueden usar sobre ese destino concreto.",
            "A person can be in charge in staging and just an observer in production. Permissions are assigned per environment or per server, and Datum checks on every action whether they apply to that specific target.",
        ),
        (
            T(
                "Si dos permisos se contradicen, gana el más restrictivo.",
                "If two permissions contradict each other, the most restrictive one wins.",
            ),
            T(
                "Una base sin clasificar se trata como si fuera de producción.",
                "An unclassified database is treated as if it were production.",
            ),
            T(
                "Copiar de un lado a otro exige permiso en ambos extremos.",
                "Copying from one place to another requires permission on both ends.",
            ),
            T(
                "Antes de guardar ves el acceso efectivo que tendrá la persona.",
                "Before saving you see the effective access the person will have.",
            ),
        ),
        (),
        Shot(
            "gateway-user-access.webp",
            T(
                "Editor de accesos con permisos por alcance y acceso efectivo",
                "Access editor with scoped permissions and effective access",
            ),
            "/gateway-users/5/accesos",
        ),
    ),
    Feature(
        "cuatro-ojos",
        T(
            "Dar más poder siempre requiere a una segunda persona",
            "Granting more power always takes a second person",
        ),
        T(
            "Hacer a alguien responsable total, darle una función especial o un permiso sensible queda pendiente hasta que otro administrador lo apruebe. Así nadie puede darse más acceso a sí mismo ni crear una cuenta títere. Quitar accesos, en cambio, es inmediato.",
            "Making someone fully in charge, giving them a special function or a sensitive permission stays pending until another administrator approves it. That way nobody can give themselves more access or create a puppet account. Removing access, on the other hand, is immediate.",
        ),
        (
            T(
                "No puede aprobar quien lo pidió ni la persona beneficiada.",
                "Neither the requester nor the beneficiary can approve.",
            ),
            T(
                "Puedes dar un permiso puntual sobre un solo entorno sin cambiar el rol de nadie.",
                "You can grant a one-off permission on a single environment without changing anyone's role.",
            ),
            T(
                "Una instalación nueva tiene un periodo inicial para armar el equipo antes de exigir la doble aprobación.",
                "A new installation has an initial period to set up the team before double approval is required.",
            ),
        ),
        ((T("7 días", "7 days"), T("para decidir una solicitud", "to decide on a request")),),
        Shot(
            "access-requests.webp",
            T(
                "Solicitudes esperando la aprobación de un segundo administrador",
                "Requests waiting for a second administrator's approval",
            ),
            "/gateway-users?tab=pending",
        ),
    ),
    Feature(
        "separacion",
        T(
            "Quien pone las reglas no las opera",
            "Whoever sets the rules does not operate under them",
        ),
        T(
            "La persona que define la política de seguridad no puede ser también quien opera producción o reparte accesos, porque podría saltarse sus propias barreras. Para una urgencia existe una excepción con motivo y fecha de vencimiento, que también necesita aprobación.",
            "The person who defines the security policy cannot also be the one operating production or handing out access, because they could bypass their own safeguards. For an emergency there is an exception with a reason and an expiry date, which also needs approval.",
        ),
        (
            T(
                "Datum rechaza cualquier combinación de funciones que rompa la regla.",
                "Datum rejects any combination of functions that breaks the rule.",
            ),
            T(
                "Las excepciones están a la vista de todos y vencen solas.",
                "Exceptions are visible to everyone and expire on their own.",
            ),
        ),
        (
            (
                T("Hasta 7 días", "Up to 7 days"),
                T("dura una excepción de emergencia", "an emergency exception lasts"),
            ),
        ),
        Shot(
            "separation-of-duties.webp",
            T(
                "Separación de funciones con una excepción de emergencia vigente",
                "Separation of duties with an active emergency exception",
            ),
            "/gateway-users?tab=sod",
        ),
    ),
    Feature(
        "sesion",
        T(
            "Sesiones seguras y una confirmación extra para lo delicado",
            "Secure sessions and an extra confirmation for sensitive actions",
        ),
        T(
            "Tu sesión vive en el servidor y vence sola por inactividad. Antes de una acción sensible, como descargar datos o aprobar un cambio destructivo, Datum te pide confirmar tu contraseña otra vez.",
            "Your session lives on the server and expires on its own after inactivity. Before a sensitive action, such as downloading data or approving a destructive change, Datum asks you to confirm your password again.",
        ),
        (
            T(
                "Las contraseñas se guardan con un algoritmo diseñado para resistir ataques.",
                "Passwords are stored with an algorithm designed to resist attacks.",
            ),
            T(
                "El inicio de sesión limita los intentos para frenar ataques de fuerza bruta.",
                "Sign-in limits attempts to stop brute-force attacks.",
            ),
            T(
                "Varios fallos seguidos al reconfirmar cierran la sesión.",
                "Several failed re-confirmations in a row end the session.",
            ),
        ),
        (
            (T("12 h", "12 h"), T("de sesión como máximo", "maximum session")),
            (T("60 min", "60 min"), T("de inactividad la cierran", "of inactivity end it")),
        ),
        Shot(
            "my-account.webp",
            T(
                "Mi acceso: rol y permisos por entorno y servidor",
                "My access: role and permissions per environment and server",
            ),
            "/mi-cuenta",
        ),
    ),
    Feature(
        "entornos",
        T("Producción se trata como producción", "Production is treated as production"),
        T(
            "Cada base se clasifica en un entorno, como desarrollo, staging o producción, y cada entorno tiene sus propias reglas. Producción bloquea los cambios destructivos hasta que alguien más los apruebe, y ningún botón de la interfaz se salta esa barrera.",
            "Each database is classified into an environment, such as development, staging or production, and each environment has its own rules. Production blocks destructive changes until someone else approves them, and no button in the interface bypasses that safeguard.",
        ),
        (
            T(
                "Relajar las reglas de un entorno pide escribir su nombre para confirmar.",
                "Relaxing an environment's rules requires typing its name to confirm.",
            ),
            T(
                "Cada entorno decide si sus bases son visibles para los asistentes de IA.",
                "Each environment decides whether its databases are visible to AI assistants.",
            ),
        ),
        (),
        Shot(
            "environments.webp",
            T(
                "Entornos con sus reglas y las bases asignadas",
                "Environments with their rules and assigned databases",
            ),
            "/admin?tab=environments",
        ),
    ),
    Feature(
        "auditoria",
        T(
            "Un registro de quién hizo qué, incluidos los intentos",
            "A record of who did what, including attempts",
        ),
        T(
            "Cada cambio de accesos, cada inicio de sesión, cada operación sensible y cada intento rechazado queda registrado con quién, cuándo, sobre qué y con qué resultado. Lo revisa la función de seguridad, no quien reparte los accesos.",
            "Every access change, every sign-in, every sensitive operation and every rejected attempt is recorded with who, when, on what and with what outcome. It is reviewed by the security function, not by whoever hands out access.",
        ),
        (
            T(
                "Los cambios de acceso guardan cómo estaban antes y cómo quedaron.",
                "Access changes keep how things were before and how they ended up.",
            ),
            T(
                "Una búsqueda se comparte con un enlace, con los filtros incluidos.",
                "A search can be shared through a link, filters included.",
            ),
            T(
                "Cada entrada se puede seguir hasta los registros técnicos del servidor.",
                "Every entry can be traced to the server's technical logs.",
            ),
        ),
        (),
        Shot(
            "audit-log.webp",
            T(
                "Registro de auditoría con las operaciones recientes",
                "Audit log with recent operations",
            ),
            "/audit-log",
        ),
        extra_shots=(
            Shot(
                "audit-detail.webp",
                T("Detalle de una entrada de auditoría", "Detail of an audit entry"),
                "/audit-log?entrada=107",
            ),
        ),
    ),
    Feature(
        "cifrado",
        T(
            "Credenciales cifradas y una salida si pierdes el acceso",
            "Encrypted credentials and a way back if you lose access",
        ),
        T(
            "Las credenciales de tus servidores se guardan cifradas, y la clave se puede rotar sin detener el servicio. Si algún día se pierden todos los administradores, existe un procedimiento de recuperación controlado que no regala más permisos de los necesarios.",
            "Your servers' credentials are stored encrypted, and the key can be rotated without stopping the service. If one day every administrator is lost, there is a controlled recovery procedure that does not hand out more permissions than needed.",
        ),
        (
            T(
                "Solo la función de seguridad puede rotar el cifrado.",
                "Only the security function can rotate encryption.",
            ),
            T(
                "La recuperación devuelve únicamente la administración de accesos.",
                "Recovery only restores access administration.",
            ),
            T(
                "Requiere acceso al servidor donde corre Datum: no se activa desde la interfaz.",
                "It requires access to the server where Datum runs: it cannot be triggered from the interface.",
            ),
        ),
        (),
        Shot("crypto.webp", T("Rotación del cifrado", "Encryption rotation"), "/admin?tab=crypto"),
    ),
)

TOC = {
    "usuarios": T("Personas", "People"),
    "roles": T("Roles", "Roles"),
    "alcance": T("Por entorno", "Per environment"),
    "cuatro-ojos": T("Doble aprobación", "Double approval"),
    "separacion": T("Separación de funciones", "Separation of duties"),
    "sesion": T("Sesión", "Session"),
    "entornos": T("Entornos", "Environments"),
    "auditoria": T("Auditoría", "Audit log"),
    "cifrado": T("Cifrado", "Encryption"),
}

# Matriz resumida de qué puede cada rol. Sale de docs/features/authorization.md §1.
ROLE_MATRIX: tuple[tuple[T, tuple[bool, bool, bool, bool, bool]], ...] = (
    (
        T("Consultar estructura e inventario", "View structure and inventory"),
        (True, True, True, False, False),
    ),
    (
        T("Crear bases, usuarios y versiones", "Create databases, users and versions"),
        (False, True, True, False, False),
    ),
    (
        T("Aplicar cambios y operaciones destructivas", "Apply changes and destructive operations"),
        (False, False, True, False, False),
    ),
    (
        T("Administrar personas y accesos", "Manage people and access"),
        (False, False, False, True, False),
    ),
    (
        T("Registrar servidores y definir las reglas", "Register servers and define the rules"),
        (False, False, False, False, True),
    ),
    (
        T("Revisar la auditoría y rotar el cifrado", "Review the audit log and rotate encryption"),
        (False, False, False, False, True),
    ),
)

ROLE_HEADERS = (
    T("Consulta", "Viewer"),
    T("Operador", "Operator"),
    T("Responsable", "Owner"),
    T("Admin. de accesos", "Access admin"),
    T("Seguridad", "Security"),
)

COL_SCOPE = 'scope="col"'
ROW_SCOPE = 'scope="row"'


def role_matrix(page: Page) -> str:
    yes = page.attr(T("Sí", "Yes"))
    no = page.attr(T("No", "No"))
    head = "".join(page.tag("th", header, extra=COL_SCOPE) for header in ROLE_HEADERS)
    rows = "".join(
        f"<tr>{page.tag('th', label, extra=ROW_SCOPE)}"
        + "".join(
            f'<td><span class="mark {"mark-yes" if allowed else "mark-no"}" role="img" '
            f'aria-label="{yes if allowed else no}" data-i18n-attrs="aria-label">'
            f"{'✓' if allowed else '—'}</span></td>"
            for allowed in flags
        )
        + "</tr>"
        for label, flags in ROLE_MATRIX
    )
    action = page.tag("th", T("Acción", "Action"), extra=COL_SCOPE)
    return (
        '<div class="table-wrap reveal"><table class="matrix">'
        f"<thead><tr>{action}{head}</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="matriz"><div class="container">'
        + section_head(
            page,
            T("De un vistazo", "At a glance"),
            T("Quién puede qué", "Who can do what"),
            T(
                "Las dos funciones especiales se suman siempre a uno de los tres roles. Los permisos por entorno o servidor ajustan esta tabla para cada persona.",
                "The two special functions are always added on top of one of the three roles. Per-environment or per-server permissions fine-tune this table for each person.",
            ),
        )
        + role_matrix(page)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Cada persona puede exactamente lo que necesita, donde lo necesita. Los cambios delicados requieren a una segunda persona, quien pone las reglas no las opera, y todo queda registrado.",
            "Each person can do exactly what they need, where they need it. Sensitive changes require a second person, whoever sets the rules does not operate under them, and everything is recorded.",
        ),
        Shot(
            "gateway-user-access.webp",
            T(
                "Editor de accesos de una persona con su acceso efectivo",
                "A person's access editor with their effective access",
            ),
            "/gateway-users/5/accesos",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Accesos y gobierno · Datum", "Access and governance · Datum")
DESCRIPTION = T(
    "Roles claros por entorno, doble aprobación para dar más poder, separación de funciones, sesiones seguras, entornos protegidos y un registro de todo.",
    "Clear roles per environment, double approval to grant more power, separation of duties, secure sessions, protected environments and a record of everything.",
)
