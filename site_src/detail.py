"""Plantilla común de las páginas de detalle: cabecera del área, bloques y paginador."""

from dataclasses import dataclass

from layout import Area, Feature, Page, Shot, T, feature_block, page_hero, pager


@dataclass(frozen=True)
class DetailPage:
    area: Area
    lead: T
    hero_shot: Shot | None
    features: tuple[Feature, ...]
    # HTML adicional entre los bloques y el paginador (p. ej. una línea de tiempo).
    appendix: str = ""
    # HTML que reemplaza a la captura de la cabecera (p. ej. un diagrama).
    hero_visual: str = ""


def render_detail(page: Page, detail: DetailPage, toc_labels: dict[str, T]) -> str:
    """Arma la página. `toc_labels` da la etiqueta corta del índice para cada ancla."""
    toc = tuple((feature.anchor, toc_labels[feature.anchor]) for feature in detail.features)
    blocks = "".join(
        feature_block(page, feature, reverse=index % 2 == 1)
        for index, feature in enumerate(detail.features)
    )
    return (
        page_hero(page, detail.area, detail.lead, toc, detail.hero_shot, detail.hero_visual)
        + f'<section style="padding-top:1rem;padding-bottom:1rem"><div class="container">{blocks}</div></section>'
        + detail.appendix
        + pager(page, detail.area)
    )
