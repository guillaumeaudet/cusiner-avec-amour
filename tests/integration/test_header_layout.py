"""Integration tests for header-section blank-line separation (simple template).

The top-left header (title / provenance / note) must always show one 12pt
blank line between its sections, whatever spacing the source carries.
"""

from pathlib import Path

from docx import Document
from docx.shared import Pt as DocxPt
from pptx import Presentation
from pptx.util import Inches, Pt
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
    note.paragraph_format.line_spacing = 1.5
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
dir = "{tmp_path / ".build/book"}"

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
    assert paragraphs[2].space_before == Pt(12)
    # Inside a section, hand-typed source spacing is zeroed (title: 4pt
    # before / 30pt after) and line spacing forced to single (note: 1.5×),
    # so the header's rhythm is identical across recipes.
    assert paragraphs[0].space_before == Pt(0)
    assert paragraphs[0].space_after == Pt(0)
    assert paragraphs[1].space_before != Pt(0)
    assert paragraphs[2].line_spacing == 1.0


def test_html_header_sections_separated_by_12pt_blank_line(tmp_path: Path) -> None:
    _messy_recipe(tmp_path)
    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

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
        p for p in (tmp_path / ".build/book/pages").rglob("*.html") if p.name != "index.html"
    )
    text = page.read_text(encoding="utf-8")
    # Provenance sits in the subtitle div; the blank line is its margin-top,
    # its own margin-bottom is zeroed, so is the title's.
    assert '<div class="recipe-subtitle">' in text
    assert 'style="margin-top: 12.0pt' in text
    assert "margin-bottom: 0.0pt" in text
    intro = text.split('class="recipe-intro"')[1]
    assert "margin-top: 12.0pt" in intro
    # The note flows in the header's left column (the same single stack the
    # slide renders beside the hero image), not as a full-width section
    # below the header.
    title_block = text.split('<div class="recipe-title-block">')[1].split("</header>")[0]
    assert 'class="recipe-intro"' in title_block
    assert '<section class="recipe-intro">' not in text


def test_note_full_width_renders_note_across_the_page(tmp_path: Path) -> None:
    """With note_full_width, the note leaves the header column for a
    full-width band between the header zone and the ingredients."""
    doc = Document()
    doc.add_paragraph("Burger test", style="Title")
    doc.add_paragraph("RECETTE DE QUELQU’UN")
    doc.add_paragraph(
        "Lors de notre voyage en camping, nous sommes allés dîner avec la "
        "petite cousine de Denis. Elle nous avait fait ces délicieux burgers."
    )
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Poulet", style="List Bullet")
    doc.add_paragraph("Pains", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire.", style="List Number")
    doc_path = tmp_path / "Recettes" / "Recettes" / "Burger test.docx"
    doc_path.parent.mkdir(parents=True)
    doc.save(str(doc_path))

    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[templates.note_full_width]
"Burger test" = true

[toc]
order = ["Recettes"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slide = _recipe_slide(prs, "Burger")
    header_texts = "\n".join(p.text for p in _header_paragraphs(slide))
    assert "voyage en camping" not in header_texts

    content_w = Inches(8.5 - 0.75 - 0.75)
    note_shapes = [
        s for s in slide.shapes if s.has_text_frame and "voyage en camping" in s.text_frame.text
    ]
    assert len(note_shapes) == 1
    note_shape = note_shapes[0]
    # The band spans the whole content width, anchored right below the
    # header content (here: no image, so the title + provenance column) —
    # well above the fixed header-zone bottom (0.75 + 3.1) it used to sit at.
    assert note_shape.width == content_w
    assert note_shape.top < Inches(0.75 + 3.1)

    # The HTML preview keeps the same band: the note renders as a
    # full-width section below the header, outside the title block.
    page = next(
        p for p in (tmp_path / ".build/book/pages").rglob("*.html") if p.name != "index.html"
    )
    html_text = page.read_text(encoding="utf-8")
    assert '<section class="recipe-intro">' in html_text
    title_block = html_text.split('<div class="recipe-title-block">')[1].split("</header>")[0]
    assert 'class="recipe-intro"' not in title_block


def test_title_styled_elided_attribution_stays_provenance(tmp_path: Path) -> None:
    """An elided attribution typed in the title style ("RECETTE D'ÉDOUARD")
    must never merge into the title, even with title_spacing = "all".

    A U+2019 apostrophe in the source ("Grill Cheese Pizza.docx") used to
    dodge the attribution matcher, so the parser collected the line as a
    same-size title piece and merged it onto the title's line.
    """
    doc = Document()
    doc.add_paragraph("Grilled Cheese", style="Title")
    doc.add_paragraph("Pizza", style="Title")
    doc.add_paragraph("RECETTE D’ÉDOUARD", style="Title")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Pain", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire.", style="List Number")
    doc_path = tmp_path / "Recettes" / "Recettes" / "Grill Cheese Pizza.docx"
    doc_path.parent.mkdir(parents=True)
    doc.save(str(doc_path))

    recettes = tmp_path / "Recettes"
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"
title_spacing = "all"

[toc]
order = ["Recettes"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    slide = _recipe_slide(prs, "Grilled")
    paragraphs = _header_paragraphs(slide)
    texts = [p.text.strip() for p in paragraphs]
    # The two title pieces merge into one line (title_spacing = "all");
    # the attribution stays its own line, in provenance style.
    assert texts == ["Grilled Cheese Pizza", "RECETTE D’ÉDOUARD"]
    assert paragraphs[1].space_before == Pt(12)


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
dir = "{tmp_path / ".build/book"}"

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
    # 12pt blank line — the two title halves stay tight (zeroed spacing).
    assert paragraphs[1].space_after == Pt(0)
    assert paragraphs[1].space_before == Pt(0)
    assert paragraphs[2].space_before == Pt(12)
