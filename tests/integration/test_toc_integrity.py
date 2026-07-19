"""Integration test: TOC integrity."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def test_toc_integrity(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    toc_slide = prs.slides[0]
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
        entry_text = paragraph.text.strip()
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
