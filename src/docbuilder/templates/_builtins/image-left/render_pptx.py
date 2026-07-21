"""Image-left PPTX renderer."""

from pptx.util import Inches, Emu
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with image on the left and body on the right."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(Inches(0.3), Inches(0.3), Inches(5.4), Inches(0.6))
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    pptx_add_blocks(title_tf, [b for b in recipe.blocks if b.role == "title"])
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="image-left")

    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    if first_image:
        pptx_add_image(
            slide,
            first_image,
            Inches(0.3),
            Inches(1.0),
            width=Emu(first_image.width_emu) if first_image.width_emu else Inches(2),
            height=Emu(first_image.height_emu) if first_image.height_emu else Inches(8),
        )

    body_box = slide.shapes.add_textbox(Inches(2.7), Inches(1.0), Inches(3.1), Inches(7.5))
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    body_blocks = [b for b in recipe.blocks if b.kind != "image" and b.role != "title"]
    pptx_add_blocks(tf, body_blocks)
    for paragraph in tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "body", template="image-left")
