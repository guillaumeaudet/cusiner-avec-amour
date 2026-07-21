"""Cover PPTX renderer for section divider slides.

Custom signature: render_pptx(section_name, ctx, presentation).
"""

from pptx.enum.text import PP_ALIGN
from pptx.util import Inches

from docbuilder.context import BuildContext


def render_pptx(section_name: str, ctx: BuildContext, presentation: object) -> None:
    """Add a section divider slide."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)
    box = slide.shapes.add_textbox(Inches(0.5), Inches(3.5), Inches(5), Inches(2))
    tf = box.text_frame
    tf.text = section_name
    p = tf.paragraphs[0]
    ctx.style_set.apply_to_paragraph(p, "title", template="cover")
    p.alignment = PP_ALIGN.CENTER
