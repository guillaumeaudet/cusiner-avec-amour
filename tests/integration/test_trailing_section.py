"""Integration test: unrecognized trailing sections survive the build.

"Bagatelle" (Blanc-manger et Bagatelle), "Astuces" (Crêpe à l'ancienne)
and "Version Oncle Jacques" (Galettes Sarrasin) are Heading-styled
sections after the Préparation section whose titles match no section
synonym. The parser routes prose ones into the notes bucket and
list-bearing ones into the ingredients bucket; the simple template keeps
them after the steps section, in source order and formatting.
"""

from pathlib import Path

from docx import Document
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_corpus


def _write_trailing_recipe(path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Blanc-manger", style="Title")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("2 tasses de lait", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire au bain-marie.", style="List Number")
    doc.add_paragraph("Bagatelle", style="Heading 1")
    doc.add_paragraph("On coupe le restant de gâteau en cubes.")
    doc.save(str(path))


def _write_variant_recipe(path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Galettes au sarrasin", style="Title")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("1 tasse de farine de sarrasin", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Mélanger.", style="List Number")
    doc.add_paragraph("Version Oncle Jacques", style="Heading 1")
    doc.add_paragraph("½ tasse de farine blanche", style="List Bullet")
    doc.add_paragraph("2 oeufs", style="List Bullet")
    doc.save(str(path))


def test_trailing_sections_rendered(tmp_path: Path) -> None:
    recettes = make_corpus(tmp_path)
    _write_trailing_recipe(recettes / "Desserts" / "e.docx")
    _write_variant_recipe(recettes / "Desserts" / "f.docx")
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    bagatelle = (tmp_path / ".build/book/pages/desserts" / "e.html").read_text(encoding="utf-8")
    # The prose trailing section renders after the steps, heading first.
    assert bagatelle.index("Cuire au bain-marie.") < bagatelle.index("Bagatelle")
    assert "On coupe le restant de gâteau en cubes." in bagatelle
    assert 'class="recipe-notes"' in bagatelle

    variant = (tmp_path / ".build/book/pages/desserts" / "f.html").read_text(encoding="utf-8")
    # The list-bearing trailing section renders as a second ingredient
    # group: its own heading row above its own two-column list box.
    assert variant.index("Mélanger.") < variant.index("Version Oncle Jacques")
    assert "½ tasse de farine blanche" in variant
    assert variant.count('class="recipe-ingredients"') == 2
