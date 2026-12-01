"""Arquitectura y despliegue. Fuente: docs/api-reference.md §1 y §14, docs/features/api-versioning.md,
response-format.md, rate-limiting.md, docs/dokploy-deployment.md, docker-compose.yml,
.github/workflows/*.yml y, en el frontend, docs/architecture.md, docs/deployment.md y docs/adr/."""

from detail import DetailPage, render_detail
from layout import (
    BACKEND_REPO,
    FRONTEND_REPO,
    Feature,
    Page,
    T,
    area,
    github_mark,
    icon,
    section_head,
)
from pages.home import plane_diagram

AREA = area("arquitectura")

FEATURES = (
    Feature(
        "planos",
        T("Plano de control y plano gestionado", "Control plane and managed plane"),
        T(
            "El gateway guarda el inventario y las credenciales cifradas en su propia base de metadatos; nunca guarda datos de las bases que administra. Las operaciones de inventario no tocan tus servidores, y las que sí lo hacen abren una conexión y ejecutan SQL real, marcadas con 🔌 en la interfaz.",
            "The gateway keeps the inventory and encrypted credentials in its own metadata database; it never stores data from the databases it manages. Inventory operations do not touch your servers, and those that do open a connection and run real SQL, marked with 🔌 in the interface.",
        ),
        (
            T(
                "Motores destino: MySQL, MariaDB y PostgreSQL, cada uno con su adaptador.",
                "Target engines: MySQL, MariaDB and PostgreSQL, each with its adapter.",
            ),
            T(
                "Los parámetros <code>provision</code> y <code>drop_remote</code> deciden si una operación también toca el motor.",
                "The <code>provision</code> and <code>drop_remote</code> parameters decide whether an operation also touches the engine.",
            ),
            T(
                "Cuando el motor falla, la API responde 502, 504 o 409 sin volcar el error crudo.",
                "When the engine fails, the API answers 502, 504 or 409 without dumping the raw error.",
            ),
        ),
    ),
    Feature(
        "backend",
        T("Un backend FastAPI predecible", "A predictable FastAPI backend"),
        T(
            "Rutas, controladores, modelos y servicios en capas, con la API versionada como sub-aplicación con sus propios middlewares. Todas las respuestas comparten un mismo envelope y todos los errores un mismo formato, con un código público estable.",
            "Routes, controllers, models and services in layers, with the versioned API as a sub-application with its own middlewares. Every response shares the same envelope and every error the same shape, with a stable public code.",
        ),
        (
            T(
                "<code>ApiResponse[T]</code> con <code>data</code>, <code>message</code> y <code>pagination</code>.",
                "<code>ApiResponse[T]</code> with <code>data</code>, <code>message</code> and <code>pagination</code>.",
            ),
            T(
                "Cada petición lleva un Request ID que vuelve en el header <code>X-Request-ID</code>.",
                "Every request carries a Request ID returned in the <code>X-Request-ID</code> header.",
            ),
            T(
                "Rate limiting con SlowAPI, compartido entre réplicas mediante Valkey.",
                "Rate limiting with SlowAPI, shared across replicas through Valkey.",
            ),
            T(
                "Swagger y ReDoc por versión, bajo un interruptor propio.",
                "Swagger and ReDoc per version, behind their own switch.",
            ),
        ),
        (
            ("100/min", T("límite global por defecto", "default global limit")),
            ("252", T("endpoints", "endpoints")),
        ),
    ),
    Feature(
        "metadatos",
        T(
            "Una base de metadatos con un solo head de migraciones",
            "A metadata database with a single migration head",
        ),
        T(
            "El gateway migra su propia base con Alembic al arrancar el contenedor, y CI prueba ese upgrade y su downgrade sobre MariaDB y PostgreSQL efímeros. Un guard exige que haya siempre un solo head, porque Git mezcla dos migraciones bifurcadas sin avisar.",
            "The gateway migrates its own database with Alembic when the container starts, and CI tests that upgrade and its downgrade on ephemeral MariaDB and PostgreSQL. A guard requires a single head at all times, because Git merges two forked migrations without warning.",
        ),
        (
            T(
                "Cada paso de una migración es idempotente: MySQL y MariaDB no tienen DDL transaccional.",
                "Every migration step is idempotent: MySQL and MariaDB have no transactional DDL.",
            ),
            T(
                "Las constraints se descubren por introspección, nunca por nombre escrito a mano.",
                "Constraints are discovered by introspection, never by a hand-written name.",
            ),
        ),
        (("56", T("migraciones del gateway", "gateway migrations")),),
    ),
    Feature(
        "frontend",
        T(
            "Una SPA que no da el contrato por hecho",
            "An SPA that does not take the contract for granted",
        ),
        T(
            "La SPA de React guarda el estado del servidor en TanStack Query y valida cada respuesta con Zod en tiempo de ejecución, así que un cambio de forma en el backend se detecta al instante. Un componente nunca llama a <code>fetch</code> directamente.",
            "The React SPA keeps server state in TanStack Query and validates every response with Zod at runtime, so a shape change in the backend is caught right away. A component never calls <code>fetch</code> directly.",
        ),
        (
            T(
                "Capas: contratos Zod, cliente API, servicios, hooks, componentes y páginas.",
                "Layers: Zod contracts, API client, services, hooks, components and pages.",
            ),
            T(
                "Las capacidades son una pista de interfaz: decide el servidor y toda pantalla maneja el 403.",
                "Capabilities are an interface hint: the server decides and every screen handles the 403.",
            ),
            T(
                "El step-up es reactivo: ante un 403 pide la contraseña y reenvía la petición una vez.",
                "Step-up is reactive: on a 403 it asks for the password and retries the request once.",
            ),
            T(
                "Tema claro y oscuro con colores solo por tokens.",
                "Light and dark theme with colors only through tokens.",
            ),
        ),
        (
            ("27", T("módulos de funcionalidad", "feature modules")),
            ("211", T("archivos de prueba", "test files")),
        ),
    ),
    Feature(
        "despliegue",
        T(
            "Docker Compose o Dokploy, con la SPA en el mismo origen",
            "Docker Compose or Dokploy, with the SPA on the same origin",
        ),
        T(
            "Con Docker Compose levantas la base de metadatos, Valkey, la API y nginx con TLS; en Dokploy, Traefik reemplaza a nginx. La SPA se sirve desde el mismo origen que la API porque la cookie CSRF es host-only: el contenedor del frontend hace de proxy para la API, el MCP y el health check.",
            "With Docker Compose you start the metadata database, Valkey, the API and nginx with TLS; on Dokploy, Traefik replaces nginx. The SPA is served from the same origin as the API because the CSRF cookie is host-only: the frontend container proxies the API, MCP and health check.",
        ),
        (
            T(
                "Imagen del backend con Python 3.13 y uv, multi-stage.",
                "Backend image with Python 3.13 and uv, multi-stage.",
            ),
            T(
                "SPA construida con Node y servida por nginx con fallback de rutas y CSP.",
                "SPA built with Node and served by nginx with route fallback and CSP.",
            ),
            T(
                "Un perfil de prueba agrega motores MariaDB y PostgreSQL destino.",
                "A test profile adds target MariaDB and PostgreSQL engines.",
            ),
            T(
                "<code>/health</code> para liveness y <code>/health/ready</code> que consulta la base de metadatos.",
                "<code>/health</code> for liveness and <code>/health/ready</code>, which queries the metadata database.",
            ),
        ),
    ),
    Feature(
        "ci",
        T(
            "Gates de CI que evitan que la calidad se degrade en silencio",
            "CI gates that stop quality from degrading silently",
        ),
        T(
            "Cada push pasa por Ruff, la cobertura de autorización de cada ruta, actionlint, la suite completa de pytest y detección de secretos. Otros workflows exigen un solo head de migraciones, prueban upgrade y downgrade en motores reales y corren pruebas de extremo a extremo contra MySQL, MariaDB y PostgreSQL.",
            "Every push goes through Ruff, per-route authorization coverage, actionlint, the full pytest suite and secret detection. Other workflows require a single migration head, test upgrade and downgrade on real engines and run end-to-end tests against MySQL, MariaDB and PostgreSQL.",
        ),
        (
            T(
                "Una ruta sin capacidad declarada no pasa CI.",
                "A route without a declared capability does not pass CI.",
            ),
            T(
                "Motores efímeros en el runner: MySQL 8.0, MariaDB 11 y PostgreSQL 16.",
                "Ephemeral engines on the runner: MySQL 8.0, MariaDB 11 and PostgreSQL 16.",
            ),
            T(
                "Este mismo sitio se publica desde CI en GitHub Pages.",
                "This very site is published from CI to GitHub Pages.",
            ),
        ),
        (
            ("4,400+", T("funciones de prueba", "test functions")),
            ("6", T("workflows", "workflows")),
        ),
    ),
)

TOC = {
    "planos": T("Planos", "Planes"),
    "backend": T("Backend", "Backend"),
    "metadatos": T("Metadatos", "Metadata"),
    "frontend": T("Frontend", "Frontend"),
    "despliegue": T("Despliegue", "Deployment"),
    "ci": T("CI", "CI"),
}

BACKEND_TAGS = (
    "Python 3.13",
    "FastAPI",
    "SQLAlchemy 2.0",
    "Alembic",
    "Pydantic v2",
    "sqlglot",
    "SlowAPI",
    "Valkey",
    "uv",
    "Ruff",
)
FRONTEND_TAGS = (
    "React 19",
    "TypeScript",
    "Vite",
    "TanStack Query",
    "Zod",
    "Tailwind CSS 4",
    "React Router",
    "Vitest",
    "MSW",
)


def stack_cards(page: Page) -> str:
    def tags(items: tuple[str, ...]) -> str:
        return "".join(f"<li>{item}</li>" for item in items)

    return f"""
<div class="stack">
  <article class="stack-card reveal">
    <header><h3>datum · gateway</h3><a class="repo-link" href="{BACKEND_REPO}">{github_mark()}<span>OJoshuaCG/datum</span></a></header>
    {page.tag("p", T("API versionada, adaptadores por motor, migraciones propias con Alembic y trabajos en segundo plano para clones, exportaciones y aplicaciones masivas.", "A versioned API, per-engine adapters, its own Alembic migrations and background jobs for clones, exports and bulk applies."))}
    <ul class="tags" aria-label="{page.attr(T("Tecnologías del backend", "Backend technologies"))}" data-i18n-attrs="aria-label">{tags(BACKEND_TAGS)}</ul>
  </article>
  <article class="stack-card reveal">
    <header><h3>datum-frontend · SPA</h3><a class="repo-link" href="{FRONTEND_REPO}">{github_mark()}<span>OJoshuaCG/datum-frontend</span></a></header>
    {page.tag("p", T("Organizada por funcionalidad, con contratos Zod escritos a mano, guards de capacidad que explican el motivo de lo deshabilitado y tema claro u oscuro.", "Organized by feature, with hand-written Zod contracts, capability guards that explain why something is disabled, and a light or dark theme."))}
    <ul class="tags" aria-label="{page.attr(T("Tecnologías del frontend", "Frontend technologies"))}" data-i18n-attrs="aria-label">{tags(FRONTEND_TAGS)}</ul>
  </article>
</div>"""


def quickstart(page: Page) -> str:
    copy_label = page.texts.register(T("Copiar", "Copy"))
    page.texts.register(T("Copiado", "Copied"))
    page.texts.register(T("No se pudo copiar", "Could not copy"))
    return f"""
<div class="quickstart">
  <div class="code-card reveal">
    <header><span>Backend · datum</span><button class="copy-button" type="button" data-copy-target="code-backend">{icon("copy")}<span data-copy-label data-i18n>{copy_label}</span></button></header>
<pre><code id="code-backend" translate="no"><span class="k">git clone</span> {BACKEND_REPO}.git
<span class="k">cd</span> datum
<span class="k">uv sync</span>
<span class="k">cp</span> .env.example .env   <span class="c"># SECRET_KEY, ADMIN_PASSWORD, DB_*</span>
<span class="k">uv run</span> alembic upgrade head
<span class="k">uv run</span> uvicorn main:app --reload</code></pre>
  </div>
  <div class="code-card reveal">
    <header><span>Frontend · datum-frontend</span><button class="copy-button" type="button" data-copy-target="code-frontend">{icon("copy")}<span data-copy-label data-i18n>{copy_label}</span></button></header>
<pre><code id="code-frontend" translate="no"><span class="k">git clone</span> {FRONTEND_REPO}.git
<span class="k">cd</span> datum-frontend
<span class="k">pnpm install</span>
<span class="k">cp</span> .env.example .env   <span class="c"># VITE_API_BASE_URL</span>
<span class="k">pnpm dev</span>              <span class="c"># http://localhost:5173</span></code></pre>
  </div>
</div>
{page.tag("p", T("La base de metadatos va en MariaDB o PostgreSQL. En una instalación vacía, el primer arranque crea un administrador de accesos que no opera bases; durante una ventana de 72 horas, ese administrador da de alta al owner, al oficial de seguridad y al segundo administrador. Con Docker hay un <code>docker-compose.yml</code> con MariaDB, Valkey y nginx, y Swagger queda en <code>/api/v1/docs</code>.", "The metadata database runs on MariaDB or PostgreSQL. On an empty install, the first start creates an access administrator who does not operate databases; during a 72-hour window, that administrator onboards the owner, the security officer and the second administrator. For Docker there is a <code>docker-compose.yml</code> with MariaDB, Valkey and nginx, and Swagger is served at <code>/api/v1/docs</code>."), "note")}"""


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="stack"><div class="container">'
        + section_head(
            page,
            T("Dos repositorios", "Two repositories"),
            T(
                "Backend y frontend, cada uno con su contrato",
                "Backend and frontend, each with its own contract",
            ),
        )
        + stack_cards(page)
        + "</div></section>"
        + '<section id="empezar"><div class="container">'
        + section_head(
            page,
            T("Empezar", "Get started"),
            T("Levantarlo en local", "Run it locally"),
            T(
                "Necesitas una base de metadatos y al menos un servidor destino al que apuntar. La SPA solo necesita saber dónde está la API.",
                "You need a metadata database and at least one target server to point at. The SPA only needs to know where the API is.",
            ),
        )
        + quickstart(page)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Datum separa el plano de control, el gateway y su base de metadatos, de los servidores que administra. Se despliega con Docker Compose o Dokploy, con la SPA y la API en el mismo origen, y cada cambio pasa por gates de CI contra motores reales.",
            "Datum separates the control plane, the gateway and its metadata database, from the servers it manages. It deploys with Docker Compose or Dokploy, with the SPA and the API on the same origin, and every change goes through CI gates against real engines.",
        ),
        None,
        FEATURES,
        appendix,
        hero_visual=plane_diagram(page),
    )
    return render_detail(page, detail, TOC)


TITLE = T("Arquitectura y despliegue · Datum", "Architecture and deployment · Datum")
DESCRIPTION = T(
    "Plano de control y plano gestionado, backend FastAPI, SPA React con contratos validados, Docker, Dokploy y gates de CI contra motores reales.",
    "Control plane and managed plane, a FastAPI backend, a React SPA with validated contracts, Docker, Dokploy and CI gates against real engines.",
)
