"""Integration test: recipes with several numbered preparation sections.

A salade-shaped recipe splits its preparation into sub-sections ("Les
noix", "La vinaigrette", "Le montage"), each carrying its own numbered
list in the source .docx. The steps must restart at 1 in every
sub-section — in both the HTML preview and the PPTX slide — instead of
running 1..N across the whole recipe.
"""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_corpus

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "multi_preparation_recipe.docx"


def _build(tmp_path: Path) -> tuple[Path, Path]:
    """Build the fixture recipe with the simple template; return (book, page)."""
    corpus = make_corpus(tmp_path)
    section = corpus / "Entrées"
    section.mkdir(parents=True, exist_ok=True)
    (section / "salade-jardin.docx").write_bytes(_FIXTURE.read_bytes())

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{corpus}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    book = tmp_path / ".build/book"
    pages = list((book / "pages").glob("**/salade-jardin.html"))
    assert len(pages) == 1, f"recipe page not found: {pages}"
    return book, pages[0]


def test_html_restarts_numbering_per_preparation_section(tmp_path: Path) -> None:
    """Each sub-list renders its own <ol>, none of them offset by a start."""
    _, page = _build(tmp_path)
    text = page.read_text(encoding="utf-8")
    # Three preparation sub-lists: three <ol> elements, all starting at 1.
    assert text.count("<ol>") == 3
    assert 'start="' not in text


def test_pptx_restarts_numbering_per_preparation_section(tmp_path: Path) -> None:
    """The slide numbers steps 1..3 / 1 / 1..2, mirroring the source lists."""
    book, _ = _build(tmp_path)
    prs = Presentation(str(book / "book.pptx"))

    step_shapes = [
        shape
        for slide in prs.slides
        for shape in slide.shapes
        if shape.has_text_frame
        and any(p.text.endswith("Tapisser la plaque.") for p in shape.text_frame.paragraphs)
    ]
    assert len(step_shapes) == 1
    paragraphs = [p.text for p in step_shapes[0].text_frame.paragraphs if p.text]
    ordered_prefixes = [
        text[:2] for text in paragraphs if len(text) > 2 and text[1] == "." and text[0].isdigit()
    ]
    assert ordered_prefixes == ["1.", "2.", "3.", "1.", "1.", "2."]
