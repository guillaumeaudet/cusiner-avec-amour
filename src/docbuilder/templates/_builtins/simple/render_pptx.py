"""Simple PPTX renderer matching the reference layout."""

from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.ir.section_role import infer_role
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image
from docbuilder.render.header_group import _HEADER_BLANK_PT, header_groups
from docbuilder.templates.manifest import Margins

# Layout constants for an 8.5" x 11" slide.
_SLIDE_W = 8.5
_SLIDE_H = 11.0
_LEFT_COL_W = 3.3
_IMAGE_MAX_W = 3.5
_IMAGE_MAX_H = 3.0
_HEADER_IMAGE_GAP = 0.2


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


def _first_ingredient_index(blocks: list[Block]) -> int | None:
    for i, block in enumerate(blocks):
        if block.role in {"ingredients", "steps", "notes"}:
            return i
    return None


def render_pptx(
    recipe: Recipe, ctx: BuildContext, presentation: object, margins: Margins | None = None
) -> None:
    """Add a slide with the reference simple recipe layout.

    All text (title, subtitle, headings, lists, notes) is rendered with its
    source .docx formatting via the faithful helpers; the template only
    decides geometry (boxes, columns, image placement).
    """
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    # Fixed vertical plan for an 8.5" x 11" page.
    ingredients_y = cy + 3.1
    header_h = ingredients_y - cy - 0.2

    # ---- Hero image (top-right) and header column width ----
    # The image is scaled to fit the max box first, then anchored at the
    # RIGHT edge of the content box, matching the original document. Images
    # narrower than the max width used to keep the max-width left anchor,
    # leaving dead space on the right and crowding the title column.
    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    image_left = cx + cw - _IMAGE_MAX_W
    width_emu = height_emu = 0
    if first_image:
        width_emu, height_emu = _scaled_image_shape(
            first_image, Inches(_IMAGE_MAX_W), Inches(_IMAGE_MAX_H)
        )
        image_left = cx + cw - (width_emu / 914400.0)
    header_w = image_left - cx - _HEADER_IMAGE_GAP

    # Where the ingredients section starts (first ingredients/steps/notes block).
    section_start = _first_ingredient_index(recipe.blocks)

    # ---- Header stack (top-left): title, provenance, note, free text ----
    # Pre-section blocks flow in source order in ONE textbox. The header's
    # sections (title / provenance / note) are always separated by one blank
    # line of _HEADER_BLANK_PT height — boundary paragraphs get their spacing
    # overridden; inside a section the source spacing stands.
    header_blocks = [
        b
        for i, b in enumerate(recipe.blocks)
        if b.kind != "image"
        and (section_start is None or i < section_start)
        and not _is_empty_text_block(b)
    ]
    header_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy), Inches(header_w), Inches(header_h)
    )
    header_tf = header_box.text_frame
    header_tf.word_wrap = True
    par_count = len(header_tf.paragraphs)
    for g_idx, group in enumerate(header_groups(header_blocks)):
        assert group, "header_groups only yields non-empty groups"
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

    # ---- Ingredients: groups of (heading, items) ----
    # A source with several ingredient lists (e.g. "Ingrédients de la salade"
    # then "Ingrédients de la vinaigrette") renders each group with its own
    # heading centered across the full width, followed by its items in two
    # columns; the next group starts below the previous one.
    groups = _ingredient_groups(recipe)
    y = ingredients_y
    if groups:
        for g_idx, (g_heading, g_items) in enumerate(groups):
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
                    _bullet_column(
                        slide, cx + col_width + 0.3, y, col_width, col_h, right_items
                    )
                    y += col_h
            y += 0.2
        steps_y = y + 0.05
    else:
        # Preserve the legacy geometry when no ingredient group exists.
        steps_y = ingredients_y + 0.35 + 2.0 + 0.25

    # ---- Préparation heading (source heading block, or synthesized) ----
    steps_heading = next(
        (
            b
            for b in recipe.blocks_for("steps")
            if b.kind == "text" and b.text.strip() and not _is_empty_text_block(b)
        ),
        None,
    )
    steps_flow = [
        b
        for b in recipe.blocks_for("steps")
        if b is not steps_heading and not _is_empty_text_block(b)
    ]
    if steps_heading is not None or steps_flow:
        _section_heading(slide, steps_heading, "Préparation", steps_y, cw, cx)

        # ---- Numbered steps (full width, clamped to the content box) ----
        steps_top = steps_y + 0.35
        steps_h = min(5.0, max(0.5, cy + ch - steps_top))
        steps_box = slide.shapes.add_textbox(
            Inches(cx), Inches(steps_top), Inches(cw), Inches(steps_h)
        )
        steps_tf = steps_box.text_frame
        steps_tf.word_wrap = True
        steps_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        pptx_add_blocks(steps_tf, steps_flow)

    # ---- Notes (anything left over) ----
    notes_blocks = [
        b
        for b in recipe.blocks_for("notes")
        if b.kind != "image" and not _is_empty_text_block(b)
    ]
    if notes_blocks:
        notes_box = slide.shapes.add_textbox(
            Inches(cx), Inches(cy + ch - 0.8), Inches(cw), Inches(0.8)
        )
        notes_tf = notes_box.text_frame
        notes_tf.word_wrap = True
        pptx_add_blocks(notes_tf, notes_blocks)


def _ingredient_groups(recipe: Recipe) -> list[tuple[Block | None, list[Block]]]:
    """Split ``ingredients`` blocks into (heading, items) groups.

    A text block that itself reads as a section heading ("Ingrédients …",
    "Préparation …") starts a new group; items appearing before any heading
    belong to the first group with ``heading=None``. Continuation fragments
    Word stores as plain paragraphs after a list item (e.g. "…finement" then
    "ciselés") are fused back into that item so they stay in the same column
    and paragraph as the source.
    """
    groups: list[tuple[Block | None, list[Block]]] = []
    heading: Block | None = None
    items: list[Block] = []
    for block in recipe.blocks_for("ingredients"):
        if _is_empty_text_block(block):
            continue
        if block.kind == "text" and infer_role(block.text, None, None) != "body":
            if heading is not None or items:
                groups.append((heading, items))
            heading, items = block, []
            continue
        if block.kind == "list":
            items.append(block)
        elif items and items[-1].kind == "list":
            # Continuation fragment: fuse into the preceding list item.
            prev = items[-1]
            runs: list = list(prev.runs)
            if (
                runs
                and block.runs
                and not runs[-1].text.endswith((" ", "\u00a0"))
                and not block.runs[0].text.startswith((" ", "\u00a0"))
            ):
                runs[-1] = runs[-1].model_copy(update={"text": runs[-1].text + " "})
            runs.extend(block.runs)
            items[-1] = prev.model_copy(
                update={
                    "text": (prev.text + " " + block.text).strip(),
                    "runs": runs,
                }
            )
        else:
            items.append(block)
    if heading is not None or items:
        groups.append((heading, items))
    return groups


# Rough text metrics for estimating the height of a bullet column (~11pt).
_COLUMNS_CHARS_PER_LINE = 34
_COLUMNS_LINE_H = 0.24
_COLUMNS_PAD = 0.15


def _column_height(left_items: list[Block], right_items: list[Block]) -> float:
    """Estimate the rendered height (in inches) of the taller bullet column."""
    import math

    def lines(items: list[Block]) -> int:
        return sum(
            max(1, math.ceil(len(item.text) / _COLUMNS_CHARS_PER_LINE))
            for item in items
        )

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


def _is_empty_text_block(block: Block) -> bool:
    """Return True for text blocks that contain no visible content."""
    if block.kind != "text":
        return False
    if block.text.strip():
        return False
    return not any(run.text.strip() for run in block.runs)
