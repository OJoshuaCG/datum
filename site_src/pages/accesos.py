"""Accesos y gobierno. Fuente: docs/features/authorization.md, authentication.md, environments.md,
encryption.md, docs/api-reference.md §13 y §25, y en el frontend docs/authorization.md,
capability-grants.md y separation-of-duties.md."""

from detail import DetailPage, render_detail
from layout import Feature, Page, Shot, T, area, esc, section_head

AREA = area("accesos")

FEATURES = (
    Feature(
        "usuarios",
        T("Personas, no cuentas compartidas", "People, not shared accounts"),
        T(
            "Los usuarios del gateway son las personas que entran a Datum, distintos de las cuentas del motor. Solo un administrador de accesos los crea, y cada persona activa su cuenta con una invitación de un solo uso: nadie recibe una contraseña elegida por otro.",
            "Gateway users are the people who sign in to Datum, separate from engine accounts. Only an access administrator creates them, and each person activates their account with a single-use invitation: nobody receives a password chosen by someone else.",
        ),
        (
            T(
                "Aceptar una invitación responde igual ante cualquier falla, para no revelar qué cuentas existen.",
                "Accepting an invitation answers the same way on any failure, so it does not reveal which accounts exist.",
            ),
            T(
                "Una cuenta se desactiva, nunca se borra: ningún nombre de usuario se reutiliza.",
                "An account is deactivated, never deleted: no username is ever reused.",
            ),
            T(
                "No se puede desactivar al último administrador de accesos.",
                "The last access administrator cannot be deactivated.",
            ),
        ),
        (("48 h", T("vida de una invitación", "invitation lifetime")),),
        Shot(
            "gateway-users.webp",
            T(
                "Usuarios del gateway con su rol y sus capacidades globales",
                "Gateway users with their role and global capabilities",
            ),
            "/gateway-users",
            dark_image="gateway-users-dark.webp",
        ),
    ),
    Feature(
        "roles",
        T(
            "Tres roles en cadena y dos globales que no se mezclan",
            "Three chained roles and two globals that do not mix",
        ),
        T(
            "Cada persona tiene un rol base: viewer lee estructura, operator suma escritura que no destruye ni divulga y owner suma todo lo operativo, incluido lo destructivo. Aparte hay dos globales con deberes distintos, que ningún rol trae incluidos.",
            "Each person has a base role: viewer reads structure, operator adds writes that neither destroy nor disclose, and owner adds everything operational, destructive actions included. Separately there are two globals with distinct duties, which no role includes.",
        ),
        (
            T(
                "<strong>access_admin</strong>: usuarios, accesos, capacidades puntuales, tokens y sesiones ajenas. No opera bases.",
                "<strong>access_admin</strong>: users, access, one-off capabilities, tokens and other people's sessions. It does not operate databases.",
            ),
            T(
                "<strong>security_officer</strong>: servidores, catálogos, entornos y canales; lee la auditoría y rota el cifrado. No administra usuarios.",
                "<strong>security_officer</strong>: servers, catalogs, environments and channels; reads the audit log and rotates encryption. It does not manage users.",
            ),
            T(
                "Lo que otorga cada rol sale del catálogo del servidor, no de una lista en la interfaz.",
                "What each role grants comes from the server's catalog, not from a list in the interface.",
            ),
        ),
        (("46", T("capacidades declaradas", "declared capabilities")),),
        Shot(
            "roles-capabilities.webp",
            T("Roles y capacidades del gateway", "Gateway roles and capabilities"),
            "/gateway-users?tab=roles",
        ),
    ),
    Feature(
        "alcance",
        T(
            "Dos capas: ¿puede hacerlo, y puede hacerlo aquí?",
            "Two layers: can they do it, and can they do it here?",
        ),
        T(
            "Cada endpoint declara qué capacidad exige. La capa 1 pregunta si la persona podría hacerlo en algún lado; la capa 2, si puede hacerlo en este destino concreto. Un rol por entorno o por servidor reemplaza al rol base en ese alcance.",
            "Every endpoint declares which capability it requires. Layer 1 asks whether the person could do it anywhere; layer 2, whether they can do it on this specific target. A role per environment or per server replaces the base role in that scope.",
        ),
        (
            T(
                "Si dos roles aplican al mismo destino, manda el más restrictivo.",
                "If two roles apply to the same target, the most restrictive one wins.",
            ),
            T(
                "Una base sin entorno cuenta como del entorno más protegido.",
                "A database without an environment counts as belonging to the most protected one.",
            ),
            T(
                "Clonar, exportar o comparar exige la capacidad en ambos extremos.",
                "Cloning, exporting or comparing requires the capability on both ends.",
            ),
            T(
                "CI rechaza cualquier ruta que no declare su capacidad.",
                "CI rejects any route that does not declare its capability.",
            ),
        ),
        (),
        Shot(
            "gateway-user-access.webp",
            T(
                "Editor de accesos con capacidades globales, permisos por alcance y acceso efectivo",
                "Access editor with global capabilities, scoped permissions and effective access",
            ),
            "/gateway-users/5/accesos",
        ),
    ),
    Feature(
        "cuatro-ojos",
        T(
            "Toda elevación espera a una segunda persona",
            "Every elevation waits for a second person",
        ),
        T(
            "Dar owner, una capacidad global, una capacidad sensible o una excepción de emergencia es una elevación, y queda pendiente hasta que otro administrador de accesos la apruebe. Lo que no eleva se aplica en el acto, y quitar accesos nunca espera a nadie.",
            "Granting owner, a global capability, a sensitive capability or an emergency exception is an elevation, and it stays pending until another access administrator approves it. Whatever does not elevate applies immediately, and removing access never waits for anyone.",
        ),
        (
            T(
                "No aprueba quien lo pidió ni la persona afectada.",
                "Neither the requester nor the affected person can approve.",
            ),
            T(
                "Si el acceso cambió desde el pedido, la solicitud se cancela sola.",
                "If the access changed since the request, the request cancels itself.",
            ),
            T(
                "Las capacidades puntuales se dan sobre un solo entorno o servidor, sin cambiar el rol.",
                "One-off capabilities are granted on a single environment or server, without changing the role.",
            ),
            T(
                "Una instalación nueva abre una ventana de arranque de 72 h que se cierra para siempre con el segundo administrador.",
                "A new install opens a 72 h bootstrap window that closes for good with the second administrator.",
            ),
        ),
        (
            (T("7 días", "7 days"), T("para decidir una solicitud", "to decide a request")),
            ("100", T("solicitudes por lote", "requests per batch")),
        ),
        Shot(
            "access-requests.webp",
            T(
                "Solicitudes de elevación pendientes de un segundo aprobador",
                "Elevation requests pending a second approver",
            ),
            "/gateway-users?tab=pending",
        ),
    ),
    Feature(
        "separacion",
        T(
            "Separación de deberes, con salida de emergencia",
            "Separation of duties, with an emergency exit",
        ),
        T(
            "Quien escribe la política no puede operar producción ni repartir accesos: security_officer no convive con owner ni con access_admin en la misma cuenta. Para casos urgentes hay una excepción con motivo y vencimiento, que también es una elevación.",
            "Whoever writes policy cannot operate production or hand out access: security_officer cannot share an account with owner or access_admin. For urgent cases there is an exception with a reason and an expiry, which is itself an elevation.",
        ),
        (
            T(
                "Un cambio que rompe una regla responde <code>409 access.sod_conflict</code>.",
                "A change that breaks a rule answers <code>409 access.sod_conflict</code>.",
            ),
            T(
                "La excepción pide un motivo de 20 a 500 caracteres.",
                "The exception requires a 20 to 500 character reason.",
            ),
            T(
                "Una combinación prohibida sin excepción pierde las capacidades de seguridad al leerse.",
                "A forbidden combination without an exception loses the security capabilities when read.",
            ),
        ),
        (("1–168 h", T("duración de la excepción", "exception duration")),),
        Shot(
            "separation-of-duties.webp",
            T(
                "Reglas de separación de deberes y excepciones vigentes",
                "Separation of duties rules and active exceptions",
            ),
            "/gateway-users?tab=sod",
        ),
    ),
    Feature(
        "sesion",
        T("Sesiones del lado del servidor y step-up", "Server-side sessions and step-up"),
        T(
            "La sesión vive en el servidor y la cookie solo lleva un identificador firmado. Para acciones sensibles vuelves a confirmar tu contraseña, y esa ventana no se alarga con el uso.",
            "The session lives on the server and the cookie only carries a signed identifier. For sensitive actions you confirm your password again, and that window does not extend with use.",
        ),
        (
            T(
                "Contraseñas con Argon2id; cookie httpOnly con <code>same_site=lax</code>.",
                "Passwords with Argon2id; httpOnly cookie with <code>same_site=lax</code>.",
            ),
            T(
                "Toda escritura exige el header CSRF y un origen permitido; el servidor recalcula el token.",
                "Every write requires the CSRF header and an allowed origin; the server recomputes the token.",
            ),
            T(
                "Login limitado por IP, por IP más usuario y por usuario.",
                "Login rate-limited per IP, per IP plus user and per user.",
            ),
            T(
                "Cinco fallos seguidos de step-up revocan la sesión.",
                "Five consecutive step-up failures revoke the session.",
            ),
        ),
        (
            ("12 h", T("sesión máxima", "maximum session")),
            ("60 min", T("de inactividad", "of inactivity")),
            ("5 min", T("ventana de step-up", "step-up window")),
        ),
        Shot(
            "my-account.webp",
            T(
                "Mi acceso: rol base y permisos por entorno y servidor",
                "My access: base role and per-environment and per-server permissions",
            ),
            "/mi-cuenta",
        ),
    ),
    Feature(
        "entornos",
        T(
            "Entornos con política que el servidor hace cumplir",
            "Environments with a policy the server enforces",
        ),
        T(
            "Un entorno clasifica cada base y, a diferencia de una etiqueta, lleva una política. Producción nace bloqueando las migraciones destructivas, y cada entorno decide además si sus bases son alcanzables por agentes de IA.",
            "An environment classifies each database and, unlike a label, carries a policy. Production starts out blocking destructive migrations, and each environment also decides whether its databases are reachable by AI agents.",
        ),
        (
            T(
                "Se siembran <code>local</code>, <code>development</code>, <code>staging</code> y <code>production</code>.",
                "<code>local</code>, <code>development</code>, <code>staging</code> and <code>production</code> are seeded.",
            ),
            T(
                "<code>force</code> no saltea el bloqueo: es override de cuarentena y nada más.",
                "<code>force</code> does not bypass the block: it is a quarantine override and nothing else.",
            ),
            T(
                "Debilitar un entorno exige repetir su slug.",
                "Weakening an environment requires retyping its slug.",
            ),
        ),
        (),
        Shot(
            "environments.webp",
            T(
                "Entornos con su política y las bases asignadas",
                "Environments with their policy and assigned databases",
            ),
            "/admin?tab=environments",
        ),
    ),
    Feature(
        "auditoria",
        T(
            "Auditoría que se puede seguir hasta el request",
            "An audit log you can follow down to the request",
        ),
        T(
            "La auditoría registra cambios de acceso con su antes y después, autenticación, denegaciones y acciones de tokens. La lee security_officer, no quien cambia los accesos, y cada entrada se cruza con los logs por su Request ID.",
            "The audit log records access changes with their before and after, authentication, denials and token actions. It is read by security_officer, not by whoever changes access, and each entry is cross-referenced with the logs through its Request ID.",
        ),
        (
            T(
                "Filtros por acción, tipo de actor, estado, Request ID y fechas.",
                "Filters by action, actor type, status, Request ID and dates.",
            ),
            T(
                "Los filtros viven en la URL, así que una búsqueda se comparte tal cual.",
                "Filters live in the URL, so a search can be shared as is.",
            ),
        ),
        (),
        Shot(
            "audit-log.webp",
            T(
                "Registro de auditoría con las operaciones recientes y su resultado",
                "Audit log with recent operations and their outcome",
            ),
            "/audit-log",
        ),
        extra_shots=(
            Shot(
                "audit-detail.webp",
                T("Detalle de una entrada de auditoría", "Detail of an audit log entry"),
                "/audit-log?entrada=12",
            ),
        ),
    ),
    Feature(
        "cifrado",
        T(
            "Cifrado rotable y recuperación controlada",
            "Rotatable encryption and controlled recovery",
        ),
        T(
            "Las credenciales pseudo-root se cifran con Fernet usando una clave derivada por HKDF-SHA256. La rotación cambia la clave de datos y vuelve a cifrar todo sin reiniciar el servicio.",
            "Pseudo-root credentials are encrypted with Fernet using an HKDF-SHA256 derived key. Rotation changes the data key and re-encrypts everything without restarting the service.",
        ),
        (
            T(
                "Rotar el cifrado es una capacidad exclusiva de security_officer.",
                "Rotating encryption is a security_officer-only capability.",
            ),
            T(
                "<code>ADMIN_RECOVERY=1</code> devuelve solo el rol de administrador de accesos y reabre la ventana de arranque.",
                "<code>ADMIN_RECOVERY=1</code> restores only the access administrator role and reopens the bootstrap window.",
            ),
            T(
                "La recuperación no toca la contraseña: recupera a quien la tiene.",
                "Recovery does not touch the password: it recovers whoever holds it.",
            ),
        ),
        (),
        Shot(
            "crypto.webp",
            T(
                "Rotación del cifrado en la administración",
                "Encryption rotation in the administration area",
            ),
            "/admin?tab=crypto",
        ),
    ),
)

TOC = {
    "usuarios": T("Usuarios", "Users"),
    "roles": T("Roles", "Roles"),
    "alcance": T("Alcance", "Scope"),
    "cuatro-ojos": T("Cuatro ojos", "Four eyes"),
    "separacion": T("Separación de deberes", "Separation of duties"),
    "sesion": T("Sesión", "Session"),
    "entornos": T("Entornos", "Environments"),
    "auditoria": T("Auditoría", "Audit log"),
    "cifrado": T("Cifrado", "Encryption"),
}

# Matriz resumida de qué puede cada rol. Sale de docs/features/authorization.md §1.
ROLE_MATRIX: tuple[tuple[T, tuple[bool, bool, bool, bool, bool]], ...] = (
    (
        T("Leer estructura e inventario", "Read structure and inventory"),
        (True, True, True, False, False),
    ),
    (
        T("Crear bases, usuarios y versiones", "Create databases, users and versions"),
        (False, True, True, False, False),
    ),
    (
        T(
            "Aplicar migraciones y operaciones destructivas",
            "Apply migrations and destructive operations",
        ),
        (False, False, True, False, False),
    ),
    (
        T("Administrar usuarios y accesos", "Manage users and access"),
        (False, False, False, True, False),
    ),
    (
        T("Registrar servidores y escribir la política", "Register servers and write policy"),
        (False, False, False, False, True),
    ),
    (
        T("Leer la auditoría y rotar el cifrado", "Read the audit log and rotate encryption"),
        (False, False, False, False, True),
    ),
)


def role_matrix(page: Page) -> str:
    headers = ("viewer", "operator", "owner", "access_admin", "security_officer")
    yes = page.attr(T("Sí", "Yes"))
    no = page.attr(T("No", "No"))
    head = "".join(f'<th scope="col"><code>{esc(name)}</code></th>' for name in headers)
    rows = "".join(
        f"<tr>{page.tag('th', label, extra=chr(115) + 'cope=' + chr(34) + 'row' + chr(34))}"
        + "".join(
            f'<td><span class="mark {"mark-yes" if allowed else "mark-no"}" role="img" aria-label="{yes if allowed else no}" data-i18n-attrs="aria-label">{"✓" if allowed else "—"}</span></td>'
            for allowed in flags
        )
        + "</tr>"
        for label, flags in ROLE_MATRIX
    )
    return (
        '<div class="table-wrap reveal"><table class="matrix">'
        f"<thead><tr>{page.tag('th', T('Acción', 'Action'), extra=chr(115) + 'cope=' + chr(34) + 'col' + chr(34))}{head}</tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
    )


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="matriz"><div class="container">'
        + section_head(
            page,
            T("De un vistazo", "At a glance"),
            T("Quién puede qué", "Who can do what"),
            T(
                "Resumen de los roles base y de lo que suma cada global, que siempre va encima de un rol base. Los alcances por entorno o servidor y las capacidades puntuales afinan esta tabla para cada persona.",
                "Summary of the base roles and of what each global adds, always on top of a base role. Per-environment or per-server scopes and one-off capabilities fine-tune this table for each person.",
            ),
        )
        + role_matrix(page)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "En Datum cada permiso es una capacidad declarada que el servidor revisa en cada petición. Los cambios sensibles necesitan una segunda persona, quien escribe la política no puede operar, y todo queda auditado.",
            "In Datum every permission is a declared capability the server checks on every request. Sensitive changes need a second person, whoever writes policy cannot operate, and everything is audited.",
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
    "Roles con alcance, segundo aprobador para toda elevación, separación de deberes, sesiones con step-up, entornos con política, auditoría y cifrado rotable.",
    "Scoped roles, a second approver for every elevation, separation of duties, sessions with step-up, environments with policy, an audit log and rotatable encryption.",
)
