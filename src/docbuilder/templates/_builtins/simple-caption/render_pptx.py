"""Simple-caption PPTX renderer.

The plain ``simple`` reference layout, except the header note's LAST
non-empty paragraph renders as a caption directly under the hero image
(right column) instead of inside the header's note column — for sources
that type a photo caption under their picture ("Marguerite avec ses
sœurs et belle-sœurs." in "Pouding économique"). Every layout decision
(page geometry, splitting, continuation slides) is delegated to the
``simple`` renderers; the caption split lives in
``docbuilder.render.caption``.
"""

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.render.caption import header_caption
from docbuilder.render.simple_pages import plan_simple_pages
from docbuilder.templates._builtins.simple import render_pptx as simple_pptx
from docbuilder.templates.manifest import Margins

_PAGE_SIZE = simple_pptx._PAGE_SIZE


def _caption(recipe: Recipe, ctx: BuildContext, margins: Margins) -> list[Block] | None:
    """The caption blocks for ``recipe``, or ``None`` (plain simple layout).

    Computed from the same plan the simple renderer builds, so the caption
    block is always the exact block that would otherwise close the header
    note column.
    """
    plan = plan_simple_pages(
        recipe,
        margins=margins,
        page_size=_PAGE_SIZE,
        split=ctx.config.templates.split,
        split_overrides=dict(ctx.config.templates.split_overrides),
        subrecipe_split=dict(ctx.config.templates.subrecipe_split),
    )
    return header_caption(plan.first)


def render_pptx(
    recipe: Recipe, ctx: BuildContext, presentation: object, margins: Margins | None = None
) -> None:
    margins = margins or Margins()
    simple_pptx.render_pptx(
        recipe, ctx, presentation, margins=margins, image_caption=_caption(recipe, ctx, margins)
    )


# The book writer imports this for index-mode TOC page numbers; the caption
# never adds a page (it only reflows page 1's header), so the simple
# template's counter is exact.
count_pptx_pages = simple_pptx.count_pptx_pages
