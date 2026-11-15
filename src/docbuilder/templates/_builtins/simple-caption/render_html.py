"""Simple-caption HTML renderer.

The plain ``simple`` reference layout, except the header note's LAST
non-empty paragraph renders as a caption in a ``<figcaption>`` under the
hero image (right column) instead of inside the intro note flow. Every
layout decision (page geometry, splitting, continuation pages) is
delegated to the ``simple`` renderers; the caption split lives in
``docbuilder.render.caption``.
"""

from pathlib import Path

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.render.caption import header_caption
from docbuilder.render.simple_pages import plan_simple_pages
from docbuilder.templates._builtins.simple import render_html as simple_html
from docbuilder.templates.manifest import Margins


def _caption(recipe: Recipe, ctx: BuildContext, margins: Margins) -> list[Block] | None:
    """The caption blocks for ``recipe``, or ``None`` (plain simple layout).

    Mirrors the page plan the simple HTML renderer builds so the caption
    block is always the exact block that would otherwise close the header
    note flow.
    """
    plan = plan_simple_pages(
        recipe,
        margins=margins,
        page_size=(ctx.config.output.page_width_in, ctx.config.output.page_height_in),
        split=ctx.config.templates.split,
        split_overrides=dict(ctx.config.templates.split_overrides),
        subrecipe_split=dict(ctx.config.templates.subrecipe_split),
    )
    return header_caption(plan.first)


def render_html(
    recipe: Recipe, ctx: BuildContext, out_dir: Path, margins: Margins | None = None
) -> None:
    margins = margins or Margins()
    simple_html.render_html(
        recipe, ctx, out_dir, margins=margins, image_caption=_caption(recipe, ctx, margins)
    )
