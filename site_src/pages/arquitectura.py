"""Arquitectura y despliegue. Fuente: docs/api-reference.md §1 y §14, docs/features/api-versioning.md,
response-format.md, rate-limiting.md, docs/dokploy-deployment.md, docker-compose.yml,
.github/workflows/*.yml y, en el frontend, docs/architecture.md, docs/deployment.md y docs/adr/.

Es la página para el perfil técnico, pero sigue siendo presentación: nombra tecnologías y
decisiones de diseño, no identificadores de código ni variables de entorno (esos viven en docs/).
"""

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
        T(
            "Datum administra tus servidores, no guarda tus datos",
            "Datum manages your servers, it does not store your data",
        ),
        T(
            "Datum tiene su propia base de datos donde guarda solo el inventario: qué servidores existen, quién puede hacer qué y el historial de lo que pasó. Los datos de tus bases se quedan en tus servidores, y Datum solo se conecta a ellos cuando una operación lo requiere.",
            "Datum has its own database where it keeps only the inventory: which servers exist, who can do what and the history of what happened. Your databases' data stays on your servers, and Datum only connects to them when an operation requires it.",
        ),
        (
            T(
                "En la interfaz, las acciones que tocan un servidor real están marcadas con 🔌.",
                "In the interface, actions that touch a real server are marked with 🔌.",
            ),
            T(
                "Un adaptador por motor encapsula las diferencias entre MySQL, MariaDB y PostgreSQL.",
                "One adapter per engine encapsulates the differences between MySQL, MariaDB and PostgreSQL.",
            ),
            T(
                "Si un servidor falla, Datum responde con un mensaje claro sin exponer detalles internos.",
                "If a server fails, Datum answers with a clear message without exposing internal details.",
            ),
        ),
    ),
    Feature(
        "backend",
        T(
            "Un servidor predecible, construido con FastAPI",
            "A predictable server, built with FastAPI",
        ),
        T(
            "El servidor está escrito en Python con FastAPI y organizado en capas. Su API está versionada, todas las respuestas tienen la misma forma y todos los errores también, así que integrarse con él no da sorpresas.",
            "The server is written in Python with FastAPI and organized in layers. Its API is versioned, every response has the same shape and so does every error, so integrating with it holds no surprises.",
        ),
        (
            T(
                "Documentación interactiva de la API incluida.",
                "Interactive API documentation included.",
            ),
            T(
                "Cada petición lleva un identificador que permite seguirla de punta a punta en los registros.",
                "Every request carries an identifier that lets you follow it end to end in the logs.",
            ),
            T(
                "Límites de uso compartidos entre réplicas para frenar abusos.",
                "Usage limits shared across replicas to stop abuse.",
            ),
        ),
        (("250+", T("operaciones en la API", "operations in the API")),),
    ),
    Feature(
        "metadatos",
        T(
            "Actualizaciones de Datum que no se rompen a la mitad",
            "Datum upgrades that do not break halfway",
        ),
        T(
            "Datum actualiza su propia base de datos al arrancar, y cada versión se prueba antes, subiendo y bajando, sobre MariaDB y PostgreSQL reales. Las mismas lecciones que aplica a tus bases las aplica a sí mismo: cada paso se puede repetir sin romper nada.",
            "Datum upgrades its own database on startup, and each version is tested beforehand, going up and down, on real MariaDB and PostgreSQL. It applies to itself the same lessons it applies to your databases: every step can be repeated without breaking anything.",
        ),
        (
            T(
                "Un control automático impide que dos actualizaciones se crucen.",
                "An automatic check prevents two upgrades from crossing paths.",
            ),
            T(
                "La base de Datum funciona sobre MariaDB o PostgreSQL.",
                "Datum's own database runs on MariaDB or PostgreSQL.",
            ),
        ),
        (),
    ),
    Feature(
        "frontend",
        T(
            "Una aplicación web que no da nada por hecho",
            "A web app that takes nothing for granted",
        ),
        T(
            "La interfaz está hecha con React y TypeScript, y valida cada respuesta del servidor antes de mostrarla. Si algo cambia de forma inesperada, se detecta al instante en lugar de convertirse en un error silencioso.",
            "The interface is built with React and TypeScript, and validates every server response before showing it. If something changes shape unexpectedly, it is caught right away instead of becoming a silent bug.",
        ),
        (
            T(
                "Cuando algo no está disponible, la pantalla explica por qué.",
                "When something is not available, the screen explains why.",
            ),
            T(
                "Si una acción pide confirmar tu contraseña, la interfaz te la pide y continúa sola.",
                "If an action needs your password confirmed, the interface asks for it and carries on.",
            ),
            T("Tema claro y oscuro.", "Light and dark theme."),
        ),
        (("27", T("módulos en la aplicación", "modules in the app")),),
    ),
    Feature(
        "despliegue",
        T("Se despliega con Docker", "It deploys with Docker"),
        T(
            "Un archivo de Docker Compose levanta todo lo necesario: la base de datos de Datum, una caché para los límites de uso, el servidor y un proxy con HTTPS. También está preparado para Dokploy. La aplicación web y la API se sirven desde la misma dirección, como exige una sesión segura.",
            "A Docker Compose file brings up everything needed: Datum's database, a cache for usage limits, the server and a proxy with HTTPS. It is also ready for Dokploy. The web app and the API are served from the same address, as a secure session requires.",
        ),
        (
            T(
                "Incluye un perfil de prueba con servidores MariaDB y PostgreSQL para experimentar.",
                "Includes a test profile with MariaDB and PostgreSQL servers to experiment with.",
            ),
            T(
                "Comprobaciones de salud para que el orquestador sepa si Datum está listo.",
                "Health checks so the orchestrator knows whether Datum is ready.",
            ),
        ),
        (),
    ),
    Feature(
        "ci",
        T(
            "Cada cambio pasa por miles de pruebas",
            "Every change goes through thousands of tests",
        ),
        T(
            "Antes de integrarse, cada cambio pasa por la suite completa de pruebas, por el análisis de estilo y por la búsqueda de secretos filtrados. Otras verificaciones prueban las actualizaciones sobre bases reales y ejecutan escenarios completos contra MySQL, MariaDB y PostgreSQL.",
            "Before it is merged, every change goes through the full test suite, style analysis and a search for leaked secrets. Other checks test upgrades on real databases and run complete scenarios against MySQL, MariaDB and PostgreSQL.",
        ),
        (
            T(
                "Una nueva acción sin permiso declarado no pasa las verificaciones.",
                "A new action without a declared permission does not pass the checks.",
            ),
            T(
                "Este mismo sitio se publica automáticamente desde el repositorio.",
                "This very site is published automatically from the repository.",
            ),
        ),
        (("4,400+", T("pruebas automatizadas", "automated tests")),),
    ),
)

TOC = {
    "planos": T("Tus datos", "Your data"),
    "backend": T("Servidor", "Server"),
    "metadatos": T("Actualizaciones", "Upgrades"),
    "frontend": T("Aplicación web", "Web app"),
    "despliegue": T("Despliegue", "Deployment"),
    "ci": T("Pruebas", "Tests"),
}

BACKEND_TAGS = (
    "Python",
    "FastAPI",
    "SQLAlchemy",
    "Alembic",
    "Pydantic",
    "sqlglot",
    "Valkey",
    "uv",
)
FRONTEND_TAGS = ("React", "TypeScript", "Vite", "TanStack Query", "Zod", "Tailwind CSS", "Vitest")


def stack_cards(page: Page) -> str:
    def tags(items: tuple[str, ...]) -> str:
        return "".join(f"<li>{item}</li>" for item in items)

    backend_label = page.attr(T("Tecnologías del servidor", "Server technologies"))
    frontend_label = page.attr(T("Tecnologías de la aplicación web", "Web app technologies"))
    return f"""
<div class="stack">
  <article class="stack-card reveal">
    <header><h3>datum</h3><a class="repo-link" href="{BACKEND_REPO}">{github_mark()}<span>OJoshuaCG/datum</span></a></header>
    {page.tag("p", T("El servidor: la API, la conexión con cada motor, las reglas de acceso y los trabajos en segundo plano.", "The server: the API, the connection to each engine, the access rules and the background jobs."))}
    <ul class="tags" aria-label="{backend_label}" data-i18n-attrs="aria-label">{tags(BACKEND_TAGS)}</ul>
  </article>
  <article class="stack-card reveal">
    <header><h3>datum-frontend</h3><a class="repo-link" href="{FRONTEND_REPO}">{github_mark()}<span>OJoshuaCG/datum-frontend</span></a></header>
    {page.tag("p", T("La aplicación web con la que trabaja tu equipo, organizada por funcionalidad.", "The web app your team works with, organized by feature."))}
    <ul class="tags" aria-label="{frontend_label}" data-i18n-attrs="aria-label">{tags(FRONTEND_TAGS)}</ul>
  </article>
</div>"""


def quickstart(page: Page) -> str:
    copy_label = page.texts.register(T("Copiar", "Copy"))
    page.texts.register(T("Copiado", "Copied"))
    page.texts.register(T("No se pudo copiar", "Could not copy"))
    return f"""
<div class="quickstart">
  <div class="code-card reveal">
    <header><span>datum</span><button class="copy-button" type="button" data-copy-target="code-backend">{icon("copy")}<span data-copy-label data-i18n>{copy_label}</span></button></header>
<pre><code id="code-backend" translate="no"><span class="k">git clone</span> {BACKEND_REPO}.git
<span class="k">cd</span> datum
<span class="k">uv sync</span>
<span class="k">cp</span> .env.example .env
<span class="k">uv run</span> alembic upgrade head
<span class="k">uv run</span> uvicorn main:app --reload</code></pre>
  </div>
  <div class="code-card reveal">
    <header><span>datum-frontend</span><button class="copy-button" type="button" data-copy-target="code-frontend">{icon("copy")}<span data-copy-label data-i18n>{copy_label}</span></button></header>
<pre><code id="code-frontend" translate="no"><span class="k">git clone</span> {FRONTEND_REPO}.git
<span class="k">cd</span> datum-frontend
<span class="k">pnpm install</span>
<span class="k">cp</span> .env.example .env
<span class="k">pnpm dev</span></code></pre>
  </div>
</div>
{page.tag("p", T("Ajusta los archivos de configuración de ejemplo con tus valores. En una instalación nueva, el primer arranque crea un administrador de accesos, que da de alta al resto del equipo. Los detalles de cada opción están en la documentación de los repositorios.", "Adjust the example configuration files with your values. On a new installation, the first start creates an access administrator, who then adds the rest of the team. The details of every option are in the repositories' documentation."), "note")}"""


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="stack"><div class="container">'
        + section_head(
            page,
            T("Dos repositorios", "Two repositories"),
            T("El servidor y la aplicación web", "The server and the web app"),
        )
        + stack_cards(page)
        + "</div></section>"
        + '<section id="empezar"><div class="container">'
        + section_head(
            page,
            T("Empezar", "Get started"),
            T("Pruébalo en tu equipo", "Try it on your machine"),
            T(
                "Con una base de datos para Datum y un servidor al que apuntar ya puedes recorrer todo lo que viste en este sitio.",
                "With a database for Datum and a server to point at you can already walk through everything you saw on this site.",
            ),
        )
        + quickstart(page)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Por dentro, Datum es un servidor en Python y una aplicación web en React, pensados para que cada operación sea predecible. Se despliega con Docker y cada cambio en su código pasa por miles de pruebas.",
            "Inside, Datum is a Python server and a React web app, designed so every operation is predictable. It deploys with Docker and every change to its code goes through thousands of tests.",
        ),
        None,
        FEATURES,
        appendix,
        hero_visual=plane_diagram(page),
    )
    return render_detail(page, detail, TOC)


TITLE = T("Arquitectura y despliegue · Datum", "Architecture and deployment · Datum")
DESCRIPTION = T(
    "Cómo está construido Datum: un servidor en Python con FastAPI, una aplicación web en React, despliegue con Docker y miles de pruebas automatizadas.",
    "How Datum is built: a Python server with FastAPI, a React web app, deployment with Docker and thousands of automated tests.",
)
