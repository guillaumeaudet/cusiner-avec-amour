"""Image-top PPTX renderer."""

from pptx.util import Inches, Pt, Emu
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_pptx(recipe: Recipe, ctx: BuildContext, presentation: object) -> None:
    """Add a slide with hero image at top and body below."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)

    title_box = slide.shapes.add_textbox(
        Inches(0.5), Inches(0.3), Inches(5), Inches(0.6)
    )
    tf = title_box.text_frame
    tf.text = recipe.title
    tf.paragraphs[0].font.size = Pt(20)
    tf.paragraphs[0].font.name = "Calibri"

    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    top = Inches(1.0)
    if first_image:
        width = Emu(first_image.width_emu) if first_image.width_emu else Inches(5)
        height = Emu(first_image.height_emu) if first_image.height_emu else Inches(3)
        slide.shapes.add_picture(
            str(first_image.local_path),
            Inches(0.5),
            Inches(1.0),
            width=width,
            height=height,
        )
        top = Inches(4.2)

    body_text = "\n".join(b.text for b in recipe.blocks if b.kind != "image")
    body_box = slide.shapes.add_textbox(
        Inches(0.5), top, Inches(5), Inches(8) - top
    )
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    tf.text = body_text
    for paragraph in tf.paragraphs:
        paragraph.font.size = Pt(11)
        paragraph.font.name = "Calibri"
