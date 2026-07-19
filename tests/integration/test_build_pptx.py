"""Integration test: PPTX build output."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def test_build_pptx(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    assert pptx.exists()
    assert pptx.stat().st_size > 0

    prs = Presentation(str(pptx))
    # 1 TOC + 2 sections + 4 recipes = 7 slides
    assert len(prs.slides) == 7

    # TOC slide should have internal links to non-None slides.
    toc_slide = prs.slides[0]
    toc_tf = toc_slide.shapes[0].text_frame
    linked = 0
    for paragraph in toc_tf.paragraphs:
        for run in paragraph.runs:
            hlink = run.hyperlink
            if hlink._hlinkClick is not None:
                linked += 1
                break
    assert linked >= 4
