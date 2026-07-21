"""Image-top PPTX renderer."""

from pptx.util import Inches, Emu
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with hero image at top and body below."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(5), Inches(0.6))
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    pptx_add_blocks(title_tf, [b for b in recipe.blocks if b.role == "title"])
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="image-top")

    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    top = Inches(1.0)
    if first_image:
        pptx_add_image(
            slide,
            first_image,
            Inches(0.5),
            Inches(1.0),
            width=Emu(first_image.width_emu) if first_image.width_emu else None,
            height=Emu(first_image.height_emu) if first_image.height_emu else None,
        )
        top = Inches(4.2)

    body_box = slide.shapes.add_textbox(Inches(0.5), top, Inches(5), Inches(8) - top)
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    body_blocks = [b for b in recipe.blocks if b.kind != "image" and b.role != "title"]
    pptx_add_blocks(tf, body_blocks)
    for paragraph in tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "body", template="image-top")
