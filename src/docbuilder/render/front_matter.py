"""Render front-matter .docx files (title page, dedication, preface) as slides.

Front matter is not a recipe: it is whole-document book chrome. Each file is
poured into a single slide as taken from the source: paragraph order, empty
paragraphs (which carry the vertical layout), run formatting (font, size,
bold, italic, colour) and paragraph alignment are all preserved 1:1.
Tables and inline images are not supported and produce a WARNING when found.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from docx import Document
from docx.enum.dml import MSO_COLOR_TYPE
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Pt
from pptx.slide import Slide

from docbuilder.logging import get_logger

if TYPE_CHECKING:
    from pptx.presentation import Presentation


_PAGE_MARGIN_IN = 0.25
_EMPTY_FALLBACK_PT = 12.0

_ALIGN_BY_NAME = {
    WD_PARAGRAPH_ALIGNMENT.LEFT: None,
    WD_PARAGRAPH_ALIGNMENT.CENTER: "CENTER",
    WD_PARAGRAPH_ALIGNMENT.RIGHT: "RIGHT",
    WD_PARAGRAPH_ALIGNMENT.JUSTIFY: "JUSTIFY",
}

logger = get_logger()


def _paragraph_mark_size_pt(paragraph: Any, doc: Any) -> float:
    """Height Word gives a line in this document: paragraph-mark size first,
    then the Normal style, then the document default, then a 12pt fallback."""
    pPr = paragraph._p.pPr
    if pPr is not None:
        rPr = pPr.find(qn("w:rPr"))
        if rPr is not None:
            sz = rPr.find(qn("w:sz"))
            if sz is not None and sz.get(qn("w:val")):
                return float(sz.get(qn("w:val"))) / 2.0
    try:
        style_size = doc.styles["Normal"].font.size
        if style_size is not None:
            return float(style_size.pt)
    except KeyError:
        pass
    styles = doc.styles.element
    default = styles.find(qn("w:docDefaults"))
    if default is not None:
        sz = default.find(qn("w:rPrDefault") + "/" + qn("w:rPr") + "/" + qn("w:sz"))
        if sz is not None and sz.get(qn("w:val")):
            return float(sz.get(qn("w:val"))) / 2.0
    return _EMPTY_FALLBACK_PT


def _usable_paths(paths: list[Path]) -> list[Path]:
    """Filter configured front matter, warning when a file is missing."""
    usable: list[Path] = []
    for path in paths:
        if path.is_file():
            usable.append(path)
        else:
            logger.warning("Front-matter file not found (skipped): %s", path)
    return usable


def render_front_matter_doc(
    prs: Presentation,
    docx_path: Path,
    page_w_in: float,
    page_h_in: float,
) -> Slide:
    """Render one front-matter .docx as a single rich-text slide."""
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches

    doc = Document(str(docx_path))
    n_shapes = len(doc.inline_shapes) + len(doc.tables)
    if n_shapes:
        logger.warning(
            "Front matter %s: %d inline shape(s)/table(s) are not rendered "
            "(text-only front matter)",
            docx_path.name,
            n_shapes,
        )

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(
        Inches(_PAGE_MARGIN_IN),
        Inches(_PAGE_MARGIN_IN),
        Inches(page_w_in - 2 * _PAGE_MARGIN_IN),
        Inches(page_h_in - 2 * _PAGE_MARGIN_IN),
    )
    tf = box.text_frame
    tf.word_wrap = True

    for idx, source_para in enumerate(doc.paragraphs):
        para = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()

        if not source_para.runs:
            # Empty source line: keep the vertical layout by giving the empty
            # paragraph the height the source would have used.
            para.font.size = Pt(_paragraph_mark_size_pt(source_para, doc))
            continue

        if source_para.alignment is None:
            target_align = None
        else:
            target_align = _ALIGN_BY_NAME.get(source_para.alignment)
        if target_align is not None:
            para.alignment = getattr(PP_ALIGN, target_align)

        for source_run in source_para.runs:
            run = para.add_run()
            run.text = source_run.text
            font = run.font
            if source_run.font.size is not None:
                font.size = Pt(source_run.font.size.pt)
            if source_run.font.name is not None:
                font.name = source_run.font.name
            if source_run.font.bold is not None:
                font.bold = source_run.font.bold
            if source_run.font.italic is not None:
                font.italic = source_run.font.italic
            color = source_run.font.color
            if color is not None and color.type is MSO_COLOR_TYPE.RGB:
                font.color.rgb = color.rgb

    return cast(Slide, slide)
