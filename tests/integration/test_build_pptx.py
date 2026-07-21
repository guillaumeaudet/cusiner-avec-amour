"""Integration test: PPTX build output."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def _make_config_with_styles(tmp_path: Path, template: str, extra_toml: str) -> Path:
    """Write a docbuilder.toml that uses ``template`` and appends style config."""
    config = f"""
[source]
root = "{tmp_path / "Recettes"}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "{template}"

{extra_toml}
"""
    path = tmp_path / "docbuilder.toml"
    path.write_text(config, encoding="utf-8")
    return path


def _find_title_run(prs: Presentation, title: str):
    """Return the first run whose text contains ``title`` in a recipe slide.

    Skips the TOC slide and section-divider slides at the start of the deck.
    """
    for slide in list(prs.slides)[2:]:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if title in run.text:
                        return run
    raise AssertionError(f"Title run for {title!r} not found")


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


def test_build_pptx_global_title_color(tmp_path: Path) -> None:
    """Configured global title color appears in the generated PPTX."""
    make_corpus(tmp_path)
    config = _make_config_with_styles(
        tmp_path,
        "simple",
        '[styles.title]\ncolor = "#123456"',
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    prs = Presentation(str(pptx))
    run = _find_title_run(prs, "Poulet rôti")
    assert run.font.color.rgb == RGBColor.from_string("123456")


def test_build_pptx_per_template_bold_override(tmp_path: Path) -> None:
    """Per-template bold override is respected in the generated PPTX."""
    make_corpus(tmp_path)
    config = _make_config_with_styles(
        tmp_path,
        "image-top",
        '[template_overrides.image-top.title]\nbold = true',
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    prs = Presentation(str(pptx))
    run = _find_title_run(prs, "Poulet rôti")
    assert run.font.bold is True
