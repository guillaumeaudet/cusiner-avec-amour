"""Cover PPTX renderer for section divider slides.

Custom signature: render_pptx(section_name, ctx, presentation, margins=None,
chapter_name=""). With a non-empty ``chapter_name`` the divider shows the
chapter (smaller, per ``divider_chapter``) above the section name (per
``divider_section``); without one it shows the section name alone.
"""

from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.templates.manifest import Margins


_SLIDE_W = 8.5
_SLIDE_H = 11.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def render_pptx(
    section_name: str,
    ctx: BuildContext,
    presentation: object,
    margins: Margins | None = None,
    chapter_name: str = "",
) -> None:
    """Add a section divider slide."""
    margins = margins or Margins()
    cx, cy, cw, ch = _content_box(margins)

    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)
    # A chapter line is added on top: lift the box by its height so the
    # section name keeps sitting roughly where the single-line divider did.
    box_top = cy + ch * 0.4 - (0.45 if chapter_name else 0.0)
    box = slide.shapes.add_textbox(Inches(cx), Inches(box_top), Inches(cw), Inches(ch * 0.3))
    tf = box.text_frame
    tf.word_wrap = True

    if chapter_name:
        chapter = tf.paragraphs[0]
        chapter.text = chapter_name
        ctx.style_set.apply_to_paragraph(chapter, "divider_chapter", template="cover")
        chapter.alignment = PP_ALIGN.CENTER
        chapter.space_after = Pt(6)
        paragraph = tf.add_paragraph()
    else:
        paragraph = tf.paragraphs[0]
    paragraph.text = section_name
    ctx.style_set.apply_to_paragraph(paragraph, "divider_section", template="cover")
    paragraph.alignment = PP_ALIGN.CENTER
