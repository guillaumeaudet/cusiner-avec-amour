"""Unit tests: front-matter .docx → PPTX slide rendering."""

import base64
import io
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches

import docbuilder.render.front_matter as front_matter
from docbuilder.render.front_matter import render_front_matter_doc

# A 1x1 transparent PNG, used as test image bytes.
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _docx(
    path: Path,
    *,
    breaks: int = 0,
) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.size = Pt(11)
    # Deterministic source geometry: Letter page, 1in margins all around.
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)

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


def _add_floating_drawing(
    para,
    rid: str,
    *,
    width_emu: int,
    height_emu: int,
    x_emu: int,
    y_emu: int,
    behind: bool,
    shape_id: int,
) -> None:
    """Attach one anchored (floating) ``w:drawing`` to ``para`` inside a run."""
    drawing = parse_xml(
        f"""<w:drawing {nsdecls("w", "wp", "a", "pic", "r")}>
  <wp:anchor behindDoc="{"1" if behind else "0"}" simplePos="0" relativeHeight="0">
    <wp:simplePos x="0" y="0"/>
    <wp:positionH relativeFrom="column"><wp:posOffset>{x_emu}</wp:posOffset></wp:positionH>
    <wp:positionV relativeFrom="paragraph"><wp:posOffset>{y_emu}</wp:posOffset></wp:positionV>
    <wp:extent cx="{width_emu}" cy="{height_emu}"/>
    <wp:wrapNone/>
    <wp:docPr id="{shape_id}" name="image{shape_id}.png"/>
    <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
      <pic:pic>
        <pic:nvPicPr>
          <pic:cNvPr id="0" name="image{shape_id}.png"/>
          <pic:cNvPicPr/>
        </pic:nvPicPr>
        <pic:blipFill><a:blip r:embed="{rid}"/></pic:blipFill>
        <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/></a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
      </pic:pic>
    </a:graphicData></a:graphic>
  </wp:anchor>
</w:drawing>"""
    )
    run = para.add_run()
    run._r.append(drawing)


def _paragraph_tops_fresh(docx_path: Path, box_w: float = 6.5) -> list[float]:
    """flow tops of a saved .docx, computed the way the renderer does."""
    return front_matter._paragraph_tops(Document(str(docx_path)), box_w)


# positionH/positionV resolvers under test resolve offsets on the slide.
_resolve_x = front_matter._resolve_x
_resolve_y = front_matter._resolve_y


def test_front_matter_renders_runs_and_empty_lines(tmp_path: Path) -> None:
    docx_path = tmp_path / "front.docx"
    _docx(docx_path)

    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    slide = render_front_matter_doc(prs, docx_path, 8.5, 11)

    assert len(prs.slides) == 1
    box = slide.shapes[0]
    # The source document's own page box: 1in margins (python-docx default).
    assert box.left == Inches(1.0)
    assert box.width == Inches(8.5 - 2.0)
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


def test_front_matter_textbox_clamps_to_letter_deck(tmp_path: Path) -> None:
    """An A4 matter doc clamps its content box to the deck page (8.5 x 11)."""
    docx_path = tmp_path / "front.docx"
    _docx(docx_path)
    doc = Document(str(docx_path))
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    doc.save(str(docx_path))

    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    slide = render_front_matter_doc(prs, docx_path, 8.5, 11)

    box = slide.shapes[0]
    a4_w_in = Mm(210).inches
    # Width = source column (8.27 - 2), which fits the deck; height = source
    # content box (11.69 - 2 = 9.69), just under the deck's 10in below top.
    assert abs(box.width.inches - (a4_w_in - 2.0)) < 0.01
    assert abs(box.height.inches - (Mm(297).inches - 2.0)) < 0.01
    assert box.left == Inches(1.0)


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


def test_floating_images_place_and_stack_like_the_source(tmp_path: Path) -> None:
    """Anchored drawings reproduce their position, size, and z-order.

    A behindDoc frame goes under the text box and in front pictures; a
    paragraph-anchored image sits at the anchor paragraph's flow position
    plus its positionV offset; positionH stays column-relative (1:1).
    """
    docx_path = tmp_path / "front.docx"
    doc = Document()
    doc.styles["Normal"].font.size = Pt(11)
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    doc.add_paragraph().add_run("Titre").font.size = Pt(12)
    doc.add_paragraph()  # empty line
    anchor_para = doc.add_paragraph()  # carries both drawings

    (rid, _) = doc.part.get_or_add_image(io.BytesIO(_PNG_BYTES))
    _add_floating_drawing(
        anchor_para,
        rid,
        width_emu=1828800,  # 2.0in x 1.5in frame, behind the text
        height_emu=1371600,
        x_emu=1828800,  # 2.0in from the column's left edge
        y_emu=228600,  # 0.25in below the anchor paragraph
        behind=True,
        shape_id=1,
    )
    _add_floating_drawing(
        anchor_para,
        rid,
        width_emu=1097280,  # 1.2in x 1.0in photo, in front
        height_emu=914400,
        x_emu=2743200,  # 3.0in
        y_emu=457200,  # 0.5in
        behind=False,
        shape_id=2,
    )
    doc.save(str(docx_path))

    prs = Presentation()
    slide = render_front_matter_doc(prs, docx_path, 8.5, 11)

    pictures = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    textbox = next(s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.TEXT_BOX)
    assert len(pictures) == 2
    # z-order: the behind frame must precede the text box (matching Word's
    # behindDoc placement), the front picture lands after it.
    assert [s.shape_type for s in slide.shapes] == [
        MSO_SHAPE_TYPE.PICTURE,
        MSO_SHAPE_TYPE.TEXT_BOX,
        MSO_SHAPE_TYPE.PICTURE,
    ]
    assert textbox is not pictures[0] and textbox is not pictures[1]

    tops = _paragraph_tops_fresh(docx_path)
    frame, photo = pictures
    # positionH stays column-relative (source column left edge = 1in margin).
    assert frame.left == Inches(1.0 + 2.0)
    assert frame.width == Inches(2.0)
    assert frame.height == Inches(1.5)
    # positionV stacks on the anchor paragraph's estimated flow top.
    assert frame.top == Inches(1.0 + tops[2] + 0.25)
    assert photo.left == Inches(1.0 + 3.0)
    assert photo.top == Inches(1.0 + tops[2] + 0.5)
    assert photo.width == Inches(1.2)
    assert photo.height == Inches(1.0)


def test_floating_image_position_resolvers() -> None:
    """relativeFrom handling: column/margin vs page, paragraph vs margin."""
    # positionH: column-relative offsets ride on the content box left edge;
    # page-relative offsets are absolute on the slide.
    assert _resolve_x(("column", 2.0), 1.0, 8.5) == 3.0
    assert _resolve_x(("margin", 2.0), 1.0, 8.5) == 3.0
    assert _resolve_x(("page", 2.0), 1.0, 8.5) == 2.0

    # positionV: paragraph anchors stack on the paragraph's flow position;
    # margin anchors ride the top margin; page anchors are absolute.
    assert _resolve_y(("paragraph", 0.5), 1.0, 2.0, 11.0) == 3.5
    assert _resolve_y(("margin", 0.5), 1.0, 2.0, 11.0) == 1.5
    assert _resolve_y(("page", 3.0), 1.0, 2.0, 11.0) == 3.0
