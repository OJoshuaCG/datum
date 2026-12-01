"""Piezas compartidas del sitio: textos bilingües, iconos, cabecera, pie y componentes.

Por qué un generador y no HTML a mano: son siete páginas en dos idiomas con la misma cabecera,
el mismo pie y el mismo menú. A mano, cada cambio de navegación se replicaba en siete archivos
y cada texto nuevo exigía acordarse de agregarlo al diccionario inglés; un texto olvidado no
falla, simplemente queda en español en la versión inglesa. Acá cada texto se escribe UNA vez con
sus dos idiomas (`T`), y `build.py` aborta si una página emite un texto traducible sin registrar.

Lo publicado sigue siendo HTML estático en `site/`: GitHub Pages sirve lo que está en el repo,
sin paso de build en CI.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

SITE_URL = "https://ojoshuacg.github.io/datum/"
BACKEND_REPO = "https://github.com/OJoshuaCG/datum"
FRONTEND_REPO = "https://github.com/OJoshuaCG/datum-frontend"
PORTFOLIO_URL = "https://ojoshuacg.github.io/OJoshuaCG/portfolio/"
SCREENSHOT_WIDTH = 1440
SCREENSHOT_HEIGHT = 900


@dataclass(frozen=True)
class T:
    """Un texto en español (idioma base del HTML) y su traducción al inglés.

    Ambos pueden llevar marcado en línea (`<code>`, `<strong>`, `<em>`): el cambio de idioma
    reemplaza el contenido completo del elemento, no nodo por nodo.
    """

    es: str
    en: str


@dataclass
class PageTexts:
    """Diccionario inglés de una página, indexado por el texto en español normalizado."""

    english_by_spanish: dict[str, str] = field(default_factory=dict)

    def register(self, text: T) -> str:
        key = normalize(text.es)
        previous = self.english_by_spanish.get(key)
        if previous is not None and previous != text.en:
            raise ValueError(f"Un mismo texto en español con dos traducciones distintas: {key!r}")
        self.english_by_spanish[key] = text.en
        return text.es


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def esc(value: str) -> str:
    return html.escape(value, quote=True)


class Page:
    """Contexto de render de una página: acumula su diccionario y sabe en qué página está."""

    def __init__(self, slug: str):
        self.slug = slug
        self.texts = PageTexts()

    # ── Texto traducible ────────────────────────────────────────────────────────────────────
    def tag(self, name: str, text: T, cls: str = "", extra: str = "") -> str:
        """Elemento cuyo contenido cambia de idioma (`data-i18n`)."""
        self.texts.register(text)
        class_attr = f' class="{cls}"' if cls else ""
        extra_attr = f" {extra}" if extra else ""
        return f"<{name}{class_attr}{extra_attr} data-i18n>{text.es}</{name}>"

    def attr(self, text: T) -> str:
        """Valor de atributo traducible (alt, aria-label): se registra y se escapa."""
        self.texts.register(text)
        return esc(text.es)


# ── Navegación ──────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Area:
    slug: str
    file: str
    icon: str
    label: T
    title: T
    summary: T
    highlights: tuple[T, ...]
    thumb: str


AREAS: tuple[Area, ...] = (
    Area(
        "servidores",
        "servidores.html",
        "server",
        T("Servidores", "Servers"),
        T("Servidores e inventario", "Servers and inventory"),
        T(
            "Registra servidores con credencial cifrada, introspecciona sin leer filas, adopta lo que ya existe y gestiona usuarios y privilegios del motor.",
            "Register servers with an encrypted credential, introspect without reading rows, adopt what already exists and manage engine users and privileges.",
        ),
        (
            T("Introspección", "Introspection"),
            T("Reconciliación", "Reconciliation"),
            T("Privilegios", "Privileges"),
        ),
        "server-detail.webp",
    ),
    Area(
        "esquemas",
        "esquemas.html",
        "branch",
        T("Esquemas", "Schemas"),
        T("Esquemas y versiones", "Schemas and versions"),
        T(
            "Versiona el esquema como deltas SQL, aplícalo a muchas bases con checkpoint por sentencia y recupérate de un fallo a medias con un panel guiado.",
            "Version the schema as SQL deltas, apply it to many databases with a per-statement checkpoint and recover from a half-applied failure with a guided panel.",
        ),
        (
            T("Blueprints", "Blueprints"),
            T("Cuarentena", "Quarantine"),
            T("Diff de esquemas", "Schema diff"),
        ),
        "blueprint-migrations.webp",
    ),
    Area(
        "datos",
        "datos.html",
        "copy",
        T("Datos", "Data"),
        T("Movimiento de datos", "Moving data"),
        T(
            "Clona entre servidores y motores, exporta en cuatro formatos, convierte collations y ejecuta SQL ad-hoc con la identidad que elijas.",
            "Clone across servers and engines, export in four formats, convert collations and run ad-hoc SQL as the identity you choose.",
        ),
        (T("Clonado", "Cloning"), T("Exportación", "Export"), T("Consola SQL", "SQL console")),
        "database-clone.webp",
    ),
    Area(
        "accesos",
        "accesos.html",
        "shield",
        T("Accesos", "Access"),
        T("Accesos y gobierno", "Access and governance"),
        T(
            "Roles con alcance por entorno o servidor, segundo aprobador para toda elevación, separación de deberes, auditoría y cifrado rotable.",
            "Roles scoped by environment or server, a second approver for every elevation, separation of duties, an audit log and rotatable encryption.",
        ),
        (T("Cuatro ojos", "Four eyes"), T("Entornos", "Environments"), T("Auditoría", "Audit log")),
        "gateway-user-access.webp",
    ),
    Area(
        "agentes",
        "agentes.html",
        "bot",
        T("Agentes", "Agents"),
        T("Agentes e integraciones", "Agents and integrations"),
        T(
            "Una superficie MCP para asistentes de IA y una API de integración, con tokens acotados, opt-in explícito y veto de emergencia.",
            "An MCP surface for AI assistants and an integration API, with scoped tokens, explicit opt-in and an emergency veto.",
        ),
        (T("MCP", "MCP"), T("Tokens", "Tokens"), T("Solo lectura", "Read-only")),
        "api-tokens.webp",
    ),
    Area(
        "arquitectura",
        "arquitectura.html",
        "layers",
        T("Arquitectura", "Architecture"),
        T("Arquitectura y despliegue", "Architecture and deployment"),
        T(
            "Cómo está construido: plano de control, adaptadores por motor, contrato validado en la SPA, Docker, Dokploy y los gates de CI.",
            "How it is built: control plane, per-engine adapters, a contract validated in the SPA, Docker, Dokploy and the CI gates.",
        ),
        (T("FastAPI", "FastAPI"), T("React", "React"), T("CI", "CI")),
        "sql-console.webp",
    ),
)


def area(slug: str) -> Area:
    return next(candidate for candidate in AREAS if candidate.slug == slug)


# ── Iconos (trazo estilo Lucide, un único sprite por página) ────────────────────────────────
ICONS: dict[str, str] = {
    "server": '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/>',
    "branch": '<path d="M6 3v12"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    "copy": '<rect x="8" y="8" width="14" height="14" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "compare": '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M13 6h3a2 2 0 0 1 2 2v7M11 18H8a2 2 0 0 1-2-2V9"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5M12 15V3"/>',
    "terminal": '<path d="m4 17 6-6-6-6M12 19h8"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "shield-check": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "bot": '<path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2M20 14h2M15 13v2M9 13v2"/>',
    "lock": '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "key": '<circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6M15.5 7.5l3 3L22 7l-3-3"/>',
    "audit": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
    "x-circle": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6M9 9l6 6"/>',
    "check-circle": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/>',
    "arrow": '<path d="M5 12h14M12 5l7 7-7 7"/>',
    "arrow-left": '<path d="M19 12H5M12 19l-7-7 7-7"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2m-7.07-2.93 1.41-1.41m11.32-11.32 1.41-1.41M2 12h2m16 0h2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3Z"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "close": '<path d="M18 6 6 18M6 6l12 12"/>',
    "monitor": '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "rollback": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
    "ban": '<circle cx="12" cy="12" r="10"/><path d="m4.9 4.9 14.2 14.2"/>',
    "user-check": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
    "eye-off": '<path d="M9.88 9.88a3 3 0 1 0 4.24 4.24M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68M6.61 6.61A13.53 13.53 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><path d="m2 2 20 20"/>',
    "languages": '<path d="m5 8 6 6M4 14l6-6 2-3M2 5h12M7 2h1M22 22l-5-10-5 10M14 18h6"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7l10-5Z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "git-merge": '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "box": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
    "plug": '<path d="M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
    "workflow": '<rect x="3" y="3" width="8" height="8" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/><rect x="13" y="13" width="8" height="8" rx="2"/>',
    "github": '<path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/>',
}


def icon_sprite() -> str:
    symbols = "".join(
        f'<symbol id="i-{name}" viewBox="0 0 24 24">{paths}</symbol>'
        for name, paths in ICONS.items()
    )
    return f'<svg width="0" height="0" style="position:absolute" aria-hidden="true">{symbols}</svg>'


def icon(name: str, cls: str = "icon") -> str:
    if name not in ICONS:
        raise KeyError(f"Icono desconocido: {name}")
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def github_mark() -> str:
    return icon("github", "github-mark")


# ── Componentes ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Shot:
    """Una captura de la SPA dentro de un marco de navegador."""

    image: str
    alt: T
    url: str
    dark_image: str | None = None
    caption: T | None = None


def browser_shot(page: Page, shot: Shot, *, lazy: bool = True, zoomable: bool = True) -> str:
    loading = ' loading="lazy"' if lazy else ""
    zoom = f' data-zoomable aria-label="{page.attr(shot.alt)}"' if zoomable else ""
    attrs = "alt,aria-label" if zoomable else "alt"
    size = f'width="{SCREENSHOT_WIDTH}" height="{SCREENSHOT_HEIGHT}"'
    alt = page.attr(shot.alt)
    if shot.dark_image:
        images = (
            f'<img class="shot-light"{zoom} src="assets/screenshots/{shot.image}" alt="{alt}" {size}{loading} data-i18n-attrs="{attrs}"/>'
            f'<img class="shot-dark"{zoom} src="assets/screenshots/{shot.dark_image}" alt="{alt}" {size}{loading} data-i18n-attrs="{attrs}"/>'
        )
    else:
        images = f'<img{zoom} src="assets/screenshots/{shot.image}" alt="{alt}" {size}{loading} data-i18n-attrs="{attrs}"/>'
    frame = (
        '<div class="browser">'
        '<div class="browser-bar" aria-hidden="true"><span></span><span></span><span></span>'
        f'<span class="url">{esc(shot.url)}</span></div>{images}</div>'
    )
    caption = page.tag("figcaption", shot.caption) if shot.caption else ""
    return f'<figure class="shot">{frame}{caption}</figure>'


def section_head(
    page: Page,
    eyebrow: T,
    title: T,
    lead: T | None = None,
    *,
    title_id: str = "",
    centered: bool = False,
) -> str:
    id_attr = f'id="{title_id}"' if title_id else ""
    cls = "section-head centered" if centered else "section-head"
    lead_html = page.tag("p", lead) if lead else ""
    return (
        f'<div class="{cls}">{page.tag("span", eyebrow, "eyebrow")}'
        f"{page.tag('h2', title, extra=id_attr)}{lead_html}</div>"
    )


@dataclass(frozen=True)
class Feature:
    """Bloque de una página de detalle: texto con hechos verificados y, opcional, una captura."""

    anchor: str
    title: T
    body: T
    points: tuple[T, ...] = ()
    # Valor (técnico, o `T` si lleva palabras: «7 días») y etiqueta.
    facts: tuple[tuple[str | T, T], ...] = ()
    shot: Shot | None = None
    callout: T | None = None
    extra_shots: tuple[Shot, ...] = ()


def _fact_value(page: Page, value: str | T) -> str:
    if isinstance(value, T):
        return page.tag("strong", value)
    return f'<strong translate="no">{esc(value)}</strong>'


def feature_block(page: Page, feature: Feature, *, reverse: bool) -> str:
    points = ""
    if feature.points:
        items = "".join(page.tag("li", point) for point in feature.points)
        points = f'<ul class="checklist">{items}</ul>'
    facts = ""
    if feature.facts:
        items = "".join(
            f"<li>{_fact_value(page, value)}{page.tag('span', label)}</li>"
            for value, label in feature.facts
        )
        facts = f'<ul class="facts">{items}</ul>'
    callout = ""
    if feature.callout:
        callout = f'<div class="callout">{icon("alert")}{page.tag("p", feature.callout)}</div>'
    text = (
        f'<div class="feature-text reveal">{page.tag("h2", feature.title)}'
        f"{page.tag('p', feature.body)}{points}{facts}{callout}</div>"
    )
    classes = ["feature-block"]
    shot_html = ""
    if feature.shot:
        classes.append("has-shot")
        if reverse:
            classes.append("reverse")
        shot_html = f'<div class="reveal">{browser_shot(page, feature.shot)}</div>'
    extra = ""
    if feature.extra_shots:
        extra = (
            '<div class="mini-gallery" style="grid-column:1/-1">'
            + "".join(
                f'<div class="reveal">{browser_shot(page, extra_shot)}</div>'
                for extra_shot in feature.extra_shots
            )
            + "</div>"
        )
    return f'<div class="{" ".join(classes)}" id="{feature.anchor}">{text}{shot_html}{extra}</div>'


@dataclass(frozen=True)
class Card:
    icon: str
    title: T
    body: T
    teal: bool = False


def cards(page: Page, items: tuple[Card, ...], columns: int = 3) -> str:
    rendered = "".join(
        f'<article class="card reveal"><span class="card-icon{" teal" if card.teal else ""}">{icon(card.icon)}</span>'
        f"{page.tag('h3', card.title)}{page.tag('p', card.body)}</article>"
        for card in items
    )
    return f'<div class="cards cards-{columns}">{rendered}</div>'


def guards(page: Page, items: tuple[Card, ...]) -> str:
    rendered = "".join(
        f'<div class="guard reveal">{icon(card.icon)}<div>{page.tag("h3", card.title)}{page.tag("p", card.body)}</div></div>'
        for card in items
    )
    return f'<div class="guards">{rendered}</div>'


def timeline(page: Page, steps: tuple[tuple[T, T], ...]) -> str:
    items = "".join(
        f'<li class="reveal">{page.tag("h3", title)}{page.tag("p", body)}</li>'
        for title, body in steps
    )
    return f'<ol class="timeline">{items}</ol>'


# ── Esqueleto de página ─────────────────────────────────────────────────────────────────────
def _nav_links(page: Page, current: str, *, mobile: bool) -> str:
    links = []
    for item in AREAS:
        current_attr = ' aria-current="page"' if item.slug == current else ""
        label = page.tag("span", item.label)
        prefix = icon(item.icon) if mobile else ""
        links.append(f'<a href="{item.file}"{current_attr}>{prefix}{label}</a>')
    if mobile:
        github = page.tag("span", T("Código fuente en GitHub", "Source code on GitHub"))
        links.append(f'<a href="{BACKEND_REPO}">{github_mark()}{github}</a>')
        return "<ul>" + "".join(f"<li>{link}</li>" for link in links) + "</ul>"
    return "".join(links)


def header(page: Page, current: str) -> str:
    home_label = page.attr(T("Datum, inicio", "Datum, home"))
    return f"""
<a class="skip-link" href="#contenido" data-i18n>{page.texts.register(T("Saltar al contenido", "Skip to content"))}</a>
<header class="topbar">
  <div class="container">
    <a class="brand" href="index.html" aria-label="{home_label}" data-i18n-attrs="aria-label">
      <img class="logo-light" src="assets/logos/datum-horizontal-light-sm.png" alt="Datum" width="398" height="128"/>
      <img class="logo-dark" src="assets/logos/datum-horizontal-dark-sm.png" alt="Datum" width="398" height="128"/>
    </a>
    <nav class="nav" aria-label="{page.attr(T("Principal", "Main"))}" data-i18n-attrs="aria-label">{_nav_links(page, current, mobile=False)}</nav>
    <div class="topbar-actions">
      <a class="icon-button gh-link" href="{BACKEND_REPO}" aria-label="{page.attr(T("Ver en GitHub", "View on GitHub"))}" data-i18n-attrs="aria-label">{github_mark()}</a>
      <button class="icon-button" type="button" id="theme-toggle" aria-label="{page.attr(T("Cambiar tema claro u oscuro", "Switch between light and dark theme"))}" data-i18n-attrs="aria-label">{icon("sun", "icon theme-icon-sun")}{icon("moon", "icon theme-icon-moon")}</button>
      <button class="lang-button" type="button" id="lang-toggle" aria-label="{page.attr(T("Cambiar el idioma a inglés", "Switch language to Spanish"))}" data-i18n-attrs="aria-label">{icon("globe")}<span id="lang-label" class="mono">EN</span></button>
      <button class="icon-button menu-button" type="button" id="menu-toggle" aria-expanded="false" aria-controls="mobile-nav" aria-label="{page.attr(T("Abrir el menú", "Open the menu"))}" data-i18n-attrs="aria-label">{icon("menu")}</button>
    </div>
  </div>
  <nav class="mobile-nav" id="mobile-nav" aria-label="{page.attr(T("Menú", "Menu"))}" data-i18n-attrs="aria-label" hidden>
    <div class="container">{_nav_links(page, current, mobile=True)}</div>
  </nav>
</header>"""


def footer(page: Page) -> str:
    created_by = page.tag("span", T("© 2026 Datum · Creado por", "© 2026 Datum · Created by"))
    return f"""
<footer class="footer">
  <div class="container">
    <span class="who">
      <img class="logo-light" src="assets/logos/datum-emblem-light.svg" alt="" width="24" height="25"/>
      <img class="logo-dark" src="assets/logos/datum-emblem-dark.svg" alt="" width="24" height="25"/>
      <span>{created_by} <a href="{PORTFOLIO_URL}" rel="author noopener">Joshua CG</a></span>
    </span>
    <nav aria-label="{page.attr(T("Enlaces del pie", "Footer links"))}" data-i18n-attrs="aria-label">
      <a href="{BACKEND_REPO}" data-i18n>{page.texts.register(T("Código fuente en GitHub", "Source code on GitHub"))}</a>
      <a href="{FRONTEND_REPO}" data-i18n>{page.texts.register(T("Frontend en GitHub", "Frontend on GitHub"))}</a>
      <a href="{BACKEND_REPO}/blob/main/docs/api-reference.md" data-i18n>{page.texts.register(T("Referencia de la API", "API reference"))}</a>
    </nav>
  </div>
</footer>
<dialog class="lightbox" id="lightbox" aria-label="{page.attr(T("Captura ampliada", "Enlarged screenshot"))}" data-i18n-attrs="aria-label">
  <button class="icon-button lightbox-close" type="button" id="lightbox-close" aria-label="{page.attr(T("Cerrar", "Close"))}" data-i18n-attrs="aria-label">{icon("close")}</button>
  <img src="" alt=""/>
</dialog>"""


def page_hero(
    page: Page,
    current: Area,
    lead: T,
    toc: tuple[tuple[str, T], ...],
    shot: Shot | None,
    visual: str = "",
) -> str:
    """Cabecera de un área. `visual` (HTML) reemplaza a la captura cuando el área no tiene pantalla propia."""
    side = visual or (browser_shot(page, shot, lazy=False) if shot else "")
    breadcrumb = (
        f'<ol class="breadcrumb"><li><a href="index.html" data-i18n>{page.texts.register(T("Inicio", "Home"))}</a></li>'
        f"{page.tag('li', current.label, extra=chr(97) + 'ria-current=' + chr(34) + 'page' + chr(34))}</ol>"
    )
    toc_items = "".join(
        f'<li><a href="#{anchor}" data-i18n>{page.texts.register(label)}</a></li>'
        for anchor, label in toc
    )
    return f"""
<section class="page-hero">
  <div class="container page-hero-grid">
    <div>
      <nav aria-label="{page.attr(T("Ruta de navegación", "Breadcrumb"))}" data-i18n-attrs="aria-label">{breadcrumb}</nav>
      {page.tag("span", T("Área", "Area"), "eyebrow")}
      {page.tag("h1", current.title)}
      {page.tag("p", lead, "lead")}
      <ul class="toc" aria-label="{page.attr(T("En esta página", "On this page"))}" data-i18n-attrs="aria-label">{toc_items}</ul>
    </div>
    <div class="reveal">{side}</div>
  </div>
</section>"""


def pager(page: Page, current: Area) -> str:
    index = AREAS.index(current)
    previous_area = AREAS[index - 1] if index > 0 else None
    next_area = AREAS[index + 1] if index + 1 < len(AREAS) else None
    parts = []
    if previous_area:
        parts.append(
            f'<a href="{previous_area.file}">{page.tag("small", T("← Anterior", "← Previous"))}{page.tag("strong", previous_area.title)}</a>'
        )
    else:
        parts.append(
            f'<a href="index.html">{page.tag("small", T("← Volver", "← Back"))}{page.tag("strong", T("Inicio", "Home"))}</a>'
        )
    if next_area:
        parts.append(
            f'<a class="pager-next" href="{next_area.file}">{page.tag("small", T("Siguiente →", "Next →"))}{page.tag("strong", next_area.title)}</a>'
        )
    else:
        parts.append(
            f'<a class="pager-next" href="index.html">{page.tag("small", T("Volver al inicio →", "Back to home →"))}{page.tag("strong", T("Inicio", "Home"))}</a>'
        )
    return f'<section aria-label="{page.attr(T("Otras áreas", "Other areas"))}" data-i18n-attrs="aria-label"><div class="container pager">{"".join(parts)}</div></section>'


def document(page: Page, *, current: str, title: T, description: T, body: str) -> str:
    title_text = page.texts.register(title)
    description_text = page.attr(description)
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title data-i18n>{title_text}</title>
  <meta name="description" content="{description_text}" data-i18n-attrs="content"/>
  <meta name="color-scheme" content="light dark"/>
  <meta name="theme-color" content="#f8fafc" media="(prefers-color-scheme: light)"/>
  <meta name="theme-color" content="#0b1020" media="(prefers-color-scheme: dark)"/>
  <link rel="icon" type="image/svg+xml" href="assets/logos/datum-icon-app-dark.svg"/>
  <link rel="apple-touch-icon" href="assets/logos/apple-touch-icon.png"/>
  <meta property="og:type" content="website"/>
  <meta property="og:title" content="{esc(title_text)}" data-i18n-attrs="content" data-i18n-key="{esc(normalize(title.es))}"/>
  <meta property="og:description" content="{description_text}" data-i18n-attrs="content"/>
  <meta property="og:image" content="{SITE_URL}assets/logos/og-card.png"/>
  <meta name="twitter:card" content="summary_large_image"/>
  <!-- Fija el tema guardado antes de pintar, para evitar un parpadeo. -->
  <script src="theme-init.js"></script>
  <link rel="preconnect" href="https://fonts.googleapis.com"/>
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&amp;family=JetBrains+Mono:wght@400;600;700&amp;display=swap"/>
  <link rel="stylesheet" href="styles.css"/>
</head>
<body>
{icon_sprite()}
{header(page, current)}
<main id="contenido">
{body}
</main>
{footer(page)}
<script src="theme-toggle.js" defer></script>
<script src="main.js" defer></script>
<script src="i18n/{page.slug}.js" defer></script>
<script src="i18n.js" defer></script>
</body>
</html>
"""
