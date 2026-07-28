"""Two-column PPTX renderer."""

from pptx.util import Inches
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import pptx_add_blocks
from docbuilder.templates.manifest import Margins


_SLIDE_W = 8.5
_SLIDE_H = 11.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def render_pptx(
    recipe: Recipe, ctx: BuildContext, presentation: object, margins: Margins | None = None
) -> None:
    """Add a slide with ingredients left and steps right."""
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)
    gap = 0.3
    col_w = (cw - gap) / 2

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy), Inches(cw), Inches(0.6)
    )
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    pptx_add_blocks(title_tf, [b for b in recipe.blocks if b.role == "title"])
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="two-column")

    left_box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy + 0.7), Inches(col_w), Inches(ch - 0.7)
    )
    left_tf = left_box.text_frame
    left_tf.word_wrap = True
    left_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(left_tf, recipe.blocks_for("ingredients"))
    for paragraph in left_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "ingredients", template="two-column")

    right_box = slide.shapes.add_textbox(
        Inches(cx + col_w + gap), Inches(cy + 0.7), Inches(col_w), Inches(ch - 0.7)
    )
    right_tf = right_box.text_frame
    right_tf.word_wrap = True
    right_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(right_tf, recipe.blocks_for("steps"))
    for paragraph in right_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "steps", template="two-column")
