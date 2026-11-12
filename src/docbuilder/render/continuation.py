"""Shared "(suite)" continuation pages for recipes split across slides.

Used by the ``simple`` template renderers for every planned continuation
page (``render.simple_pages``): a chrome header — recipe title, suffixed
"(suite)" — above the remaining blocks' flow. Ingredient groups keep the
page-1 reference layout (heading centered full width, items split in two
columns); the rest flows full width with source formatting via the
``faithful`` helpers, and ordered steps keep numbering across pages.
"""

from __future__ import annotations

import html as _html
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jinja2 import Environment
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.render.faithful import (
    OrderedNumbering,
    html_blocks,
    page_relative_dir,
    pptx_add_blocks,
)
from docbuilder.render.simple_pages import (
    _ING_COL_GAP_IN,
    _ING_COL_PAD_IN,
    _ING_GROUP_GAP_IN,
    _ING_HEADING_ROW_IN,
    _SUITE_HEADER_IN,
    ContinuationPagePlan,
    flow_height_in,
)
from docbuilder.templates.manifest import Margins

if TYPE_CHECKING:
    from pptx.presentation import Presentation

_SUITE_TITLE_PT = 14.0


@dataclass(frozen=True)
class ContinuationSegment:
    """One run of a continuation page's block flow.

    Ingredient blocks carry the ``ingredients`` role through the planner:
    consecutive ones form a group rendered with the page-1 two-column
    look (``heading`` full width, items split across two columns). Every
    other block joins a plain full-width flow segment.
    """

    is_ingredients: bool
    heading: Block | None
    blocks: list[Block]


def continuation_segments(blocks: list[Block]) -> list[ContinuationSegment]:
    """Split a continuation page's blocks into ingredient groups and flow.

    Mirrors ``ingredient_groups_for_recipe`` group semantics on the chunk
    itself: the planner already fused everything but keeps each group as
    (role=``ingredients`` heading + role=``ingredients`` items), so any
    run of consecutive ``ingredients`` blocks is one group.
    """
    segments: list[ContinuationSegment] = []
    flow: list[Block] = []

    def close_flow() -> None:
        if flow:
            segments.append(ContinuationSegment(False, None, list(flow)))
            flow.clear()

    i = 0
    while i < len(blocks):
        if blocks[i].role != "ingredients":
            flow.append(blocks[i])
            i += 1
            continue
        close_flow()
        start = i
        heading = blocks[i] if blocks[i].kind == "text" else None
        i += 1
        while i < len(blocks) and blocks[i].role == "ingredients":
            i += 1
        segments.append(ContinuationSegment(True, heading, blocks[start:i]))
    close_flow()
    return segments


def _flow_starts(
    plan: ContinuationPagePlan, segments: list[ContinuationSegment]
) -> list[tuple[int, str | None]]:
    """``(ordered_start, ordered_start_ref)`` for each flow segment.

    Numbered steps continue across every flow segment (and across pages),
    so each segment renders with the numbering state accumulated before
    it (\`\`OrderedNumbering`` restarts a segment whose ordered blocks open
    a different source list — a recipe's second preparation section).
    Ingredient segments advance the state too: their bullet items
    interrupt the numbered steps like any other list.
    """
    state = OrderedNumbering(plan.ordered_start, plan.ordered_start_ref)
    starts: list[tuple[int, str | None]] = []
    for segment in segments:
        starts.append(state.carried_start())
        for block in segment.blocks:
            state.next(block)
    return starts


def html_continuation_flow(plan: ContinuationPagePlan, image_base: str = "../images/") -> str:
    """Render a continuation plan's blocks as the "(suite)" flow HTML.

    Ingredient groups render with the page-1 look: the group heading,
    then its items inside ``.recipe-ingredients`` (two columns via the
    book stylesheet's ``column-count``). Plain flow runs full width,
    with numbered steps continuing across flow segments.
    """
    segments = continuation_segments(plan.blocks)
    starts = _flow_starts(plan, segments)
    parts: list[str] = []
    for s_idx, segment in enumerate(segments):
        if not segment.is_ingredients:
            ordered_start, ordered_start_ref = starts[s_idx]
            parts.append(
                html_blocks(
                    segment.blocks,
                    image_base=image_base,
                    ordered_start=ordered_start,
                    ordered_start_ref=ordered_start_ref,
                ).strip()
            )
            continue
        if segment.heading is not None:
            parts.append(html_blocks([segment.heading], image_base=image_base).strip())
        items = segment.blocks[1:] if segment.heading is not None else list(segment.blocks)
        if items:
            items_html = html_blocks(items, image_base=image_base).strip()
            parts.append(f'<div class="recipe-ingredients">\n{items_html}\n</div>')
    return "\n".join(part for part in parts if part)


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
    """Append one "(suite)" slide carrying ``plan``'s blocks.

    Ingredient groups render with the page-1 two-column look (heading
    centered full width, items split across two bullet columns); the rest
    flows full width under the "(suite)" header.
    """
    cx, cy, cw, _ = margins.content_box(page_size[0], page_size[1])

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

    segments = continuation_segments(plan.blocks)
    starts = _flow_starts(plan, segments)
    y = cy + _SUITE_HEADER_IN
    for s_idx, segment in enumerate(segments):
        if not segment.is_ingredients:
            # A sub-recipe title ("Sauce moutarde" in "Sauce pour fondue")
            # renders as the page-1 title row: a full-width heading box
            # advanced by the same 0.5in the page-1 renderer uses, so the
            # gap between the title and the "Ingrédients" heading it
            # introduces matches page 1 exactly (the plain flow box would
            # butt the next segment against the title text, at whatever
            # height the title block's own estimate gives).
            if (
                len(segment.blocks) == 1
                and segment.blocks[0].role == "title"
                and segment.blocks[0].text.strip()
            ):
                block = segment.blocks[0]
                _section_heading_box(slide, block, block.text, y, cw, cx)
                y += _ING_HEADING_ROW_IN + 0.05
                continue
            height = flow_height_in(segment.blocks, cw)
            if height <= 0.0:
                continue
            box = slide.shapes.add_textbox(Inches(cx), Inches(y), Inches(cw), Inches(height))
            tf = box.text_frame
            tf.word_wrap = True
            tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
            ordered_start, ordered_start_ref = starts[s_idx]
            pptx_add_blocks(
                tf,
                segment.blocks,
                ordered_start=ordered_start,
                ordered_start_ref=ordered_start_ref,
            )
            y += height
            continue

        items = segment.blocks[1:] if segment.heading is not None else list(segment.blocks)
        items = [b for b in items if b.kind == "list" or b.text.strip()]
        height_y = 0.0
        if segment.heading is not None:
            _section_heading_box(slide, segment.heading, "Ingrédients", y, cw, cx)
            height_y += _ING_HEADING_ROW_IN
        if items:
            mid = (len(items) + 1) // 2
            left_items, right_items = items[:mid], items[mid:]
            col_width = (cw - _ING_COL_GAP_IN) / 2
            col_height = (
                max(flow_height_in(left_items, col_width), flow_height_in(right_items, col_width))
                + _ING_COL_PAD_IN
            )
            _bullet_column(slide, cx, y + height_y, col_width, col_height, left_items)
            _bullet_column(
                slide,
                cx + col_width + _ING_COL_GAP_IN,
                y + height_y,
                col_width,
                col_height,
                right_items,
            )
            height_y += col_height
        y += height_y + _ING_GROUP_GAP_IN


def _section_heading_box(
    slide: Any,
    heading_block: Block | None,
    fallback_text: str,
    top_in: float,
    width_in: float,
    left_in: float,
) -> None:
    """Add the ingredient group heading as a full-width box (page-1 look)."""
    box = slide.shapes.add_textbox(
        Inches(left_in), Inches(top_in), Inches(width_in), Inches(_ING_HEADING_ROW_IN - 0.1)
    )
    tf = box.text_frame
    if heading_block is not None:
        pptx_add_blocks(tf, [heading_block])
    else:
        tf.text = fallback_text
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER


def _bullet_column(
    slide: Any,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
    blocks: list[Block],
) -> None:
    """Render one column of bullet-list blocks with source formatting."""
    if not blocks:
        return
    box = slide.shapes.add_textbox(
        Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in)
    )
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(tf, blocks)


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
    {html_continuation_flow(plan, image_base)}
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
