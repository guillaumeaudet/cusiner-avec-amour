"""Cover PPTX renderer for section divider slides.

Custom signature: render_pptx(section_name, ctx, presentation, margins=None,
chapter_name=""). With a non-empty ``chapter_name`` the divider shows the
chapter (smaller, per ``divider_chapter``) above the section name (per
``divider_section``); without one it shows the section name alone.
"""

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.templates.manifest import Margins


_SLIDE_W = 8.5
_SLIDE_H = 11.0


def _content_box(margins):
    """Return the content box inside the configured margins."""
    return margins.content_box(_SLIDE_W, _SLIDE_H)


def _add_rule(slide, ctx: BuildContext, cx: float, top_in: float, cw: float) -> None:
    """Draw the configured divider rule: a thin centered filled rectangle
    (``width_pct`` of the content-box width) with no outline."""
    rule = ctx.style_set.config.divider_rule
    assert rule is not None  # callers check before drawing
    width_in = cw * rule.width_pct / 100.0
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(cx + (cw - width_in) / 2.0),
        Inches(top_in),
        Inches(width_in),
        Emu(int(rule.thickness_pt * 12700)),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(rule.color.lstrip("#"))
    shape.line.fill.background()
    shape.shadow.inherit = False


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
    # With a rule configured, reserve the rule's vertical span (thickness +
    # its gaps) inside the same lift so the line lands between the two
    # paragraphs instead of pushing the section name down the page.
    rule = ctx.style_set.config.divider_rule if chapter_name else None
    rule_lift_in = 0.0
    if rule is not None:
        rule_lift_in = (rule.thickness_pt + rule.space_above_pt + rule.space_below_pt) / 72.0
    box_top = cy + ch * 0.4 - ((0.45 + rule_lift_in) if chapter_name else 0.0)
    box = slide.shapes.add_textbox(Inches(cx), Inches(box_top), Inches(cw), Inches(ch * 0.3))
    tf = box.text_frame
    tf.word_wrap = True

    if chapter_name:
        chapter = tf.paragraphs[0]
        chapter.text = chapter_name
        ctx.style_set.apply_to_paragraph(chapter, "divider_chapter", template="cover")
        chapter.alignment = PP_ALIGN.CENTER
        # The rule's spacing replaces the plain 6pt gap under the chapter
        # line; the rule shape is drawn in that gap below.
        chapter.space_after = (
            Pt(rule.space_above_pt + rule.space_below_pt) if rule is not None else Pt(6)
        )
        paragraph = tf.add_paragraph()
    else:
        paragraph = tf.paragraphs[0]
    paragraph.text = section_name
    ctx.style_set.apply_to_paragraph(paragraph, "divider_section", template="cover")
    paragraph.alignment = PP_ALIGN.CENTER

    if rule is not None:
        # Center the rule in the gap between the chapter text's bottom and
        # the section text's top. The gap is the chapter paragraph's
        # space_after (space_above + space_below); the chapter text itself
        # starts one text-frame top inset (default 0.05") below the box top
        # and occupies ≈ 1.2 × its font size of line height.
        chapter_token = ctx.style_set.resolve("divider_chapter", template="cover")
        chapter_line_in = (chapter_token.size_pt or 20.0) * 1.2 / 72.0
        top_inset_in = Emu(tf.margin_top).inches
        chapter_bottom = box_top + top_inset_in + chapter_line_in
        gap_center = chapter_bottom + (rule.space_above_pt + rule.space_below_pt) / 144.0
        rule_top = gap_center - rule.thickness_pt / 144.0
        _add_rule(slide, ctx, cx, rule_top, cw)
