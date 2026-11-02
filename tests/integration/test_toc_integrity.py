"""Integration test: TOC integrity."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file, make_corpus


def test_toc_integrity(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    toc_slide = prs.slides[1]  # slide 0 is the book-opening blank
    toc_tf = toc_slide.shapes[0].text_frame

    # Build map of target slide titles.
    slide_titles: dict[int, str] = {}
    for idx, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            text = shape.text_frame.text.strip()
            if text:
                slide_titles[idx] = text
                break

    for paragraph in toc_tf.paragraphs:
        if not paragraph.runs:
            continue
        # runs[0] is the visible title; runs[1] is the dot-leader page number.
        entry_text = paragraph.runs[0].text.strip()
        if not entry_text:
            continue
        for run in paragraph.runs:
            hlink = run.hyperlink
            if hlink._hlinkClick is None:
                continue
            rId = hlink._hlinkClick.rId
            target_part = toc_slide.part.related_part(rId)
            target_slide = target_part.slide
            target_slide_idx = next(i for i, s in enumerate(prs.slides) if s == target_slide)
            target_title = slide_titles.get(target_slide_idx, "")
            assert target_title == entry_text or entry_text in target_title
            break


def test_toc_page_numbers_match_slide_positions(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slides = list(prs.slides)
    toc_slide = slides[1]  # slide 0 is the book-opening blank
    toc_tf = toc_slide.shapes[0].text_frame

    for paragraph in toc_tf.paragraphs:
        if not paragraph.runs:
            continue
        number_run = paragraph.runs[-1]
        # The page-number run is a tab then the slide index; the "Table des
        # matières" heading paragraph is skipped (no tab run).
        if "\t" not in number_run.text:
            continue
        page = int(number_run.text.split("\t")[1])
        target_title = " ".join(paragraph.runs[0].text.split())
        # Printed page = 0-based slide index (the opener blank is page 0).
        visible_title = slides[page].shapes[0].text_frame.text.strip()
        assert target_title in visible_title
        # Dot-leader tab stop: right-aligned at the TOC box width.
        from pptx.oxml.ns import qn

        pPr = paragraph._p.get_or_add_pPr()
        tab = pPr.find(qn("a:tabLst")).find(qn("a:tab"))
        assert tab is not None
        assert tab.get("leader") == "dot"
        assert tab.get("algn") == "r"


def test_every_slide_has_page_number_footer(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    for page, slide in enumerate(prs.slides, start=0):
        if len(slide.shapes) == 0:
            # Intentional blank verso (after a section divider): no footer,
            # but the page still counts in the numbering.
            continue
        footers = [
            shape
            for shape in slide.shapes
            if shape.has_text_frame and shape.text_frame.text.strip() == str(page)
        ]
        assert footers, f"Slide {page} has no page-number footer"
        footer = footers[0]
        # Bottom-center of the 8.5 x 11 page.
        assert abs(footer.left + footer.width / 2 - 4.25 * 914400) < 914400 * 0.01
        assert footer.top > 9.5 * 914400
        run = footer.text_frame.paragraphs[0].runs[0]
        assert run.font.size.pt == 10


def test_section_dividers_open_on_right_pages(tmp_path: Path) -> None:
    """Sections open on an odd (right-hand) page, padded with a blank if needed.

    Printed page numbers are the 0-based slide index, so odd page numbers
    sit on odd 0-based indices. The default corpus has two recipes per
    section: the slides so far (blank + TOC) would land the first divider
    on an even page, forcing a padding blank in front of it; the second
    divider opens on a right page without padding. A third recipe in the
    first section ends on an odd page too, forcing a second padding blank
    in front of the second divider.
    """
    recettes = make_corpus(tmp_path)
    plats = recettes / "Plats principaux"
    _write_docx(plats / "e.docx", "Rôti de porc", ["Sel"], ["Cuire"])
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    for page, slide in enumerate(prs.slides, start=0):
        shapes = [s for s in slide.shapes if s.has_text_frame]
        if shapes and shapes[0].text_frame.text.strip() in ("Plats principaux", "Desserts"):
            assert page % 2 == 1, f"Divider on page {page} would be a left-hand page"


def test_blank_page_follows_every_section_divider(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slides = list(prs.slides)
    blanks = [i for i, s in enumerate(slides) if len(s.shapes) == 0]
    # The opening blank (slide 0, nothing follows it) plus exactly one
    # verso after each divider; any other blanks are parity pads sitting
    # in front of a divider (which itself lands right after them), so
    # they're counted out here.
    section_names = {
        p.runs[0].text.strip()
        for p in slides[1].shapes[0].text_frame.paragraphs
        if p.level == 0
        and p.runs
        and p.runs[0].text.strip()
        and not p.runs[0].text.strip().startswith("Table des matières")
    }
    assert blanks[0] == 0
    blanks = [i for i in blanks if i > 0]
    versos = [i for i in blanks if slides[i - 1].shapes[0].text_frame.text.strip() in section_names]
    pads = [i for i in blanks if i not in versos]
    assert len(versos) == len(section_names)
    for i in versos:
        assert i > 0
        prev_text = slides[i - 1].shapes[0].text_frame.text.strip()
        assert prev_text in section_names, f"Blank slide {i} follows {prev_text!r}"
        assert i + 1 < len(slides), f"Blank slide {i} is the last slide"
    for i in pads:
        # A pad is followed by the divider it aligns onto an odd page.
        assert slides[i + 1].shapes[0].text_frame.text.strip() in section_names
