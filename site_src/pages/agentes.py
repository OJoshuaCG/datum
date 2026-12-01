"""Agentes e integraciones. Fuente: docs/features/mcp-para-colaboradores.md, mcp-definiciones.md,
integration-api-tokens.md, docs/integration-api-contract.md y docs/api-reference.md §22, §24 y
§25.21–25.22."""

from detail import DetailPage, render_detail
from layout import Feature, Page, Shot, T, area, esc, icon, section_head

AREA = area("agentes")

FEATURES = (
    Feature(
        "mcp",
        T(
            "Un servidor MCP de solo lectura para tus agentes",
            "A read-only MCP server for your agents",
        ),
        T(
            "Datum expone un servidor MCP para que un asistente de IA entienda tus bases sin adivinar: estructura, blueprints, diferencias entre esquemas y, si lo habilitas, muestras de datos. Viene apagado, solo ofrece herramientas de lectura y cada token ve únicamente las herramientas que puede llamar.",
            "Datum exposes an MCP server so an AI assistant can understand your databases without guessing: structure, blueprints, schema differences and, if you enable it, data samples. It ships switched off, only offers read tools, and each token only sees the tools it is allowed to call.",
        ),
        (
            T(
                "<code>draft_query</code> clasifica un SQL sin abrir ninguna conexión.",
                "<code>draft_query</code> classifies an SQL statement without opening any connection.",
            ),
            T(
                "<code>run_select</code> ejecuta un SQL reescrito por el gateway, en una transacción de solo lectura y con una cuenta que solo tiene <code>SELECT</code>.",
                "<code>run_select</code> runs SQL rewritten by the gateway, in a read-only transaction and with an account that only has <code>SELECT</code>.",
            ),
            T(
                "Los topes cortan con error; nunca truncan en silencio.",
                "Limits cut off with an error; they never truncate silently.",
            ),
        ),
        (
            ("MCP_ENABLED", T("interruptor general", "main switch")),
            ("120/min", T("llamadas por token", "calls per token")),
            ("500", T("filas como techo", "rows at most")),
        ),
        Shot(
            "database-summary.webp",
            T(
                "Ficha de una base con su estado de apertura a agentes",
                "A database page with its agent opt-in status",
            ),
            "/servers/1/databases/tienda_mx",
        ),
    ),
    Feature(
        "opt-in",
        T(
            "Cerrado por defecto, abierto base por base",
            "Closed by default, opened database by database",
        ),
        T(
            "Una base solo existe para un agente si su entorno y la propia base se abrieron de forma explícita. El MCP nunca usa la credencial pseudo-root: usa una credencial de solo lectura verificada con una sonda que intenta escribir y confirma que el motor lo rechaza.",
            "A database only exists for an agent if its environment and the database itself were explicitly opened. MCP never uses the pseudo-root credential: it uses a read-only credential verified with a probe that tries to write and confirms the engine refuses.",
        ),
        (
            T(
                "Cinco condiciones: proyecto del token, blueprint en un solo proyecto, entorno, entorno abierto a agentes y base abierta sin veto.",
                "Five conditions: the token's project, a blueprint in a single project, an environment, an environment open to agents, and an open database without a veto.",
            ),
            T(
                "<code>blocked</code> es el veto de emergencia y no tiene override.",
                "<code>blocked</code> is the emergency veto and has no override.",
            ),
            T(
                "Leer filas exige además un opt-in de datos por base, con segundo aprobador.",
                "Reading rows additionally requires a per-database data opt-in, with a second approver.",
            ),
        ),
        ((T("30 días", "30 days"), T("vigencia de la verificación", "verification validity")),),
        Shot(
            "environments.webp",
            T(
                "Entornos con su política de acceso de agentes",
                "Environments with their agent access policy",
            ),
            "/admin?tab=environments",
        ),
    ),
    Feature(
        "tokens",
        T(
            "Tokens que nunca pueden más que quien los emitió",
            "Tokens that can never do more than their issuer",
        ),
        T(
            "Un token de agente pertenece a un proyecto, vence y se muestra una sola vez. Sus capacidades efectivas son la intersección de sus scopes, el techo para agentes y las capacidades actuales de quien lo emitió, recalculadas en cada llamada.",
            "An agent token belongs to a project, expires and is shown only once. Its effective capabilities are the intersection of its scopes, the agent ceiling and its issuer's current capabilities, recomputed on every call.",
        ),
        (
            T("Se guarda solo el HMAC del secreto.", "Only the secret's HMAC is stored."),
            T(
                "Si quien lo emitió se desactiva, sus tokens se rechazan.",
                "If the issuer is deactivated, their tokens are rejected.",
            ),
            T(
                "Los scopes de datos son solo de owner y piden step-up al emitir.",
                "Data scopes are owner-only and require step-up when issuing.",
            ),
            T(
                "Los scopes se editan sin reemitir; revocar no se deshace.",
                "Scopes are edited without reissuing; revocation cannot be undone.",
            ),
        ),
        ((T("90 días", "90 days"), T("vigencia máxima", "maximum lifetime")),),
        Shot(
            "token-create.webp",
            T(
                "Diálogo para emitir un token de agente con sus scopes",
                "Dialog to issue an agent token with its scopes",
            ),
            "/api-tokens",
        ),
        extra_shots=(
            Shot(
                "api-tokens.webp",
                T(
                    "Tokens de agente con sus permisos y vencimiento",
                    "Agent tokens with their permissions and expiry",
                ),
                "/api-tokens",
            ),
        ),
    ),
    Feature(
        "kill-switches",
        T("Un interruptor por superficie sensible", "One switch per sensitive surface"),
        T(
            "Cada superficie que podría divulgar algo tiene su propio interruptor, apagado por defecto, y cambiarlo exige reiniciar el gateway. Así una decisión de riesgo nunca queda a un clic de distancia.",
            "Every surface that could disclose something has its own switch, off by default, and changing it requires restarting the gateway. That way a risk decision is never one click away.",
        ),
        (
            T(
                "<code>MCP_DATA_READ_ENABLED</code> y <code>MCP_DATA_QUERY_ENABLED</code>, independientes entre sí.",
                "<code>MCP_DATA_READ_ENABLED</code> and <code>MCP_DATA_QUERY_ENABLED</code>, independent of each other.",
            ),
            T(
                "<code>MCP_SCHEMA_DEFINITIONS_ENABLED</code> para el código de vistas, triggers y rutinas.",
                "<code>MCP_SCHEMA_DEFINITIONS_ENABLED</code> for the code of views, triggers and routines.",
            ),
            T(
                "<code>MCP_BLUEPRINT_SQL_ENABLED</code> para el SQL de las migraciones.",
                "<code>MCP_BLUEPRINT_SQL_ENABLED</code> for migration SQL.",
            ),
        ),
        (),
    ),
    Feature(
        "integracion",
        T(
            "API de integración para automatizar desde tus proyectos",
            "An integration API to automate from your projects",
        ),
        T(
            "Tu proyecto web puede automatizar un conjunto cerrado de operaciones: crear bases vacías y usuarios del motor, asignar perfiles y blueprints y aplicar migraciones. Usa una tercera credencial, distinta de la sesión y del token de agente, con lista de servidores permitidos obligatoria.",
            "Your web project can automate a closed set of operations: create empty databases and engine users, assign profiles and blueprints and apply migrations. It uses a third credential, separate from the session and the agent token, with a mandatory allowlist of servers.",
        ),
        (
            T(
                "Tres niveles de scopes: lectura, escritura y destructivo, cada uno con su vigencia máxima.",
                "Three scope levels: read, write and destructive, each with its maximum lifetime.",
            ),
            T(
                "No hay borrados, revelado de contraseñas ni acceso a datos.",
                "There are no deletions, password reveals or data access.",
            ),
            T(
                "Queda en la auditoría como <code>actor_type=integration</code>.",
                "It shows up in the audit log as <code>actor_type=integration</code>.",
            ),
        ),
        (
            (
                T("90 / 30 / 7 días", "90 / 30 / 7 days"),
                T("lectura / escritura / destructivo", "read / write / destructive"),
            ),
            ("120/min", T("peticiones", "requests")),
        ),
        Shot(
            "integration-tokens.webp",
            T(
                "Tokens de integración con sus servidores permitidos y vencimiento",
                "Integration tokens with their allowed servers and expiry",
            ),
            "/integration-tokens",
        ),
    ),
)

TOC = {
    "mcp": T("MCP", "MCP"),
    "opt-in": T("Opt-in", "Opt-in"),
    "tokens": T("Tokens", "Tokens"),
    "kill-switches": T("Interruptores", "Switches"),
    "integracion": T("Integración", "Integration"),
}

# Herramientas MCP agrupadas por el scope que las habilita (mcp-para-colaboradores.md B.1).
TOOL_GROUPS: tuple[tuple[str, T, str, tuple[str, ...]], ...] = (
    (
        "database",
        T("Inventario", "Inventory"),
        "blueprints.read",
        ("list_databases", "list_environments", "list_exports", "list_clones", "list_catalogs"),
    ),
    (
        "branch",
        T("Blueprints", "Blueprints"),
        "blueprints.read",
        ("list_blueprints", "list_blueprint_migrations", "get_blueprint_migration"),
    ),
    (
        "layers",
        T("Estructura", "Structure"),
        "databases.read",
        (
            "list_objects",
            "check_freshness",
            "get_schema",
            "search_schema",
            "diff_schemas",
            "get_table_stats",
            "draft_query",
        ),
    ),
    (
        "eye-off",
        T("Datos, con opt-in", "Data, with opt-in"),
        "data.*",
        ("sample_rows", "distinct_values", "count_rows", "run_select", "get_definition"),
    ),
)


def tool_catalog(page: Page) -> str:
    groups = "".join(
        f'<article class="card reveal"><span class="card-icon">{icon(icon_name)}</span>'
        f"{page.tag('h3', title)}<p><code>{esc(scope)}</code></p>"
        f'<ul class="tags" style="margin-top:1rem">{"".join(f"<li>{esc(tool)}</li>" for tool in tools)}</ul></article>'
        for icon_name, title, scope, tools in TOOL_GROUPS
    )
    return f'<div class="cards cards-4">{groups}</div>'


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="herramientas"><div class="container">'
        + section_head(
            page,
            T("Catálogo MCP", "MCP catalog"),
            T(
                "Las herramientas, agrupadas por el scope que las habilita",
                "The tools, grouped by the scope that enables them",
            ),
            T(
                "Un token solo ve en <code>tools/list</code> las herramientas que puede llamar; pedir otra responde <code>mcp.scope_denied</code> y queda auditado.",
                "A token only sees in <code>tools/list</code> the tools it can call; asking for another answers <code>mcp.scope_denied</code> and is audited.",
            ),
        )
        + tool_catalog(page)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Datum expone un servidor MCP de solo lectura para agentes de IA y una API REST cerrada para automatizar desde tus proyectos. Cada una tiene su propia credencial, sus propios scopes y su propio interruptor de apagado.",
            "Datum exposes a read-only MCP server for AI agents and a closed REST API to automate from your projects. Each has its own credential, its own scopes and its own off switch.",
        ),
        Shot(
            "token-create.webp",
            T(
                "Emisión de un token de agente con sus scopes",
                "Issuing an agent token with its scopes",
            ),
            "/api-tokens",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Agentes e integraciones · Datum", "Agents and integrations · Datum")
DESCRIPTION = T(
    "Servidor MCP de solo lectura para asistentes de IA y API de integración, con tokens acotados, opt-in por base, interruptores y veto de emergencia.",
    "A read-only MCP server for AI assistants and an integration API, with scoped tokens, per-database opt-in, switches and an emergency veto.",
)
