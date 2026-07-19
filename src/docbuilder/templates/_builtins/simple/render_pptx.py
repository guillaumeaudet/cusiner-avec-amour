"""Simple PPTX renderer."""

from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with title and wrapped body text."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(
        Inches(0.5), Inches(0.5), Inches(5), Inches(0.8)
    )
    title_tf = title_box.text_frame
    title_tf.text = recipe.title
    title_tf.paragraphs[0].font.size = Pt(24)
    title_tf.paragraphs[0].font.name = "Calibri"

    body_box = slide.shapes.add_textbox(
        Inches(0.5), Inches(1.4), Inches(5), Inches(7)
    )
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    body_text = "\n".join(b.text for b in recipe.blocks if b.kind != "image")
    tf.text = body_text
    for paragraph in tf.paragraphs:
        paragraph.font.size = Pt(11)
        paragraph.font.name = "Calibri"
