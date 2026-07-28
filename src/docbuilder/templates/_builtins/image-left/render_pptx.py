"""Image-left PPTX renderer."""

from pptx.util import Inches, Emu
from pptx.enum.text import MSO_AUTO_SIZE

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image
from docbuilder.templates.manifest import Margins


_SLIDE_W = 8.5
_SLIDE_H = 11.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def render_pptx(
    recipe: Recipe, ctx: BuildContext, presentation: object, margins: Margins | None = None
) -> None:
    """Add a slide with image on the left and body on the right."""
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)
    gap = 0.2
    image_w = cw * 0.4
    body_w = cw - image_w - gap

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
        ctx.style_set.apply_to_paragraph(paragraph, "title", template="image-left")

    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    if first_image:
        pptx_add_image(
            slide,
            first_image,
            Inches(cx),
            Inches(cy + 0.7),
            width=Emu(first_image.width_emu) if first_image.width_emu else Inches(image_w),
            height=Emu(first_image.height_emu) if first_image.height_emu else Inches(ch - 0.7),
        )

    body_box = slide.shapes.add_textbox(
        Inches(cx + image_w + gap), Inches(cy + 0.7), Inches(body_w), Inches(ch - 0.7)
    )
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    body_blocks = [b for b in recipe.blocks if b.kind != "image" and b.role != "title"]
    pptx_add_blocks(tf, body_blocks)
    for paragraph in tf.paragraphs:
        ctx.style_set.apply_to_paragraph(paragraph, "body", template="image-left")
