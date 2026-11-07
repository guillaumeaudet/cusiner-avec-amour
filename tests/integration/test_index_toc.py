"""Integration test: index-mode TOC mirrors the source INDEX .docx style.

The TOC pages are the original index document poured onto slides — fonts,
sizes, colours, manual-space indentation, blank spacing and order — with a
deck page number appended to matched entry lines (right tab, entry-styled,
no hyperlinks).
"""

import re
from pathlib import Path

import pytest
from docx import Document
from docx.shared import Mm, Pt as DocxPt
from docx.shared import RGBColor as DocxRGB
from pptx import Presentation
from pptx.oxml.ns import qn
from typer.testing import CliRunner

from docbuilder.cli import app
from docbuilder.render.toc_index import (
    _ENTRY_BULLET,
    _ENTRY_HANG_IN,
    _ENTRY_MARL_IN,
    _NUMBER_CLEAR_IN,
)
from tests.integration import _write_docx, write_index_docx


def _index_config(tmp_path: Path, index: Path) -> Path:
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
index = "{index}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "image-top"
""",
        encoding="utf-8",
    )
    return config


def _styled_index(tmp_path: Path) -> Path:
    """An INDEX docx with distinct run styling to check for on the slides."""
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(recettes / "Mousse.docx", "Mousse", ["Chocolat"], ["Battre"])
    doc = Document()
    doc.add_paragraph("")
    title = doc.add_paragraph("       INDEX DES RECETTES")
    title.runs[0].font.size = DocxPt(32)
    heading = doc.add_paragraph("                    PLATS")
    heading.runs[0].font.size = DocxPt(16)
    entry1 = doc.add_paragraph("       1. POULET RÔTI")
    run = entry1.runs[0]
    run.font.size = DocxPt(12)
    run.font.bold = True
    run.font.name = "Georgia"
    run.font.color.rgb = DocxRGB(0x38, 0x76, 0x1D)
    entry2 = doc.add_paragraph("       2. GATEAU FANTOME")
    entry2.runs[0].font.size = DocxPt(12)
    entry2.runs[0].font.bold = True
    path = tmp_path / "INDEX RECETTES.docx"
    doc.save(str(path))
    return path


def _toc_run_specs(slide) -> list[tuple[str, str | None, float | None, str | None]]:
    """(text, font, size_pt, color) per run on the TOC slide."""
    specs = []
    for paragraph in slide.shapes[0].text_frame.paragraphs:
        for run in paragraph.runs:
            color = None
            if run.font.color is not None and run.font.color.type is not None:
                color = str(run.font.color.rgb) if run.font.color.rgb else None
            specs.append(
                (
                    run.text,
                    run.font.name,
                    run.font.size.pt if run.font.size else None,
                    color,
                )
            )
    return specs


def test_toc_keeps_source_style_and_numbers(tmp_path: Path) -> None:
    index = _styled_index(tmp_path)
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    toc_slide = prs.slides[1]  # slide 0 is the book-opening blank

    # Title and heading styles survive (32pt / 16pt lines).
    specs = _toc_run_specs(toc_slide)
    title_run = next(spec for spec in specs if "INDEX DES RECETTES" in spec[0])
    assert title_run[2] == 32.0
    heading_run = next(spec for spec in specs if spec[0].strip() == "PLATS")
    assert heading_run[2] == 16.0

    # The source's entry colour becomes the bullet colour; the item text and
    # its appended page number are set black. The "1." row numbering and the
    # hand-typed indent are gone; the bullet keeps Georgia 12pt bold and
    # ends with the tab that snaps the text to the entry margin.
    entry_para = next(
        p
        for p in toc_slide.shapes[0].text_frame.paragraphs
        if p.runs and any(r.text.strip() == "POULET RÔTI" for r in p.runs)
    )
    entry_runs = [
        (
            r.text,
            r.font.name,
            r.font.size.pt if r.font.size else None,
            str(r.font.color.rgb) if r.font.color and r.font.color.type is not None else None,
        )
        for r in entry_para.runs
    ]
    assert entry_runs == [
        (_ENTRY_BULLET + "\t", "Georgia", 12.0, "38761D"),
        ("POULET RÔTI", "Georgia", 12.0, "000000"),
        ("\t5", "Georgia", 12.0, "000000"),
    ]

    # Real hanging indent: wrapped lines align at the entry text margin, the
    # bullet hangs left of it, and a left tab snaps the text to the margin;
    # marR reserves the number column's clear zone on the right.
    pPr = entry_para._p.find(qn("a:pPr"))
    assert pPr.get("marL") == str(int(_ENTRY_MARL_IN * 914400))
    assert pPr.get("indent") == str(-int(_ENTRY_HANG_IN * 914400))
    assert pPr.get("marR") == str(int(_NUMBER_CLEAR_IN * 914400))
    tabs = pPr.find(qn("a:tabLst"))
    # The right tab sits flush with the text area (box minus the default
    # 0.1" insets): a page number right-aligned at the right margin.
    tab_r = toc_slide.shapes[0].width - int(2 * 0.1 * 914400)
    assert [(int(t.get("pos")), t.get("algn")) for t in tabs.findall(qn("a:tab"))] == [
        (int(_ENTRY_MARL_IN * 914400), "l"),
        (tab_r, "r"),
    ]

    # Unmatched entries render but get no page number.
    unmatched = [text for text, *_ in specs if "GATEAU FANTOME" in text]
    assert len(unmatched) == 1 and "\t" not in unmatched[0]

    # No hyperlinks anywhere on the TOC slide (printed-book usage).
    hyperlink_ops = [
        r
        for paragraph in toc_slide.shapes[0].text_frame.paragraphs
        for r in paragraph.runs
        if r._r.find(qn("a:rPr") + "/" + qn("a:hlinkClick")) is not None
    ]
    assert hyperlink_ops == []

    # The number points at the slide whose footer shows that same number.
    assert prs.slides[5].shapes[-1].text_frame.text.strip() == "5"


def test_toc_numbers_match_footer_pages(tmp_path: Path) -> None:
    _named_corpus = tmp_path / "Recettes"
    _named_corpus.mkdir()
    _write_docx(_named_corpus / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(_named_corpus / "Mousse.docx", "Mousse", ["Ch"], ["Battre"])
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(
        index,
        [("PLATS", ["POULET RÔTI"]), ("DOUCEURS", ["MOUSSE", "GATEAU FANTOME"])],
    )
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # Opening blank + TOC + padding blank (the first divider must open on
    # an odd page) + PLATS divider + blank + Poulet + padding blank
    # (Poulet ended on an even page, so DOUCEURS would start on a left
    # one) + DOUCEURS divider + blank + Mousse = 10 slides.
    assert len(prs.slides) == 10
    numbers = [
        (
            "".join(r.text for r in p.runs[:-1]).strip(),
            int(p.runs[-1].text.split("\t")[1]),
        )
        for p in prs.slides[1].shapes[0].text_frame.paragraphs
        if len(p.runs) >= 2 and "\t" in p.runs[-1].text
    ]
    assert numbers == [
        (f"{_ENTRY_BULLET}\tPOULET RÔTI", 5),
        (f"{_ENTRY_BULLET}\tMOUSSE", 9),
    ]
    for _, page in numbers:
        footer = prs.slides[page].shapes[-1].text_frame.text.strip()
        assert footer == str(page)


def test_long_toc_entry_wraps_clear_of_the_number(tmp_path: Path) -> None:
    """An entry long enough to reach the page-number tab must wrap inside the
    text area, and the tab stop must sit inside that wrap width — the two
    together keep any title from running through its page number."""
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    long_title = "BAVETTES BRAISÉES À LA BIÈRE ET AUX OIGNONS À LA MIJOTEUSE"
    _write_docx(recettes / f"{long_title}.docx", long_title, ["Sel"], ["Cuire"])
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(None, [long_title])])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    shape = prs.slides[1].shapes[0]
    assert shape.text_frame.word_wrap is True

    # Tab stops are measured from the text area (box minus default 0.1"
    # insets): each one must land inside the wrap width. The one matched
    # entry carries two: its left snap tab and the number's right tab.
    text_area_w = shape.width - 2 * 91440
    found = 0
    for paragraph in shape.text_frame.paragraphs:
        pPr = paragraph._p.find(qn("a:pPr"))
        if pPr is None:
            continue
        for tab in pPr.findall(qn("a:tabLst") + "/" + qn("a:tab")):
            found += 1
            assert 0 < int(tab.get("pos")) <= text_area_w
    assert found == 2

    # The entry still gets its page number, on the wrapped line.
    entry = next(
        p for p in shape.text_frame.paragraphs if any(long_title[:8] in r.text for r in p.runs)
    )
    assert "\t" in entry.runs[-1].text


def test_toc_number_size_ignores_blank_spacing_runs(tmp_path: Path) -> None:
    """The page number sizes to its entry's visible text.

    The source's hand-typed indent can survive as an all-space run at another
    size (16pt) before the 12pt item text; that layout relic must not size
    the number, or one number towers over an otherwise even column.
    """
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(recettes / "Mousse.docx", "Mousse", ["Chocolat"], ["Battre"])
    doc = Document()
    heading = doc.add_paragraph("PLATS")
    heading.runs[0].font.size = DocxPt(16)
    entry1 = doc.add_paragraph()
    spacer = entry1.add_run("                    ")  # hand-typed indent, 16pt
    spacer.font.size = DocxPt(16)
    run = entry1.add_run("1. POULET RÔTI")
    run.font.size = DocxPt(12)
    run.font.bold = True
    run.font.name = "Georgia"
    entry2 = doc.add_paragraph("2. MOUSSE")
    entry2.runs[0].font.size = DocxPt(12)
    entry2.runs[0].font.bold = True
    entry2.runs[0].font.name = "Georgia"
    index = tmp_path / "INDEX RECETTES.docx"
    doc.save(str(index))
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    toc_slide = prs.slides[1]  # slide 0 is the book-opening blank

    numbered = [
        p
        for p in toc_slide.shapes[0].text_frame.paragraphs
        if p.runs and re.fullmatch(r"\t\d+", p.runs[-1].text)
    ]
    assert len(numbered) == 2
    # Both numbers share the item text's size — the 16pt blank spacer run is
    # a layout relic, not item text, so it must not inflate the number.
    assert [
        (p.runs[-1].font.name, p.runs[-1].font.size.pt if p.runs[-1].font.size else None)
        for p in numbered
    ] == [("Georgia", 12.0), ("Georgia", 12.0)]

    # The spacer run never renders: the relic entry's runs are bullet, text
    # and number only (all 12pt).
    relic = next(
        p
        for p in toc_slide.shapes[0].text_frame.paragraphs
        if p.runs and any(r.text.strip() == "POULET RÔTI" for r in p.runs)
    )
    assert [(r.text, r.font.size.pt if r.font.size else None) for r in relic.runs] == [
        (_ENTRY_BULLET + "\t", 12.0),
        ("POULET RÔTI", 12.0),
        (relic.runs[-1].text, 12.0),
    ]


def test_toc_rows_render_bold(tmp_path: Path) -> None:
    """Every entry row renders bold: bullet, item text and page number.

    The source's entries are bold; rows that lost their bold formatting in a
    stray edit (run bold unset, or even explicitly off) are normalized so
    the whole column reads even. Section headings keep the source's own
    weight.
    """
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(recettes / "Mousse.docx", "Mousse", ["Chocolat"], ["Battre"])
    _write_docx(recettes / "Tarte.docx", "Tarte", ["Pâte"], ["Cuire"])
    doc = Document()
    heading = doc.add_paragraph("PLATS")
    heading.runs[0].font.size = DocxPt(16)
    entry1 = doc.add_paragraph("1. POULET RÔTI")  # intact: explicit bold
    entry1.runs[0].font.size = DocxPt(12)
    entry1.runs[0].font.bold = True
    entry1.runs[0].font.name = "Georgia"
    entry2 = doc.add_paragraph("2. MOUSSE")  # stray edit: no run bold at all
    entry2.runs[0].font.size = DocxPt(12)
    entry2.runs[0].font.name = "Georgia"
    entry3 = doc.add_paragraph("3. TARTE")  # stray edit: bold explicitly off
    entry3.runs[0].font.size = DocxPt(12)
    entry3.runs[0].font.bold = False
    entry3.runs[0].font.name = "Georgia"
    index = tmp_path / "INDEX RECETTES.docx"
    doc.save(str(index))
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    toc_slide = prs.slides[1]  # slide 0 is the book-opening blank

    numbered = [
        p
        for p in toc_slide.shapes[0].text_frame.paragraphs
        if p.runs and re.fullmatch(r"\t\d+", p.runs[-1].text)
    ]
    assert len(numbered) == 3
    # Every row: bullet, item text and number are all bold (True), whatever
    # the source run said.
    assert [[bool(r.font.bold) for r in p.runs] for p in numbered] == [
        [True, True, True],
        [True, True, True],
        [True, True, True],
    ]

    # The section heading keeps the source's own weight (bold was never set).
    heading_para = next(
        p
        for p in toc_slide.shapes[0].text_frame.paragraphs
        if p.runs and p.runs[0].text.strip() == "PLATS"
    )
    assert heading_para.runs[0].font.bold is None


def test_toc_page_box_tolerates_float_twips(tmp_path: Path) -> None:
    """Page geometry written as stray-float twip text — '1440.0000000000002',
    as some editors leave in w:pgMar/w:pgSz — parses instead of crashing
    python-docx's strictly-typed attribute (``int('1440.0…')``)."""
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(None, ["POULET RÔTI"])])
    doc = Document(str(index))
    section = doc.sections[0]
    section._sectPr.find(qn("w:pgMar")).set(qn("w:left"), "1440.0000000000002")
    section._sectPr.find(qn("w:pgMar")).set(qn("w:top"), "1439.999999999998")
    section._sectPr.find(qn("w:pgSz")).set(qn("w:w"), "12240.0000000000002")
    section._sectPr.find(qn("w:pgSz")).set(qn("w:h"), "15840.000000000003")
    doc.save(str(index))
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    shape = prs.slides[1].shapes[0]
    assert shape.top == pytest.approx(914400, rel=1e-3)  # 1in-ish margin
    assert shape.left == pytest.approx(914400, rel=1e-3)
    assert shape.width == pytest.approx(6.25 * 914400, rel=1e-3)  # R margin stays 1.25"
    assert shape.height == pytest.approx(9.0 * 914400, rel=1e-3)


def test_toc_pages_break_like_the_document(tmp_path: Path) -> None:
    """The TOC flows in the index .docx's own page box, with its line rule.

    An A4 column (8.27 x 11.69in minus 1in margins = 6.27 x 9.69in) is
    placed at the document's top margin on the Letter slide, and every
    paragraph carries the source's line rule (the template default:
    276/240 auto = 1.15 multiple), so PowerPoint packs the lines like Word.
    """
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(None, ["POULET RÔTI"])])
    doc = Document(str(index))
    doc.sections[0].page_width = Mm(210)
    doc.sections[0].page_height = Mm(297)
    doc.sections[0].left_margin = Mm(25.4)
    doc.sections[0].right_margin = Mm(25.4)
    doc.sections[0].top_margin = Mm(25.4)
    doc.sections[0].bottom_margin = Mm(25.4)
    doc.save(str(index))
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    shape = prs.slides[1].shapes[0]  # slide 0 is the book-opening blank
    assert shape.top == 914400  # the document's 1" top margin, untouched
    assert shape.height == pytest.approx((297 / 25.4 - 2.0) * 914400, rel=1e-3)
    assert shape.width == pytest.approx((210 / 25.4 - 2.0) * 914400, rel=1e-3)
    # The source document's line rule lands on every deck paragraph.
    for p in shape.text_frame.paragraphs:
        assert p.line_spacing == pytest.approx(1.15)


def test_toc_column_clamps_inside_the_deck_page(tmp_path: Path) -> None:
    """A source column taller than the deck page is clamped, with a warning,
    rather than overflowing the slide."""
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(recettes / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(None, ["POULET RÔTI"])])
    doc = Document(str(index))
    doc.sections[0].page_height = Mm(400)  # ~15.75in: no Letter slide holds this
    doc.save(str(index))
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output
    assert "clamp" in result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    shape = prs.slides[1].shapes[0]
    # Clamped: top margin + column exactly fills the 11in deck page.
    assert shape.height == pytest.approx(10.0 * 914400, rel=1e-3)
