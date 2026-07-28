"""Simple PPTX renderer matching the reference layout."""

from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image
from docbuilder.templates.manifest import Margins


# Layout constants for an 8.5" x 11" slide.
_SLIDE_W = 8.5
_SLIDE_H = 11.0
_LEFT_COL_W = 3.3
_IMAGE_MAX_W = 3.5
_IMAGE_MAX_H = 3.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def _set_paragraph_italic(paragraph) -> None:
    """Force italic on every run in a paragraph (layout choice, not a token)."""
    for run in paragraph.runs:
        run.font.italic = True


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
    """Add a slide with the reference simple recipe layout."""
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    # ---- Title (top-left, large coral/salmon serif) ----
    title_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy), Inches(_LEFT_COL_W), Inches(1.0)
    )
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    title_blocks = [b for b in recipe.blocks if b.role == "title"]
    pptx_add_blocks(title_tf, title_blocks)
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="simple")

    # ---- Subtitle (blue sans-serif, wraps to two lines) ----
    subtitle_text, subtitle_index = _source_subtitle(recipe)
    if subtitle_text:
        subtitle_box = slide.shapes.add_textbox(
            Inches(cx), Inches(cy + 1.1), Inches(_LEFT_COL_W), Inches(0.70)
        )
        subtitle_tf = subtitle_box.text_frame
        subtitle_tf.word_wrap = True
        subtitle_tf.auto_size = MSO_AUTO_SIZE.NONE
        subtitle_tf.text = subtitle_text
        subtitle_p = subtitle_tf.paragraphs[0]
        subtitle_p.alignment = PP_ALIGN.LEFT
        ctx.style_set.apply_to_paragraph(
            subtitle_p, "section_heading", template="simple"
        )
        override_color = ctx.style_set.resolve_text_color(
            subtitle_text, ctx.config.text_color_overrides
        )
        if override_color:
            try:
                subtitle_p.font.color.rgb = RGBColor.from_string(
                    override_color.lstrip("#")
                )
            except Exception:
                pass

    # ---- Hero image (top-right) ----
    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    right_col_x = cx + cw - _IMAGE_MAX_W
    if first_image:
        width_emu, height_emu = _scaled_image_shape(
            first_image, Inches(_IMAGE_MAX_W), Inches(_IMAGE_MAX_H)
        )
        pptx_add_image(
            slide,
            first_image,
            Inches(right_col_x),
            Inches(cy),
            width=width_emu,
            height=height_emu,
        )

    # ---- Intro paragraph (italic, below title/subtitle on the left) ----
    section_start = _first_ingredient_index(recipe.blocks)
    intro_blocks = [
        b
        for i, b in enumerate(recipe.blocks)
        if b.role != "title"
        and b.kind != "image"
        and (section_start is None or i < section_start)
        and i != subtitle_index
        and not _is_empty_text_block(b)
    ]

    intro_y = cy + 1.25 if subtitle_text is None else cy + 1.9
    intro_box = slide.shapes.add_textbox(
        Inches(cx), Inches(intro_y), Inches(_LEFT_COL_W), Inches(1.1)
    )
    intro_tf = intro_box.text_frame
    intro_tf.word_wrap = True
    intro_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(intro_tf, intro_blocks)
    for paragraph in intro_tf.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        ctx.style_set.apply_to_paragraph(paragraph, "body", template="simple")
        _set_paragraph_italic(paragraph)

    # ---- Ingrédients heading (centered, coral/salmon) ----
    ingredients_y = intro_y + 1.2
    _section_heading(slide, "Ingrédients", ingredients_y, cw, cx, ctx)

    # ---- Two-column ingredient bullets ----
    ingredient_blocks = [
        b for b in recipe.blocks_for("ingredients") if b.kind == "list"
    ]
    list_top = ingredients_y + 0.35
    list_height = 2.0
    if ingredient_blocks:
        mid = (len(ingredient_blocks) + 1) // 2
        left_items, right_items = ingredient_blocks[:mid], ingredient_blocks[mid:]
        col_width = (cw - 0.3) / 2
        _bullet_column(slide, cx, list_top, col_width, list_height, left_items, ctx)
        _bullet_column(
            slide, cx + col_width + 0.3, list_top, col_width, list_height, right_items, ctx
        )

    # ---- Préparation heading (centered, coral/salmon) ----
    steps_y = list_top + list_height + 0.25
    _section_heading(slide, "Préparation", steps_y, cw, cx, ctx)

    # ---- Numbered steps (full width) ----
    steps_blocks = [b for b in recipe.blocks_for("steps") if b.kind == "list"]
    steps_box = slide.shapes.add_textbox(
        Inches(cx), Inches(steps_y + 0.35), Inches(cw), Inches(5.0)
    )
    steps_tf = steps_box.text_frame
    steps_tf.word_wrap = True
    steps_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(steps_tf, steps_blocks)
    for paragraph in steps_tf.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        ctx.style_set.apply_to_paragraph(paragraph, "steps", template="simple")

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
        for paragraph in notes_tf.paragraphs:
            ctx.style_set.apply_to_paragraph(paragraph, "notes", template="simple")


def _section_heading(
    slide, text: str, top_in: float, content_w: float, content_x: float, ctx: BuildContext
) -> None:
    """Add a centered section heading styled from config."""
    box = slide.shapes.add_textbox(
        Inches(content_x), Inches(top_in), Inches(content_w), Inches(0.35)
    )
    tf = box.text_frame
    tf.text = text
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    ctx.style_set.apply_to_paragraph(p, "section_heading", template="simple")
    p.alignment = PP_ALIGN.CENTER


def _bullet_column(
    slide,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
    blocks: list[Block],
    ctx: BuildContext,
) -> None:
    """Render a column of bullet-list blocks."""
    if not blocks:
        return
    box = slide.shapes.add_textbox(
        Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in)
    )
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(tf, blocks)
    for paragraph in tf.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        ctx.style_set.apply_to_paragraph(paragraph, "ingredients", template="simple")


def _is_source_subtitle_text(text: str | None) -> bool:
    """Return True if ``text`` looks like a source subtitle.

    Recognized source-attribution patterns (case- and accent-insensitive):
    - "RECETTE DE ..."
    - "RECETTE CRÉE(E) PAR ..."
    - "RECETTE INSPIRÉE DE ..."
    - "RECETTE FAITE PAR ..."
    - "RECETTE PAR ..."
    """
    if not text:
        return False
    normalized = fold_accent(text.strip()).lower()
    known_prefixes = (
        "recette de",
        "recette cree",
        "recette creee",
        "recette inspiree de",
        "recette faite par",
        "recette par",
    )
    return any(normalized.startswith(p) for p in known_prefixes)


def _is_empty_text_block(block: Block) -> bool:
    """Return True for text blocks that contain no visible content."""
    if block.kind != "text":
        return False
    if block.text.strip():
        return False
    return not any(run.text.strip() for run in block.runs)


def _source_subtitle(recipe: Recipe) -> tuple[str | None, int | None]:
    """Return the source subtitle text and its block index if present.

    A source subtitle is a body/intro paragraph that starts with 'RECETTE DE '
    (case-insensitive, accent-insensitive). Only blocks before the first
    ingredient/step/notes section are considered.
    """
    section_start = _first_ingredient_index(recipe.blocks)
    for i, block in enumerate(recipe.blocks):
        if block.role == "title":
            continue
        if section_start is not None and i >= section_start:
            break
        if block.kind != "image" and _is_source_subtitle_text(block.text):
            return block.text, i
    return None, None
