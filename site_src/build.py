"""Genera el sitio estático en `site/` a partir de las páginas de `site_src/pages/`.

Uso, desde la raíz del repo:

    python3 site_src/build.py

Escribe `site/<página>.html` y `site/i18n/<página>.js` (el diccionario inglés de esa página), y
falla si una página referencia una imagen que no existe o deja texto visible fuera del sistema de
traducción. No necesita dependencias: solo la biblioteca estándar.
"""

from __future__ import annotations

import html.parser
import json
import sys
from pathlib import Path

SOURCE_DIR = Path(__file__).resolve().parent
SITE_DIR = SOURCE_DIR.parent / "site"
sys.path.insert(0, str(SOURCE_DIR))

# Estos imports dependen del sys.path de arriba (site_src no es un paquete instalado).
from layout import Page, document, normalize
from pages import accesos, agentes, arquitectura, datos, esquemas, home, servidores

# (slug de la página, archivo html, módulo, área marcada en el menú)
PAGES = (
    ("index", "index.html", home, ""),
    ("servidores", "servidores.html", servidores, "servidores"),
    ("esquemas", "esquemas.html", esquemas, "esquemas"),
    ("datos", "datos.html", datos, "datos"),
    ("accesos", "accesos.html", accesos, "accesos"),
    ("agentes", "agentes.html", agentes, "agentes"),
    ("arquitectura", "arquitectura.html", arquitectura, "arquitectura"),
)

# Texto que puede quedar sin traducir porque es igual en ambos idiomas: nombres propios,
# tecnologías, rutas y comandos. Cualquier otro texto visible fuera de `data-i18n` hace fallar
# el build, que es exactamente el olvido que este generador existe para atrapar.
UNTRANSLATED_ALLOWED = (
    "Datum",
    "EN",
    "MySQL",
    "MariaDB",
    "PostgreSQL",
    "MySQL · MariaDB · PostgreSQL",
    "SPA",
    "FastAPI",
    "Backend",
    "Frontend",
    "Joshua CG",
    "OJoshuaCG/datum",
    "OJoshuaCG/datum-frontend",
    "datum · gateway",
    "datum-frontend · SPA",
    "Backend · datum",
    "Frontend · datum-frontend",
    "datum",
    "datum-frontend",
)
TECHNICAL_PREFIXES = (
    "/",
    "datum.example.com",
    "http",
    "#",
    "git clone",
    "uv ",
    "pnpm ",
    "cd",
    "cp",
    ".env",
)


class VisibleTextCollector(html.parser.HTMLParser):
    """Junta el texto visible que NO está dentro de un elemento traducible ni de código."""

    SKIP_TAGS = {"script", "style", "code", "pre", "title"}
    VOID_TAGS = {
        "img",
        "meta",
        "link",
        "br",
        "use",
        "path",
        "rect",
        "circle",
        "ellipse",
        "input",
        "hr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.untranslated: set[str] = set()
        self.images: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "img" and attributes.get("src", "").startswith("assets/"):
            self.images.add(attributes["src"] or "")
        if tag in self.VOID_TAGS:
            return
        translated = (
            "data-i18n" in attributes
            or attributes.get("translate") == "no"
            or tag in self.SKIP_TAGS
            or (tag == "ul" and "tags" in (attributes.get("class") or ""))
        )
        self.stack.append((tag, translated))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "img" and (attributes.get("src") or "").startswith("assets/"):
            self.images.add(attributes["src"] or "")

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        text = normalize(data)
        if not text or any(translated for _, translated in self.stack):
            return
        if (
            text in UNTRANSLATED_ALLOWED
            or text.startswith(TECHNICAL_PREFIXES)
            or text in {"✓", "—"}
        ):
            return
        if all(not character.isalpha() for character in text):
            return
        self.untranslated.add(text)


def build() -> int:
    (SITE_DIR / "i18n").mkdir(exist_ok=True)
    problems: list[str] = []
    for slug, filename, module, current in PAGES:
        page = Page(slug)
        body = module.render(page)
        output = document(
            page, current=current, title=module.TITLE, description=module.DESCRIPTION, body=body
        )
        (SITE_DIR / filename).write_text(output, encoding="utf-8")

        dictionary = json.dumps(
            page.texts.english_by_spanish, ensure_ascii=False, indent=1, sort_keys=True
        )
        (SITE_DIR / "i18n" / f"{slug}.js").write_text(
            "// Generado por site_src/build.py: no editar a mano.\n"
            f"window.DATUM_EN = {dictionary};\n",
            encoding="utf-8",
        )

        collector = VisibleTextCollector()
        collector.feed(output)
        for image in sorted(collector.images):
            if not (SITE_DIR / image).is_file():
                problems.append(f"{filename}: falta la imagen {image}")
        for text in sorted(collector.untranslated):
            problems.append(f"{filename}: texto visible sin traducción: {text!r}")
        print(
            f"{filename}: {len(page.texts.english_by_spanish)} textos traducibles, {len(collector.images)} imágenes"
        )

    for problem in problems:
        print(f"  ✗ {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(build())
