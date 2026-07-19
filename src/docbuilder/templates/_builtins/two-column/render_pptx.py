"""Two-column PPTX renderer."""

from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with ingredients left and steps right."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(
        Inches(0.3), Inches(0.3), Inches(5.4), Inches(0.6)
    )
    tf = title_box.text_frame
    tf.text = recipe.title
    tf.paragraphs[0].font.size = Pt(20)
    tf.paragraphs[0].font.name = "Calibri"

    left_text = "\n".join(b.text for b in recipe.blocks_for("ingredients"))
    left_box = slide.shapes.add_textbox(
        Inches(0.3), Inches(1.0), Inches(2.7), Inches(7.5)
    )
    tf = left_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    tf.text = left_text
    for paragraph in tf.paragraphs:
        paragraph.font.size = Pt(11)
        paragraph.font.name = "Calibri"

    right_text = "\n".join(b.text for b in recipe.blocks_for("steps"))
    right_box = slide.shapes.add_textbox(
        Inches(3.2), Inches(1.0), Inches(2.6), Inches(7.5)
    )
    tf = right_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    tf.text = right_text
    for paragraph in tf.paragraphs:
        paragraph.font.size = Pt(11)
        paragraph.font.name = "Calibri"
