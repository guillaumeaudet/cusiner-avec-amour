"""Simple PPTX renderer matching the reference layout.

A recipe that exceeds one page (see ``docbuilder.render.simple_pages``)
renders across multiple slides: this layout on page 1, then "(suite)"
continuation slides flowing the remaining blocks full width.
"""

from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.render.continuation import pptx_continuation_slide
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image
from docbuilder.render.header_group import _HEADER_BLANK_PT, header_sections
from docbuilder.render.simple_pages import (  # noqa: F401 — re-exports kept for tests
    _is_empty_text_block,
    flow_height_in,
    ingredient_groups_for_recipe as _ingredient_groups,
    measured_flow_height_in,
    plan_simple_pages,
)
from docbuilder.templates.manifest import Margins

# Layout constants for an 8.5" x 11" slide.
_SLIDE_W = 8.5
_SLIDE_H = 11.0
_LEFT_COL_W = 3.3
_IMAGE_MAX_W = 3.5
_IMAGE_MAX_H = 3.0
_HEADER_IMAGE_GAP = 0.2

# Caption under the hero image (caption templates): the small gap between
# the image's bottom edge and the caption box, and the height padding for
# the caption's text box.
_CAPTION_GAP_IN = 0.08
_CAPTION_PAD_IN = 0.1

# Full-width note band (per-recipe "note_full_width" special case): extra
# height padding for the band's box, and the gap anchoring it right below
# the header content (and before the ingredients section that follows it).
_NOTE_BAND_PAD_IN = 0.1
_NOTE_BAND_GAP_IN = 0.15

# The section transition the Préparation heading gets below the ingredient
# columns, mirrored for every section that follows a flowed text block:
# one column pad (the height estimator's box slack), one group gap, one
# heading lead. The heading's own source spacing (space_before) renders
# inside its box on top of this, exactly as it does for Ingrédients and
# Préparation — so every section gap follows the same rhythm.
_SECTION_GAP_IN = 0.4

_PAGE_SIZE = (_SLIDE_W, _SLIDE_H)


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def _scaled_image_shape(image, max_w, max_h):
    """Return (width, height) Emu values fitting inside max dimensions."""
    if image.width_emu and image.height_emu:
        src_w = Emu(image.width_emu)
        src_h = Emu(image.height_emu)
        scale = min(max_w / src_w, max_h / src_h, 1.0)
        return Emu(int(src_w * scale)), Emu(int(src_h * scale))
    return Emu(int(max_w)), Emu(int(max_h))


def render_pptx(
    recipe: Recipe,
    ctx: BuildContext,
    presentation: object,
    margins: Margins | None = None,
    image_caption: list[Block] | None = None,
) -> None:
    """Render the recipe's slides (page-1 layout, then "(suite)" pages).

    All text (title, subtitle, headings, lists, notes) is rendered with its
    source .docx formatting via the faithful helpers; the template only
    decides geometry (boxes, columns, image placement). Splitting follows
    ``[templates] split`` in the build config.

    ``image_caption`` (caption templates) renders the given header-note
    block in a box under the hero image instead of inside the header
    column.
    """
    margins = margins or Margins()
    plan = plan_simple_pages(
        recipe,
        margins=margins,
        page_size=_PAGE_SIZE,
        split=ctx.config.templates.split,
        split_overrides=dict(ctx.config.templates.split_overrides),
        subrecipe_split=dict(ctx.config.templates.subrecipe_split),
    )

    _render_first_slide(
        presentation,
        recipe,
        plan.first,
        margins,
        roomy=bool(plan.continuations),
        note_full_width=ctx.config.templates.note_full_width.get(recipe.recipe_id, False),
        color_remap=dict(ctx.config.color_remap),
        image_caption=image_caption,
    )
    for continuation in plan.continuations:
        pptx_continuation_slide(recipe, continuation, presentation, margins, _PAGE_SIZE)


def count_pptx_pages(recipe: Recipe, ctx: BuildContext, margins: Margins | None = None) -> int:
    """Number of slides this recipe renders to, without touching a deck.

    Used by the book writer for index-mode TOC page numbers; must agree
    exactly with ``render_pptx``.
    """
    margins = margins or Margins()
    plan = plan_simple_pages(
        recipe,
        margins=margins,
        page_size=_PAGE_SIZE,
        split=ctx.config.templates.split,
        split_overrides=dict(ctx.config.templates.split_overrides),
        subrecipe_split=dict(ctx.config.templates.subrecipe_split),
    )
    return plan.page_count


def _render_first_slide(
    presentation: object,
    recipe: Recipe,
    first,
    margins: Margins,
    roomy: bool = False,
    note_full_width: bool = False,
    color_remap: dict[str, str] | None = None,
    image_caption: list[Block] | None = None,
) -> None:
    """Add the page-1 slide with the reference simple recipe layout.

    ``roomy`` is set when the recipe splits across pages: page 1 then
    follows the original print (no reserved empty ingredient region, no
    5in steps-box cap) instead of the single-page shrink-to-fit geometry.
    ``note_full_width`` (per-recipe config) renders the header's free-text
    note (anecdote) as a full-width band anchored directly below the
    header content (title column / hero image), with the ingredients
    section following it, instead of inside the narrow header column.
    ``color_remap`` (build config) find/replaces run colors on the
    provenance lines only.
    ``image_caption`` (caption templates) renders the given header-note
    block in a right-anchored box directly under the hero image; the block
    is dropped from the note column so it renders only there, and the
    ingredients anchor clears the caption's box.
    ``first.unit_titles`` anchors sub-recipe titles ("Sauce du Diable" in
    "Sauce pour fondue"): each renders as a full-width source-formatted
    heading above its unit's first ingredient group.
    """
    cx, cy, cw, ch = _content_box(margins)

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    # ---- Hero image (top-right) and header column width ----
    # The image is scaled to fit the max box first, then anchored at the
    # RIGHT edge of the content box, matching the original document. Images
    # narrower than the max width used to keep the max-width left anchor,
    # leaving dead space on the right and crowding the title column.
    first_image_block = first.image_block
    first_image = first_image_block.image if first_image_block is not None else None
    image_left = cx + cw - _IMAGE_MAX_W
    width_emu = height_emu = 0
    if first_image:
        width_emu, height_emu = _scaled_image_shape(
            first_image, Inches(_IMAGE_MAX_W), Inches(_IMAGE_MAX_H)
        )
        image_left = cx + cw - (width_emu / 914400.0)
    header_w = image_left - cx - _HEADER_IMAGE_GAP

    # ---- Header stack (top-left): title, provenance, note, free text ----
    # Pre-section blocks flow in source order in ONE textbox. The header's
    # sections (title / provenance / note) are always separated by one blank
    # line of _HEADER_BLANK_PT height — boundary paragraphs get their spacing
    # overridden; inside a section the blocks arrive pre-normalized from
    # header_sections (zeroed paragraph gaps, single line spacing), so the
    # header's rhythm is uniform across recipes. The note
    # section leaves the column when ``note_full_width`` is set: it renders
    # as its own full-width band below the header zone instead.
    header_blocks = first.header_blocks
    titles, provenance, notes = header_sections(header_blocks, color_remap)
    if image_caption:
        # The caption renders under the hero image, not in the note column.
        caption_keys = {block.text.strip() for block in image_caption}
        notes = [block for block in notes if block.text.strip() not in caption_keys]
    if note_full_width and notes:
        column_groups = [g for g in (titles, provenance) if g]
        note_blocks: list[Block] = list(notes)
    else:
        column_groups = [g for g in (titles, provenance, notes) if g]
        note_blocks = []

    # ---- Caption under the hero image (caption templates) ----
    # Geometry for a right-anchored box just below the image, computed
    # before the vertical plan so the ingredients anchor clears it.
    caption_y = caption_h = 0.0
    has_caption = bool(image_caption) and first_image is not None
    if has_caption:
        caption_w = width_emu / 914400.0
        caption_h = flow_height_in(list(image_caption), caption_w) + _CAPTION_PAD_IN
        caption_y = cy + height_emu / 914400.0 + _CAPTION_GAP_IN

    # ---- Vertical plan: ingredients anchor below the header stack ----
    # The reserved ingredients_y (cy + 3.1) assumes a shallow header, but a
    # long wrapped title with provenance and anecdote lines runs deeper than
    # the reserved zone — the column's text used to overflow straight into
    # the "Ingrédients" heading. When the actual stack is deeper, everything
    # below shifts down; the reserved zone wins otherwise. A caption box
    # under the hero image clears the anchor the same way.
    stack_h = (
        sum(flow_height_in(g, header_w) for g in column_groups)
        + (len(column_groups) - 1) * _HEADER_BLANK_PT / 72.0
        if column_groups
        else 0.0
    )
    ingredients_y = max(cy + 3.1, cy + stack_h + 0.2)
    if has_caption:
        ingredients_y = max(ingredients_y, caption_y + caption_h + _CAPTION_GAP_IN)
    header_h = ingredients_y - cy - 0.2

    header_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy), Inches(header_w), Inches(header_h)
    )
    header_tf = header_box.text_frame
    header_tf.word_wrap = True
    par_count = len(header_tf.paragraphs)
    for g_idx, group in enumerate(column_groups):
        assert group, "header column groups are non-empty"
        pptx_add_blocks(header_tf, group)
        paragraphs = header_tf.paragraphs
        if g_idx:
            try:
                paragraphs[par_count - 1].space_after = Pt(0)
                paragraphs[par_count].space_before = Pt(_HEADER_BLANK_PT)
            except (IndexError, ValueError):
                pass
        par_count = len(header_tf.paragraphs)
    if not header_tf.text.strip():
        header_tf.text = recipe.title

    # ---- Hero image (top-right) ----
    if first_image:
        pptx_add_image(
            slide,
            first_image,
            Inches(image_left),
            Inches(cy),
            width=width_emu,
            height=height_emu,
        )
        if has_caption:
            caption_box = slide.shapes.add_textbox(
                Inches(image_left),
                Inches(caption_y),
                Inches(width_emu / 914400.0),
                Inches(caption_h),
            )
            caption_tf = caption_box.text_frame
            caption_tf.word_wrap = True
            pptx_add_blocks(caption_tf, list(image_caption))

    # ---- Full-width note band (per-recipe special case) ----
    # Anchored directly below the header content — the title column or the
    # hero image, whichever ends lower — so the note sits where the
    # anecdote appears in other recipes (near the top), not at the fixed
    # header-zone bottom. The ingredients section follows the band.
    if note_blocks:
        column_h = flow_height_in([b for group in column_groups for b in group], header_w)
        if len(column_groups) > 1:
            # The renderer inserts one blank line between header sections.
            column_h += (len(column_groups) - 1) * _HEADER_BLANK_PT / 72.0
        image_bottom = (cy + height_emu / 914400.0) if first_image else cy
        note_y = max(cy + column_h, image_bottom) + _NOTE_BAND_GAP_IN
        note_h = flow_height_in(note_blocks, cw) + _NOTE_BAND_PAD_IN
        note_box = slide.shapes.add_textbox(Inches(cx), Inches(note_y), Inches(cw), Inches(note_h))
        note_tf = note_box.text_frame
        note_tf.word_wrap = True
        note_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        pptx_add_blocks(note_tf, note_blocks)
        ingredients_y = note_y + note_h + _NOTE_BAND_GAP_IN

    # ---- Ingredients: groups of (heading, items) ----
    # A source with several ingredient lists (e.g. "Ingrédients de la salade"
    # then "Ingrédients de la vinaigrette") renders each group with its own
    # heading centered across the full width, followed by its items in two
    # columns; the next group starts below the previous one.
    #
    # Side-by-side pairs (planner: groups whose heading AND items share one
    # multi-column source section — "PARTIE 1" | "PARTIE 2" in "Pain blanc
    # maison") render as one row of two half-width columns: each column
    # carries its group's heading (source formatting, Word centers it in
    # the half page) and its items in a single bullet column, exactly what
    # the source's two-column continuous section shows.
    groups = first.ingredient_groups
    pair_right_of = {left: right for left, right in first.side_by_side_pairs}
    title_by_group = {g: t for g, t in first.unit_titles}
    y = ingredients_y
    if groups:
        g_idx = 0
        while g_idx < len(groups):
            anchor = title_by_group.get(g_idx)
            if anchor is not None:
                # Sub-recipe title ("Sauce du Diable"): full-width heading
                # in source formatting, above its unit's first group.
                _section_heading(slide, anchor, anchor.text, y, cw, cx)
                y += 0.5
            g_heading, g_items = groups[g_idx]
            if g_idx in pair_right_of:
                r_heading, r_items = groups[pair_right_of[g_idx]]
                col_width = (cw - 0.3) / 2
                columns = []
                for heading, items in ((g_heading, g_items), (r_heading, r_items)):
                    blocks = [b for b in items if not _is_empty_text_block(b)]
                    if heading is not None:
                        blocks.insert(0, heading)
                    columns.append(blocks)
                row_h = max(flow_height_in(blocks, col_width) for blocks in columns) + 0.15
                for c_idx, blocks in enumerate(columns):
                    x = cx + c_idx * (col_width + 0.3)
                    _bullet_column(slide, x, y, col_width, row_h, blocks)
                y += row_h + 0.2
                g_idx += 2
                continue
            if g_heading is not None or g_items:
                if g_idx == 0:
                    # First heading is synthesized when the source has none.
                    _section_heading(slide, g_heading, "Ingrédients", y, cw, cx)
                else:
                    _section_heading(slide, g_heading, g_heading.text, y, cw, cx)
            y += 0.45
            if g_items:
                g_items = [b for b in g_items if b.kind == "list" or b.text.strip()]
                if g_items:
                    mid = (len(g_items) + 1) // 2
                    left_items, right_items = g_items[:mid], g_items[mid:]
                    col_width = (cw - 0.3) / 2
                    col_h = _column_height(left_items, right_items)
                    _bullet_column(slide, cx, y, col_width, col_h, left_items)
                    _bullet_column(slide, cx + col_width + 0.3, y, col_width, col_h, right_items)
                    y += col_h
            y += 0.2
            g_idx += 1
        steps_y = y + 0.05
    else:
        # No ingredient group: no reserved empty ingredient region —
        # content flows right below the header zone (single-page and
        # split plans alike).
        steps_y = ingredients_y + 0.05

    # ---- Préparation heading (source heading block, or synthesized) ----
    steps_heading = next(
        (
            b
            for b in first.steps_blocks
            if b.kind == "text" and b.text.strip() and not _is_empty_text_block(b)
        ),
        None,
    )
    steps_flow = [
        b for b in first.steps_blocks if b is not steps_heading and not _is_empty_text_block(b)
    ]
    # Top for the next section's box: the measured bottom of the last
    # flowed section plus the mirrored section transition. Chained through
    # the trailing groups so each section follows the previous one with the
    # same rhythm (the heading's own space_before renders inside its box).
    # Measured, not the planner's conservative estimate: the estimate
    # wraps ~66 characters per 7in line where the actual pour fits ~80,
    # so a section anchored on it floats up to an inch below the real
    # steps text ("Astuces" pinned to the page bottom over a void).
    next_section_y: float | None = None
    if steps_heading is not None or steps_flow:
        _section_heading(slide, steps_heading, "Préparation", steps_y, cw, cx)

        # ---- Numbered steps (full width) ----
        steps_top = steps_y + 0.35
        if roomy:
            # Split plans carry what the original page 1 carried: use the
            # full space under the header zone (no shrink-to-fit cap).
            steps_h = max(0.5, cy + ch - steps_top)
        else:
            steps_h = min(5.0, max(0.5, cy + ch - steps_top))
        steps_box = slide.shapes.add_textbox(
            Inches(cx), Inches(steps_top), Inches(cw), Inches(steps_h)
        )
        steps_tf = steps_box.text_frame
        steps_tf.word_wrap = True
        steps_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        pptx_add_blocks(steps_tf, steps_flow)
        if not roomy:
            next_section_y = (
                steps_top
                + (measured_flow_height_in(steps_flow, cw) if steps_flow else 0.0)
                + _SECTION_GAP_IN
            )

    # ---- Trailing ingredient groups (parser re-routed sections) ----
    # Groups the source types after the steps section ("Version Oncle
    # Jacques") render below the steps text, each with its heading centered
    # full-width and its items in two bullet columns — the same treatment
    # the page-1 ingredient groups get. Split plans carry them on the last
    # continuation page instead, so page 1 shows none there.
    trailing_groups = first.trailing_ingredient_groups
    if trailing_groups:
        t_y = next_section_y if next_section_y is not None else steps_y
        for t_heading, t_items in trailing_groups:
            if t_heading is not None:
                _section_heading(slide, t_heading, t_heading.text, t_y, cw, cx)
                t_y += 0.45
            t_items = [b for b in t_items if b.kind == "list" or b.text.strip()]
            if t_items:
                mid = (len(t_items) + 1) // 2
                left_items, right_items = t_items[:mid], t_items[mid:]
                col_width = (cw - 0.3) / 2
                col_h = _column_height(left_items, right_items)
                _bullet_column(slide, cx, t_y, col_width, col_h, left_items)
                _bullet_column(slide, cx + col_width + 0.3, t_y, col_width, col_h, right_items)
                t_y += col_h
            t_y += 0.2
        # The loop leaves one group pad after the last column; the next
        # section's box adds only the heading lead on top of it — the same
        # transition a following heading gets below the ingredient columns.
        next_section_y = t_y + 0.05

    # ---- Trailing prose sections (notes) ----
    # "Bagatelle" / "Astuces" follow the steps in the source, so they flow
    # right below the steps section (and any trailing groups) with the same
    # transition the Préparation heading gets below the ingredient lists —
    # not pinned to the page bottom.
    notes_blocks = first.notes_blocks
    if notes_blocks:
        notes_y = next_section_y if next_section_y is not None else cy + ch - 0.8
        notes_h = flow_height_in(notes_blocks, cw) + 0.15
        notes_box = slide.shapes.add_textbox(
            Inches(cx), Inches(notes_y), Inches(cw), Inches(notes_h)
        )
        notes_tf = notes_box.text_frame
        notes_tf.word_wrap = True
        notes_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        pptx_add_blocks(notes_tf, notes_blocks)


# Rough text metrics for estimating the height of a bullet column (~11pt).
_COLUMNS_CHARS_PER_LINE = 34
_COLUMNS_LINE_H = 0.24
_COLUMNS_PAD = 0.15


def _column_height(left_items: list[Block], right_items: list[Block]) -> float:
    """Estimate the rendered height (in inches) of the taller bullet column."""
    import math

    def lines(items: list[Block]) -> int:
        return sum(max(1, math.ceil(len(item.text) / _COLUMNS_CHARS_PER_LINE)) for item in items)

    return max(lines(left_items), lines(right_items)) * _COLUMNS_LINE_H + _COLUMNS_PAD


def _section_heading(
    slide,
    heading_block: Block | None,
    fallback_text: str,
    top_in: float,
    content_w: float,
    content_x: float,
) -> None:
    """Add a section heading using the source heading block when present.

    The source's own heading paragraph is rendered with its formatting. When
    the source has no heading for the section, a plain fallback label is
    rendered (no template typography).
    """
    box = slide.shapes.add_textbox(
        Inches(content_x), Inches(top_in), Inches(content_w), Inches(0.35)
    )
    tf = box.text_frame
    if heading_block is not None:
        pptx_add_blocks(tf, [heading_block])
    else:
        tf.text = fallback_text
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER


def _bullet_column(
    slide,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
    blocks: list[Block],
) -> None:
    """Render a column of bullet-list blocks with source formatting."""
    if not blocks:
        return
    box = slide.shapes.add_textbox(
        Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in)
    )
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(tf, blocks)
