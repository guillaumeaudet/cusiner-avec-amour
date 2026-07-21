"""Two-column PPTX renderer."""

from pptx.util import Inches
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import pptx_add_blocks


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with ingredients left and steps right."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(Inches(0.3), Inches(0.3), Inches(5.4), Inches(0.6))
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    pptx_add_blocks(title_tf, [b for b in recipe.blocks if b.role == "title"])
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="two-column")

    left_box = slide.shapes.add_textbox(Inches(0.3), Inches(1.0), Inches(2.7), Inches(7.5))
    left_tf = left_box.text_frame
    left_tf.word_wrap = True
    left_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(left_tf, recipe.blocks_for("ingredients"))
    for paragraph in left_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "ingredients", template="two-column")

    right_box = slide.shapes.add_textbox(Inches(3.2), Inches(1.0), Inches(2.6), Inches(7.5))
    right_tf = right_box.text_frame
    right_tf.word_wrap = True
    right_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    pptx_add_blocks(right_tf, recipe.blocks_for("steps"))
    for paragraph in right_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "steps", template="two-column")
