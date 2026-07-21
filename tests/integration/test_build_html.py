"""Integration test: HTML build output."""

from pathlib import Path

from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file, make_corpus


def test_build_html(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    index = build_dir / "index.html"
    assert index.exists()
    text = index.read_text(encoding="utf-8")
    assert "Poulet rôti" in text
    assert "a.html" in text
    assert "b.html" in text
    assert "Mousse" in text
    assert "c.html" in text
    assert (build_dir / "book.css").exists()
    css_text = (build_dir / "book.css").read_text(encoding="utf-8")
    assert ".recipe-title" in css_text
    assert ".recipe-section-heading" in css_text
    assert ".recipe-body" in css_text
    assert ".recipe-ingredients" in css_text
    assert ".recipe-steps" in css_text
    assert ".recipe-notes" in css_text
    page = build_dir / "pages" / "plats-principaux" / "a.html"
    assert page.exists()
    page_text = page.read_text(encoding="utf-8")
    assert "Poulet rôti" in page_text
    assert "Sel" in page_text or "Poivre" in page_text or "Cuire" in page_text
    # Pages are two levels deep; static assets and images must be referenced
    # with ../../ so they resolve when the HTML is opened via file://.
    assert 'href="../../book.css"' in page_text
    assert 'href="../../index.html"' in page_text
    assert 'src="../../images/' in page_text


def test_generated_book_css_uses_config_colors(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(section / "sample.docx", "Tarte", ["Pâte"], ["Cuire"], image=False)

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / '.build/book'}"

[templates]
default = "simple"

[styles.title]
color = "#123456"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    css = (tmp_path / ".build/book/book.css").read_text(encoding="utf-8")
    assert "#123456" in css
    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-title"' in text


def test_simple_template_layout(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(
        section / "sample.docx",
        "Tarte",
        ["Pâte", "Pommes"],
        ["Cuire"],
        image=True,
        subtitle="RECETTE DE CAROLE",
    )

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
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-simple"' in text
    assert 'class="recipe-title"' in text
    assert "Tarte" in text
    assert 'class="recipe-subtitle"' in text
    assert "RECETTE DE CAROLE" in text
    assert "RECETTE DE FLORENCE" not in text
    assert 'class="hero-image"' in text
    assert 'src="../../images/' in text
    assert 'class="recipe-section-heading"' in text
    assert "Ingrédients" in text
    assert "Préparation" in text
    assert 'class="recipe-ingredients"' in text
    assert 'class="recipe-steps"' in text
    # The source subtitle should be rendered only once (as the subtitle), not in the intro.
    assert text.count("RECETTE DE CAROLE") == 1


def test_simple_template_layout_no_subtitle(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(section / "sample.docx", "Tarte", ["Pâte", "Pommes"], ["Cuire"], image=False)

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
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-simple"' in text
    assert 'class="recipe-title"' in text
    assert "Tarte" in text
    assert 'class="recipe-subtitle"' not in text
    assert "RECETTE DE FLORENCE" not in text
    assert 'class="recipe-section-heading"' in text
    assert "Ingrédients" in text
    assert "Préparation" in text
