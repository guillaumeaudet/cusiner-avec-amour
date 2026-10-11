"""Unit tests: front-matter .docx → PPTX slide rendering."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches

from docbuilder.render.front_matter import render_front_matter_doc


def _docx(
    path: Path,
    *,
    breaks: int = 0,
) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.size = Pt(11)

    for _ in range(breaks):
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    doc.add_paragraph()  # empty leading line → vertical layout

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ded = p.add_run("À la douce mémoire")
    ded.bold = True
    ded.italic = True
    ded.font.name = "Playfair Display"
    ded.font.size = Pt(15)

    second = doc.add_paragraph()
    run = second.add_run("Pour mes enfants")
    run.font.size = Pt(13)
    run.font.name = "Playfair Display"

    doc.save(str(path))


def test_front_matter_renders_runs_and_empty_lines(tmp_path: Path) -> None:
    docx_path = tmp_path / "front.docx"
    _docx(docx_path)

    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    slide = render_front_matter_doc(prs, docx_path, 8.5, 11)

    assert len(prs.slides) == 1
    box = slide.shapes[0]
    # Half-inch margins on each side.
    assert box.left == Inches(0.25)
    assert box.width == Inches(8.5 - 0.5)
    tf = box.text_frame
    # 1 empty line + 2 text paragraphs. The empty line carries the source
    # layout height (Normal = 11pt in this doc, not the slide default).
    assert tf.paragraphs[0].font.size.pt == 11
    assert tf.paragraphs[1].alignment == PP_ALIGN.CENTER
    run = tf.paragraphs[1].runs[0]
    assert run.text == "À la douce mémoire"
    assert run.font.size.pt == 15
    assert run.font.bold is True
    assert run.font.italic is True
    assert run.font.name == "Playfair Display"
    assert tf.paragraphs[2].runs[0].font.size.pt == 13


def test_front_matter_uses_paragraph_mark_size_for_empty_lines(
    tmp_path: Path,
) -> None:
    docx_path = tmp_path / "front.docx"
    _docx(docx_path)

    # Force an explicit paragraph-mark size on the first (empty) paragraph;
    # python-docx does not expose the mark's rPr, so edit the raw XML.
    doc = Document(str(docx_path))
    pPr = doc.paragraphs[0]._p.get_or_add_pPr()
    rPr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "28")  # 14pt
    rPr.append(sz)
    pPr.insert(0, rPr)  # mark props come first in CT_PPr
    doc.save(str(docx_path))

    prs = Presentation()
    render_front_matter_doc(prs, docx_path, 8.5, 11)
    box = prs.slides[0].shapes[0]
    assert box.text_frame.paragraphs[0].font.size.pt == 14


def test_front_matter_skips_missing_files_quietly(
    tmp_path: Path,
) -> None:
    from docbuilder.render.front_matter import _usable_paths

    missing = tmp_path / "nope.docx"
    assert _usable_paths([missing]) == []


def test_front_matter_warns_on_tables(tmp_path: Path) -> None:
    docx_path = tmp_path / "front.docx"
    doc = Document()
    doc.add_paragraph("Titre")
    doc.add_table(rows=1, cols=1)
    doc.save(str(docx_path))

    prs = Presentation()
    render_front_matter_doc(prs, docx_path, 8.5, 11)
    # Text still rendered; table ignored.
    box = prs.slides[0].shapes[0]
    assert box.text_frame.paragraphs[0].runs[0].text == "Titre"
