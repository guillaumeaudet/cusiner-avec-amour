"""Cover PPTX renderer for section divider slides.

Custom signature: render_pptx(section_name, ctx, presentation, margins=None).
"""

from pptx.enum.text import PP_ALIGN
from pptx.util import Inches

from docbuilder.context import BuildContext
from docbuilder.templates.manifest import Margins


_SLIDE_W = 8.5
_SLIDE_H = 11.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def render_pptx(
    section_name: str, ctx: BuildContext, presentation: object, margins: Margins | None = None
) -> None:
    """Add a section divider slide."""
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)
    box = slide.shapes.add_textbox(
        Inches(cx), Inches(cy + ch * 0.4), Inches(cw), Inches(ch * 0.2)
    )
    tf = box.text_frame
    tf.text = section_name
    p = tf.paragraphs[0]
    ctx.style_set.apply_to_paragraph(p, "title", template="cover")
    p.alignment = PP_ALIGN.CENTER
