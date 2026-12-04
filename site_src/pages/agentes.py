"""Agentes e integraciones. Fuente: docs/features/mcp-para-colaboradores.md, mcp-definiciones.md,
integration-api-tokens.md, docs/integration-api-contract.md y docs/api-reference.md §22, §24 y
§25.21–25.22.

Es una página de producto, no documentación: se cuenta el beneficio en lenguaje claro y se dejan
fuera variables de entorno, códigos de error y nombres de herramientas (esos viven en docs/).
"""

from detail import DetailPage, render_detail
from layout import Card, Feature, Page, Shot, T, area, cards, section_head

AREA = area("agentes")

FEATURES = (
    Feature(
        "mcp",
        T(
            "Tu asistente de IA entiende tus bases, sin poder romperlas",
            "Your AI assistant understands your databases, without being able to break them",
        ),
        T(
            "Datum habla MCP, el protocolo con el que asistentes como Claude se conectan a herramientas externas. Así un agente puede consultar la estructura de tus bases, sus versiones y sus diferencias en lugar de adivinarlas, siempre en modo de solo lectura.",
            "Datum speaks MCP, the protocol assistants such as Claude use to connect to external tools. That way an agent can look up your databases' structure, versions and differences instead of guessing them, always in read-only mode.",
        ),
        (
            T(
                "Viene apagado: lo activas solo si lo necesitas.",
                "It ships switched off: you turn it on only if you need it.",
            ),
            T(
                "Un agente puede redactar una consulta y que Datum le diga si es segura, sin ejecutarla.",
                "An agent can draft a query and have Datum tell it whether it is safe, without running it.",
            ),
            T(
                "Si se lo permites, también puede ver muestras de datos, con límites estrictos de tamaño.",
                "If you allow it, it can also see data samples, with strict size limits.",
            ),
        ),
        (),
        Shot(
            "database-summary.webp",
            T(
                "Ficha de una base abierta a los agentes de IA",
                "A database page opened to AI agents",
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
            "Un agente no ve nada hasta que tú decides qué puede ver. Tienes que abrir el entorno y la base de forma explícita, y en cualquier momento puedes bloquear una base al instante. El agente nunca usa la credencial de administración: usa una de solo lectura comprobada.",
            "An agent sees nothing until you decide what it can see. You have to open the environment and the database explicitly, and you can block a database instantly at any time. The agent never uses the administration credential: it uses a verified read-only one.",
        ),
        (
            T(
                "Abrir una base a los agentes es decisión de la función de seguridad y queda registrado.",
                "Opening a database to agents is the security function's decision and is recorded.",
            ),
            T(
                "El bloqueo de emergencia no tiene excepciones.",
                "The emergency block has no exceptions.",
            ),
            T(
                "Ver datos reales exige además la aprobación de una segunda persona.",
                "Seeing real data also requires a second person's approval.",
            ),
        ),
        (),
        Shot(
            "environments.webp",
            T(
                "Entornos con su política de acceso para agentes",
                "Environments with their agent access policy",
            ),
            "/admin?tab=environments",
        ),
    ),
    Feature(
        "tokens",
        T(
            "Llaves que nunca pueden más que quien las creó",
            "Keys that can never do more than whoever created them",
        ),
        T(
            "Cada agente se conecta con un token que pertenece a un proyecto, tiene fecha de vencimiento y solo se muestra una vez. Un token nunca puede hacer más que la persona que lo emitió, y si esa persona pierde un permiso o se va, el token lo pierde también.",
            "Each agent connects with a token that belongs to a project, has an expiry date and is shown only once. A token can never do more than the person who issued it, and if that person loses a permission or leaves, the token loses it too.",
        ),
        (
            T(
                "Eliges con precisión qué puede consultar cada token.",
                "You choose precisely what each token can look up.",
            ),
            T(
                "Puedes ajustar sus permisos sin volver a emitirlo.",
                "You can adjust its permissions without reissuing it.",
            ),
            T(
                "Revocar un token es inmediato y definitivo.",
                "Revoking a token is immediate and final.",
            ),
        ),
        ((T("90 días", "90 days"), T("de vigencia como máximo", "maximum lifetime")),),
        Shot(
            "token-create.webp",
            T(
                "Emisión de un token de agente eligiendo sus permisos",
                "Issuing an agent token by choosing its permissions",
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
        "controles",
        T(
            "Lo más sensible se enciende por separado",
            "The most sensitive parts are switched on separately",
        ),
        T(
            "Ver filas, ejecutar consultas, leer el código de vistas y procedimientos o leer el SQL de las versiones son capacidades independientes, todas apagadas de fábrica. Encenderlas es una decisión de quien opera el servidor, no un clic en la interfaz.",
            "Seeing rows, running queries, reading the code of views and procedures, or reading version SQL are independent capabilities, all off out of the box. Turning them on is a decision for whoever runs the server, not a click in the interface.",
        ),
        (
            T(
                "Puedes permitir ver muestras de datos sin permitir consultas libres.",
                "You can allow seeing data samples without allowing free-form queries.",
            ),
            T(
                "Las consultas de un agente se reescriben y corren en modo de solo lectura.",
                "An agent's queries are rewritten and run in read-only mode.",
            ),
        ),
        (),
    ),
    Feature(
        "integracion",
        T("Automatiza desde tus propias aplicaciones", "Automate from your own applications"),
        T(
            "Si tu plataforma da de alta clientes, puede pedirle a Datum que cree su base y su usuario y que le aplique el esquema correcto, sin intervención manual. Usa su propia credencial, limitada a los servidores que tú elijas.",
            "If your platform onboards customers, it can ask Datum to create their database and user and apply the right schema, with no manual intervention. It uses its own credential, limited to the servers you choose.",
        ),
        (
            T(
                "Un conjunto cerrado de operaciones: nada de borrar ni de leer datos.",
                "A closed set of operations: no deleting and no reading data.",
            ),
            T(
                "Tres niveles de permiso: cuanto más poderoso, menos tiempo dura la llave.",
                "Three permission levels: the more powerful, the shorter the key lasts.",
            ),
            T(
                "Todo lo que hace queda en la auditoría como una integración.",
                "Everything it does is recorded in the audit log as an integration.",
            ),
        ),
        (),
        Shot(
            "integration-tokens.webp",
            T(
                "Tokens de integración con sus servidores permitidos",
                "Integration tokens with their allowed servers",
            ),
            "/integration-tokens",
        ),
    ),
)

TOC = {
    "mcp": T("Asistentes de IA", "AI assistants"),
    "opt-in": T("Qué pueden ver", "What they can see"),
    "tokens": T("Tokens", "Tokens"),
    "controles": T("Controles", "Controls"),
    "integracion": T("Integraciones", "Integrations"),
}

# Lo que un agente puede pedirle a Datum, agrupado por el permiso que lo habilita
# (mcp-para-colaboradores.md B.1). Se describe en palabras, no por nombre de herramienta.
AGENT_CAPABILITIES = (
    Card(
        "database",
        T("Conocer el inventario", "Know the inventory"),
        T(
            "Qué bases, entornos, exportaciones y clones existen dentro de su proyecto.",
            "Which databases, environments, exports and clones exist within its project.",
        ),
    ),
    Card(
        "branch",
        T("Leer los blueprints", "Read the blueprints"),
        T(
            "Las plantillas, sus versiones y, si lo permites, el SQL de cada una.",
            "The templates, their versions and, if you allow it, each one's SQL.",
        ),
        teal=True,
    ),
    Card(
        "layers",
        T("Entender la estructura", "Understand the structure"),
        T(
            "Tablas, columnas y relaciones; buscar en el esquema y comparar dos bases.",
            "Tables, columns and relations; search the schema and compare two databases.",
        ),
    ),
    Card(
        "eye-off",
        T("Mirar los datos, con permiso", "Look at the data, with permission"),
        T(
            "Muestras, conteos y consultas de solo lectura, solo en bases aprobadas.",
            "Samples, counts and read-only queries, only on approved databases.",
        ),
        teal=True,
    ),
)


def render(page: Page) -> str:
    appendix = (
        '<section class="section-alt" id="capacidades"><div class="container">'
        + section_head(
            page,
            T("Qué puede hacer un agente", "What an agent can do"),
            T(
                "Cuatro niveles, y cada token ve solo lo que le diste",
                "Four levels, and each token only sees what you gave it",
            ),
            T(
                "Un agente ni siquiera conoce las herramientas que no tiene permitidas; si intenta usarlas, el intento queda registrado.",
                "An agent does not even know about the tools it is not allowed to use; if it tries, the attempt is recorded.",
            ),
        )
        + cards(page, AGENT_CAPABILITIES, columns=4)
        + "</div></section>"
    )
    detail = DetailPage(
        AREA,
        T(
            "Conecta asistentes de IA y tus propias aplicaciones a Datum de forma segura. Cada uno entra con su propia llave, ve solo lo que autorizaste y nunca puede más que la persona que le dio acceso.",
            "Connect AI assistants and your own applications to Datum safely. Each one comes in with its own key, sees only what you authorized and can never do more than the person who gave it access.",
        ),
        Shot(
            "token-create.webp",
            T(
                "Emisión de un token de agente con sus permisos",
                "Issuing an agent token with its permissions",
            ),
            "/api-tokens",
        ),
        FEATURES,
        appendix,
    )
    return render_detail(page, detail, TOC)


TITLE = T("Agentes e integraciones · Datum", "Agents and integrations · Datum")
DESCRIPTION = T(
    "Conecta asistentes de IA por MCP y tus aplicaciones por API, con llaves limitadas, acceso cerrado por defecto y bloqueo de emergencia.",
    "Connect AI assistants through MCP and your applications through an API, with limited keys, closed-by-default access and an emergency block.",
)
