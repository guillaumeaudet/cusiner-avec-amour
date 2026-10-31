"""Shared "(suite)" continuation pages for recipes split across slides.

Used by the ``simple`` template renderers for every planned continuation
page (``render.simple_pages``): a chrome header — recipe title, suffixed
"(suite)" — above a full-width flow of the remaining blocks. No images and
no reference layout here; text flows with source formatting via the
``faithful`` helpers, and ordered steps keep numbering across pages.
"""

from __future__ import annotations

from __future__ import annotations

import html as _html
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import html_blocks, page_relative_dir, pptx_add_blocks
from docbuilder.render.simple_pages import ContinuationPagePlan, _SUITE_HEADER_IN
from docbuilder.templates.manifest import Margins

if TYPE_CHECKING:
    from pptx.presentation import Presentation

_SUITE_TITLE_PT = 14.0


def suite_title(recipe_title: str) -> str:
    """Chrome header text for a continuation page."""
    return f"{recipe_title} (suite)"


def pptx_continuation_slide(
    recipe: Recipe,
    plan: ContinuationPagePlan,
    presentation: "Presentation",
    margins: Margins,
    page_size: tuple[float, float],
) -> None:
    """Append one "(suite)" slide carrying ``plan``'s blocks full width."""
    cx, cy, cw, ch = margins.content_box(page_size[0], page_size[1])

    slide = presentation.slides.add_slide(presentation.slide_layouts[6])

    header_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy), Inches(cw), Inches(_SUITE_HEADER_IN - 0.05)
    )
    header_tf = header_box.text_frame
    header_tf.word_wrap = True
    header_tf.text = suite_title(recipe.title)
    run = header_tf.paragraphs[0].runs[0]
    run.font.bold = True
    run.font.size = Pt(_SUITE_TITLE_PT)

    body_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy + _SUITE_HEADER_IN), Inches(cw), Inches(ch - _SUITE_HEADER_IN)
    )
    body_tf = body_box.text_frame
    body_tf.word_wrap = True
    body_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(body_tf, plan.blocks, ordered_start=plan.ordered_start)


def html_continuation_page(
    recipe: Recipe,
    plan: ContinuationPagePlan,
    out_dir: Path,
    ctx: BuildContext,
    env: Environment,
    margins: Margins,
) -> None:
    """Write one "(suite)" HTML preview page next to the recipe's main page.

    The file is named ``{recipe_id}-page{N}.html`` (N >= 2) so the TOC link
    keeps pointing at the recipe's first page.
    """
    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    image_base = page_relative_dir(out_dir, ctx.paths.images)

    content = f"""<div class="recipe-suite">
  <header class="recipe-suite-header">
    <h2 class="recipe-suite-title">{_html.escape(suite_title(recipe.title))}</h2>
  </header>
  <div class="recipe-suite-flow">
    {html_blocks(plan.blocks, image_base=image_base, ordered_start=plan.ordered_start)}
  </div>
</div>"""

    page_no = 1 + plan.page_index
    page_html = env.get_template("_layout.html.j2").render(
        title=suite_title(recipe.title),
        base_path=base_path,
        content=content,
        margin_top=margins.top,
        margin_bottom=margins.bottom,
        margin_left=margins.left,
        margin_right=margins.right,
        page_width=ctx.config.output.page_width_in,
        page_height=ctx.config.output.page_height_in,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}-page{page_no}.html").write_text(page_html, encoding="utf-8")
