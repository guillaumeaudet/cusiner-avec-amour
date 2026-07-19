"""Integration test: idempotent structural identity."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def _slide_titles(prs):
    titles = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                titles.append(shape.text_frame.text.strip())
                break
        else:
            titles.append("")
    return titles


def test_idempotency_structural_identity(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    runner = CliRunner()

    runner.invoke(app, ["build", "--config", str(config)])
    first = Presentation(str(tmp_path / ".build/book" / "book.pptx"))

    runner.invoke(app, ["build", "--config", str(config)])
    second = Presentation(str(tmp_path / ".build/book" / "book.pptx"))

    assert len(first.slides) == len(second.slides)
    assert _slide_titles(first) == _slide_titles(second)

    def image_hashes(prs):
        hashes = set()
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE
                    hashes.add(shape.image.sha1)
        return hashes

    assert image_hashes(first) == image_hashes(second)
