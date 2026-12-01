"""Portada: qué es Datum, por qué importa y a qué área ir a mirar en detalle."""

from layout import (
    AREAS,
    BACKEND_REPO,
    FRONTEND_REPO,
    Card,
    Page,
    Shot,
    T,
    browser_shot,
    esc,
    github_mark,
    guards,
    icon,
    section_head,
)

# Cifras contadas sobre el código el día que se generó el sitio (no se actualizan solas):
# endpoints del openapi.json con MCP e integración encendidos, miembros de `Capability` en
# app/services/capability_catalog.py, archivos en alembic/versions y `def test_` bajo tests/.
STATS: tuple[tuple[str, T], ...] = (
    (
        "3",
        T(
            "motores con paridad: MySQL, MariaDB y PostgreSQL",
            "engines with parity: MySQL, MariaDB and PostgreSQL",
        ),
    ),
    ("250+", T("endpoints en la API versionada", "endpoints in the versioned API")),
    ("46", T("capacidades declaradas, una por acción", "declared capabilities, one per action")),
    (
        "5",
        T(
            "roles: tres en cadena y dos globales separados",
            "roles: three chained and two separate globals",
        ),
    ),
    ("4,400+", T("funciones de prueba en el backend", "test functions in the backend")),
    ("27", T("módulos de funcionalidad en la SPA", "feature modules in the SPA")),
)

COMPARISONS: tuple[tuple[T, T, T, T], ...] = (
    (
        T("Scripts a mano por SSH", "Hand-run scripts over SSH"),
        T(
            "Cada quien corre su SQL y nadie sabe qué versión quedó en cada base.",
            "Everyone runs their own SQL and nobody knows which version each database ended up with.",
        ),
        T("Versiones aplicadas con checkpoint", "Versions applied with a checkpoint"),
        T(
            "Cada base sabe en qué versión está, dentro de sí misma, y el gateway lo muestra base por base.",
            "Each database knows its version, inside itself, and the gateway shows it database by database.",
        ),
    ),
    (
        T("La contraseña root en un chat", "The root password in a chat"),
        T(
            "Quien tiene la credencial puede hacer cualquier cosa en cualquier servidor.",
            "Whoever holds the credential can do anything on any server.",
        ),
        T("Credencial cifrada y capacidades", "Encrypted credential and capabilities"),
        T(
            "La pseudo-root se cifra en reposo y nunca vuelve; cada persona puede solo lo que su rol le da, donde se lo da.",
            "The pseudo-root is encrypted at rest and never comes back; each person can only do what their role allows, where it allows it.",
        ),
    ),
    (
        T("Un DROP en producción por error", "A DROP in production by mistake"),
        T(
            "Un descuido o un script equivocado borra datos reales sin que nadie lo frene.",
            "A slip or the wrong script deletes real data with nobody stopping it.",
        ),
        T("Bloqueo y segundo aprobador", "Block and second approver"),
        T(
            "Producción bloquea el SQL destructivo hasta que otra persona lo apruebe, y ningún interruptor lo saltea.",
            "Production blocks destructive SQL until someone else approves it, and no switch bypasses that.",
        ),
    ),
    (
        T("Una migración que muere a medias", "A migration that dies halfway"),
        T(
            "MySQL no tiene DDL transaccional: queda medio aplicada y el reintento choca consigo mismo.",
            "MySQL has no transactional DDL: it ends up half-applied and the retry collides with itself.",
        ),
        T("Cuarentena y recuperación guiada", "Quarantine and guided recovery"),
        T(
            "La base se aísla, el avance queda guardado por sentencia y un panel explica qué pasó y qué hacer.",
            "The database is isolated, progress is saved per statement and a panel explains what happened and what to do.",
        ),
    ),
    (
        T("Nadie sabe quién hizo qué", "Nobody knows who did what"),
        T(
            "Los cambios ocurren fuera de cualquier registro y se reconstruyen de memoria.",
            "Changes happen outside any record and are rebuilt from memory.",
        ),
        T("Auditoría con Request ID", "Audit log with Request ID"),
        T(
            "Cada operación sensible queda registrada con actor, destino y resultado, incluidos los intentos negados.",
            "Every sensitive operation is recorded with actor, target and outcome, denied attempts included.",
        ),
    ),
)

GUARDS: tuple[Card, ...] = (
    Card(
        "shield-check",
        T("Decide el servidor", "The server decides"),
        T(
            "Cada endpoint declara su capacidad y CI rechaza la ruta que no lo haga. La interfaz solo anticipa.",
            "Every endpoint declares its capability and CI rejects any route that does not. The interface only anticipates.",
        ),
    ),
    Card(
        "user-check",
        T("Cuatro ojos", "Four eyes"),
        T(
            "Dar owner, una global o una capacidad sensible queda pendiente hasta que otra persona lo apruebe.",
            "Granting owner, a global or a sensitive capability stays pending until someone else approves it.",
        ),
    ),
    Card(
        "users",
        T("Separación de deberes", "Separation of duties"),
        T(
            "Quien escribe la política y lee la auditoría no puede operar producción ni repartir accesos.",
            "Whoever writes policy and reads the audit log cannot operate production or hand out access.",
        ),
    ),
    Card(
        "alert",
        T("Producción protegida", "Protected production"),
        T(
            "El SQL destructivo espera una aprobación ajena; force es solo override de cuarentena.",
            "Destructive SQL waits for someone else's approval; force is only a quarantine override.",
        ),
    ),
    Card(
        "eye-off",
        T("Introspección sin filas", "Introspection without rows"),
        T(
            "Inspeccionar lee estructura. Lo que sí mueve datos es explícito, confirmado y auditado.",
            "Inspecting reads structure. Whatever does move data is explicit, confirmed and audited.",
        ),
    ),
    Card(
        "key",
        T("Cifrado rotable", "Rotatable encryption"),
        T(
            "Fernet con clave derivada por HKDF; la rotación vuelve a cifrar todo sin reiniciar.",
            "Fernet with an HKDF-derived key; rotation re-encrypts everything without a restart.",
        ),
    ),
)


def plane_diagram(page: Page) -> str:
    """Diagrama del plano de control: la SPA, el gateway y tres motores, con flujo animado."""
    label = page.attr(
        T(
            "Diagrama: la SPA habla con el gateway, y el gateway con MySQL, MariaDB y PostgreSQL",
            "Diagram: the SPA talks to the gateway, and the gateway to MySQL, MariaDB and PostgreSQL",
        )
    )
    spa = page.texts.register(T("Tu equipo", "Your team"))
    managed = page.texts.register(T("plano gestionado", "managed plane"))
    control = page.texts.register(T("plano de control", "control plane"))
    return f"""
<svg class="plane-diagram" viewBox="0 0 520 380" role="img" aria-label="{label}" data-i18n-attrs="aria-label">
  <path class="wire" d="M120 190 H200"/>
  <path class="wire" d="M320 190 C370 190 370 70 420 70"/>
  <path class="wire" d="M320 190 H420"/>
  <path class="wire" d="M320 190 C370 190 370 310 420 310"/>
  <path class="pulse" d="M120 190 H200" style="stroke-dasharray:10 70;animation-duration:1.6s"/>
  <path class="pulse pulse-teal" d="M320 190 C370 190 370 70 420 70"/>
  <path class="pulse pulse-teal" d="M320 190 H420"/>
  <path class="pulse pulse-teal" d="M320 190 C370 190 370 310 420 310"/>
  <rect class="node" x="20" y="150" width="100" height="80" rx="14"/>
  <g transform="translate(58 162)"><rect class="glyph" x="0" y="0" width="24" height="17" rx="3"/><path class="glyph" d="M8 22h8M12 17v5"/></g>
  <text class="label" x="70" y="206" text-anchor="middle" data-i18n>{spa}</text>
  <text class="sublabel" x="70" y="221" text-anchor="middle">SPA</text>
  <circle class="halo" cx="260" cy="190" r="86"/>
  <rect class="node-core" x="200" y="140" width="120" height="100" rx="18"/>
  <g transform="translate(248 154)"><path class="glyph glyph-core" d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path class="glyph glyph-core" d="m8 11 3 3 5-5"/></g>
  <text class="label" x="260" y="200" text-anchor="middle">Datum</text>
  <text class="sublabel" x="260" y="216" text-anchor="middle" data-i18n>{control}</text>
  <text class="sublabel" x="260" y="230" text-anchor="middle">FastAPI</text>
  <rect class="node" x="420" y="38" width="90" height="64" rx="12"/>
  <text class="label" x="465" y="76" text-anchor="middle">MySQL</text>
  <rect class="node" x="420" y="158" width="90" height="64" rx="12"/>
  <text class="label" x="465" y="196" text-anchor="middle">MariaDB</text>
  <rect class="node" x="420" y="278" width="90" height="64" rx="12"/>
  <text class="label" x="465" y="316" text-anchor="middle">PostgreSQL</text>
  <text class="sublabel" x="465" y="364" text-anchor="middle" data-i18n>{managed}</text>
</svg>"""


def render(page: Page) -> str:
    hero_shot = Shot(
        "servers.webp",
        T(
            "Listado de servidores registrados en Datum, con su motor y estado de conexión",
            "List of servers registered in Datum, with their engine and connection status",
        ),
        "datum.example.com/servers",
        dark_image="servers-dark.webp",
    )
    stats = "".join(
        f"<li><strong>{esc(value)}</strong>{page.tag('span', label)}</li>" for value, label in STATS
    )
    compare_rows = "".join(
        '<div class="compare-row reveal">'
        f'<div class="compare-cell compare-before">{icon("x-circle")}<div>{page.tag("strong", before_title)}{page.tag("p", before_body)}</div></div>'
        f'<div class="compare-arrow" aria-hidden="true">{icon("arrow")}</div>'
        f'<div class="compare-cell compare-after">{icon("check-circle")}<div>{page.tag("strong", after_title)}{page.tag("p", after_body)}</div></div>'
        "</div>"
        for before_title, before_body, after_title, after_body in COMPARISONS
    )
    area_cards = "".join(
        f'<a class="area-card reveal" href="{item.file}">'
        f'<div class="thumb"><img src="assets/screenshots/{item.thumb}" alt="" loading="lazy" width="1440" height="900"/></div>'
        f'<div class="area-body"><h3>{icon(item.icon)}{page.tag("span", item.title)}</h3>{page.tag("p", item.summary)}'
        f"<ul>{''.join(page.tag('li', highlight) for highlight in item.highlights)}</ul>"
        f'<span class="area-link">{page.tag("span", T("Explorar", "Explore"))}{icon("arrow")}</span></div></a>'
        for item in AREAS
    )
    steps = (
        (
            T("Registra el servidor", "Register the server"),
            T(
                "Host, puerto, motor y una credencial pseudo-root que se guarda cifrada. Una prueba de conexión la valida.",
                "Host, port, engine and a pseudo-root credential stored encrypted. A connection test validates it.",
            ),
        ),
        (
            T("Adopta lo que ya existe", "Adopt what already exists"),
            T(
                "La reconciliación compara el motor con el inventario: adoptas sin recrear, clasificas por proyecto y entorno.",
                "Reconciliation compares the engine with the inventory: you adopt without recreating and classify by project and environment.",
            ),
        ),
        (
            T("Versiona con un blueprint", "Version with a blueprint"),
            T(
                "Deltas SQL numerados en estilo MySQL, traducidos solos a PostgreSQL, o un snapshot de una base existente.",
                "Numbered SQL deltas in MySQL style, translated to PostgreSQL automatically, or a snapshot of an existing database.",
            ),
        ),
        (
            T("Aplica a muchas bases", "Apply to many databases"),
            T(
                "Dry-run primero, luego a una base, a un entorno o a todas, con checkpoint por sentencia y cuarentena.",
                "Dry run first, then one database, one environment or all of them, with a per-statement checkpoint and quarantine.",
            ),
        ),
    )
    steps_html = "".join(
        f'<li class="reveal">{page.tag("h3", title)}{page.tag("p", body)}</li>'
        for title, body in steps
    )

    return f"""
<section class="hero" id="inicio">
  <div class="container">
    <div class="hero-grid">
      <div>
        <span class="eyebrow">MySQL · MariaDB · PostgreSQL</span>
        <h1><span data-i18n>{page.texts.register(T("El plano de control", "The control plane"))}</span> <span class="gradient-text" data-i18n>{page.texts.register(T("de tu parque de bases de datos", "for your database fleet"))}</span></h1>
        {page.tag("p", T("Datum registra tus servidores con una credencial pseudo-root y administra lo que vive adentro: bases, usuarios del motor, privilegios y el versionado del esquema de muchas bases a la vez. Sin cliente SQL, sin SSH y con cada operación pasando por guardas, aprobaciones y auditoría.", "Datum registers your servers with a pseudo-root credential and manages what lives inside them: databases, engine users, privileges and schema versioning across many databases at once. No SQL client, no SSH, and every operation goes through guards, approvals and an audit log."), "lead")}
        <div class="button-row">
          <a class="button button-primary" href="#areas">{page.tag("span", T("Explorar funcionalidades", "Explore the features"))}{icon("arrow")}</a>
          <a class="button button-outline" href="{BACKEND_REPO}">{github_mark()}<span>Backend</span></a>
          <a class="button button-outline" href="{FRONTEND_REPO}">{github_mark()}<span>Frontend</span></a>
        </div>
        <ul class="hero-meta" aria-label="{page.attr(T("Características destacadas", "Highlights"))}" data-i18n-attrs="aria-label">
          <li class="chip"><span class="dot" aria-hidden="true"></span>{page.tag("span", T("Esquemas versionados", "Versioned schemas"))}</li>
          <li class="chip"><span class="dot" aria-hidden="true"></span>{page.tag("span", T("Cuatro ojos en lo sensible", "Four eyes on what matters"))}</li>
          <li class="chip"><span class="dot" aria-hidden="true"></span>{page.tag("span", T("Introspección sin leer filas", "Introspection without reading rows"))}</li>
          <li class="chip"><span class="dot" aria-hidden="true"></span>{page.tag("span", T("Listo para agentes de IA", "Ready for AI agents"))}</li>
        </ul>
      </div>
      <div class="reveal">{plane_diagram(page)}</div>
    </div>
    <div class="showcase reveal">{browser_shot(page, hero_shot, lazy=False)}</div>
  </div>
</section>

<section aria-label="{page.attr(T("Datum en cifras", "Datum in numbers"))}" data-i18n-attrs="aria-label" style="padding-top:2rem">
  <div class="container">
    <ul class="stats reveal">{stats}</ul>
    {page.tag("p", T("Contado sobre el código fuente de ambos repositorios.", "Counted on the source code of both repositories."), "stats-note")}
  </div>
</section>

<section class="section-alt" aria-labelledby="problema-titulo">
  <div class="container">
    {section_head(page, T("Por qué existe", "Why it exists"), T("Administrar bases de terceros no debería depender de la memoria de nadie", "Managing third-party databases should not depend on anyone's memory"), T("Cada operación de Datum corre sobre la producción de alguien. Por eso convierte los hábitos riesgosos del día a día en flujos con red de seguridad.", "Every Datum operation runs on someone's production. That is why it turns risky day-to-day habits into flows with a safety net."), title_id="problema-titulo")}
    <div class="compare">
      <div class="compare-head" aria-hidden="true">{page.tag("span", T("Sin Datum", "Without Datum"))}<span></span>{page.tag("span", T("Con Datum", "With Datum"))}</div>
      {compare_rows}
    </div>
  </div>
</section>

<section id="areas" aria-labelledby="areas-titulo">
  <div class="container">
    {section_head(page, T("Funcionalidades", "Features"), T("Seis áreas, una sola puerta", "Six areas, one single door"), T("Cada área tiene su propia página con capturas reales de la aplicación y los detalles de cómo funciona por dentro.", "Each area has its own page with real screenshots of the app and the details of how it works inside."), title_id="areas-titulo")}
    <div class="areas">{area_cards}</div>
  </div>
</section>

<section class="section-alt" id="como-funciona" aria-labelledby="como-titulo">
  <div class="container">
    {section_head(page, T("Cómo funciona", "How it works"), T("De un servidor registrado a un esquema alineado en todas tus bases", "From a registered server to a schema aligned across all your databases"), T("La SPA no tiene lógica de negocio ni de seguridad: todo lo decide el gateway, que guarda el inventario en su propia base de metadatos y habla con cada motor a través de un adaptador.", "The SPA holds no business or security logic: the gateway decides everything, keeps the inventory in its own metadata database and talks to each engine through an adapter."), title_id="como-titulo")}
    <ol class="steps">{steps_html}</ol>
  </div>
</section>

<section aria-labelledby="seguridad-titulo">
  <div class="container">
    {section_head(page, T("Prudencia operativa", "Operational caution"), T("Las barreras no son opcionales ni decorativas", "The safeguards are neither optional nor decorative"), T("Las hace cumplir el servidor en cada petición. La interfaz las anticipa y explica por qué algo está deshabilitado.", "The server enforces them on every request. The interface anticipates them and explains why something is disabled."), title_id="seguridad-titulo")}
    {guards(page, GUARDS)}
    <p class="note"><a href="accesos.html" data-i18n>{page.texts.register(T("Ver el modelo de accesos completo →", "See the full access model →"))}</a></p>
  </div>
</section>

<section aria-labelledby="cta-titulo" style="padding-top:0">
  <div class="container">
    <div class="cta-band reveal">
      <img class="logo-light" src="assets/logos/datum-emblem-light.svg" alt="" width="72" height="74"/>
      <img class="logo-dark" src="assets/logos/datum-emblem-dark.svg" alt="" width="72" height="74"/>
      {page.tag("h2", T("El blueprint es el datum; cada base, una medición", "The blueprint is the datum; each database, a measurement"), extra='id="cta-titulo"')}
      {page.tag("p", T("En geodesia, un datum es el marco de referencia contra el que se mide todo lo demás. En Datum, ese marco es el blueprint, y cada base gestionada se alinea contra él.", "In geodesy, a datum is the frame of reference everything else is measured against. In Datum, that frame is the blueprint, and every managed database is aligned against it."))}
      <div class="button-row">
        <a class="button button-primary" href="arquitectura.html#empezar">{page.tag("span", T("Levantarlo en local", "Run it locally"))}{icon("arrow")}</a>
        <a class="button button-outline" href="{BACKEND_REPO}">{github_mark()}{page.tag("span", T("Ver el código", "See the code"))}</a>
      </div>
    </div>
  </div>
</section>
"""


TITLE = T(
    "Datum: plano de control para servidores de bases de datos",
    "Datum: a control plane for database servers",
)
DESCRIPTION = T(
    "Datum administra un parque de servidores MySQL, MariaDB y PostgreSQL: bases, usuarios del motor, privilegios y versionado de esquema, con guardas por entorno, segundo aprobador y auditoría.",
    "Datum manages a fleet of MySQL, MariaDB and PostgreSQL servers: databases, engine users, privileges and schema versioning, with per-environment guards, a second approver and an audit log.",
)
