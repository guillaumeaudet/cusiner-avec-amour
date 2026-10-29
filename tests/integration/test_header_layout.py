"""Integration tests for header-section blank-line separation (simple template).

The top-left header (title / provenance / note) must always show one 12pt
blank line between its sections, whatever spacing the source carries.
"""

from pathlib import Path

from docx import Document
from docx.shared import Pt as DocxPt
from pptx import Presentation
from pptx.util import Pt
from typer.testing import CliRunner

from docbuilder.cli import app


def _messy_recipe(tmp_path: Path) -> Path:
    doc = Document()
    title = doc.add_paragraph("Crêpe du matin", style="Title")
    title.paragraph_format.space_before = DocxPt(4)
    title.paragraph_format.space_after = DocxPt(30)
    attribution = doc.add_paragraph("RECETTE DE FLORENCE", style="Heading 1")
    attribution.paragraph_format.space_before = DocxPt(24)
    note = doc.add_paragraph("Un déjeuner parfait pour les matins pressés.")
    note.paragraph_format.space_before = DocxPt(0)
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Farine", style="List Bullet")
    doc.add_paragraph("Œufs", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Mélanger.", style="List Number")
    path = tmp_path / "Recettes" / "Recettes" / "Crêpe du matin.docx"
    path.parent.mkdir(parents=True)
    doc.save(str(path))
    return path


def _header_paragraphs(slide) -> list:
    tf = slide.shapes[0].text_frame
    return [p for p in tf.paragraphs if p.text.strip()]


def _recipe_slide(prs, prefix: str):
    for slide in prs.slides:
        tf = slide.shapes[0].text_frame if slide.shapes and slide.shapes[0].has_text_frame else None
        if tf is not None and tf.text.strip().startswith(prefix):
            return slide
    raise AssertionError(f"no recipe slide starting with {prefix!r}")


def test_pptx_header_sections_separated_by_12pt_blank_line(tmp_path: Path) -> None:
    _messy_recipe(tmp_path)
    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / '.build/book'}"

[templates]
default = "simple"

[toc]
order = ["Recettes"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slide = _recipe_slide(prs, "Crêpe")
    paragraphs = _header_paragraphs(slide)
    texts = [p.text.strip() for p in paragraphs]
    assert texts == [
        "Crêpe du matin",
        "RECETTE DE FLORENCE",
        "Un déjeuner parfait pour les matins pressés.",
    ]
    # Title last piece: space_after forced to 0; provenance first: exactly
    # the 12pt blank line before (source said 24pt); provenance last: 0
    # after; note first: exactly 12pt before (source said 0).
    assert paragraphs[1].space_after == Pt(0)
    assert paragraphs[1].space_before == Pt(12)
    assert paragraphs[1].space_after == Pt(0)
    assert paragraphs[2].space_before == Pt(12)


def test_html_header_sections_separated_by_12pt_blank_line(tmp_path: Path) -> None:
    _messy_recipe(tmp_path)
    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / '.build/book'}"

[templates]
default = "simple"

[toc]
order = ["Recettes"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = next(
        p
        for p in (tmp_path / ".build/book/pages").rglob("*.html")
        if p.name != "index.html"
    )
    text = page.read_text(encoding="utf-8")
    # Provenance sits in the subtitle div; the blank line is its margin-top,
    # its own margin-bottom is zeroed, so is the title's.
    assert '<div class="recipe-subtitle">' in text
    assert 'style="margin-top: 12.0pt' in text
    assert "margin-bottom: 0.0pt" in text
    intro = text.split('class="recipe-intro"')[1]
    assert "margin-top: 12.0pt" in intro


def test_split_title_keeps_blank_line_before_subtitle(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Fèves au", style="Title")
    doc.add_paragraph("lard et aux œufs", style="Title")
    doc.add_paragraph("RECETTE DE FLORENCE")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Fèves", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire.", style="List Number")
    doc_path = tmp_path / "Recettes" / "Recettes" / "Fèves au lard.docx"
    doc_path.parent.mkdir(parents=True)
    doc.save(str(doc_path))

    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / '.build/book'}"

[templates]
default = "simple"

[toc]
order = ["Recettes"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slide = _recipe_slide(prs, "Fèves")
    paragraphs = _header_paragraphs(slide)
    assert [p.text.strip() for p in paragraphs] == [
        "Fèves au",
        "lard et aux œufs",
        "RECETTE DE FLORENCE",
    ]
    # Both title pieces cap at 0 after; only the provenance line gets the
    # 12pt blank line — the two title halves stay tight (source spacing).
    assert paragraphs[1].space_after == Pt(0)
    assert paragraphs[1].space_after == Pt(0)
    assert paragraphs[2].space_before == Pt(12)
