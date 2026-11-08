"""Generate golden .docx fixtures for the test suite."""

import base64
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

try:
    from docx.shared import Inches
except ImportError:
    Inches = None

FIXTURES_DIR = Path(__file__).parent

# Minimal valid 1x1 transparent PNG.
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _ensure_style(document, name: str) -> None:
    """Ensure a paragraph style exists; create it if missing."""
    from docx.enum.style import WD_STYLE_TYPE

    try:
        document.styles[name]
    except KeyError:
        document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)


def _write_png(path: Path) -> Path:
    path.write_bytes(PNG_BYTES)
    return path


def build_pure_text() -> None:
    doc = Document()
    doc.add_paragraph("This is the first paragraph of plain text.")
    doc.add_paragraph("Here is the second paragraph.")
    doc.add_paragraph("And finally the third paragraph.")
    doc.save(str(FIXTURES_DIR / "pure_text.docx"))


def build_standard_recipe() -> None:
    doc = Document()
    title = doc.add_paragraph("Tarte aux pommes")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    ing = doc.add_paragraph("Ingrédients")
    ing.runs[0].bold = True
    doc.add_paragraph("Pâte brisée", style="List Bullet")
    doc.add_paragraph("Pommes", style="List Bullet")
    doc.add_paragraph("Sucre", style="List Bullet")

    prep = doc.add_paragraph("Préparation")
    prep.runs[0].bold = True
    doc.add_paragraph("Étaler la pâte.", style="List Number")
    doc.add_paragraph("Disposer les pommes.", style="List Number")
    doc.add_paragraph("Cuire 30 minutes.", style="List Number")

    doc.add_paragraph("Servir tiède.")
    doc.save(str(FIXTURES_DIR / "standard_recipe.docx"))


def build_hero_image_recipe() -> None:
    doc = Document()
    doc.add_paragraph("Soupe à l'oignon")
    png = _write_png(FIXTURES_DIR / "hero_image.png")
    doc.add_picture(str(png), width=Inches(4.0) if Inches else None)
    doc.add_paragraph("Une soupe réconfortante avec du fromage gratiné.")
    doc.save(str(FIXTURES_DIR / "hero_image_recipe.docx"))


def build_multi_image_recipe() -> None:
    doc = Document()
    doc.add_paragraph("Salade composée")
    png = _write_png(FIXTURES_DIR / "multi_image.png")
    # First image with explicit size
    doc.add_picture(str(png), width=Inches(2.0) if Inches else None)
    doc.add_paragraph("Des tomates fraîches.")
    # Second image without explicit size (defaults to original)
    doc.add_picture(str(png))
    doc.add_paragraph("Du concombre croquant.")
    # Third image with explicit size
    doc.add_picture(str(png), width=Inches(1.5) if Inches else None)
    doc.save(str(FIXTURES_DIR / "multi_image_recipe.docx"))


def build_french_headings() -> None:
    doc = Document()
    _ensure_style(doc, "Titre")
    _ensure_style(doc, "Titre 1")
    title = doc.add_paragraph("Tarte au citron")
    title.style = doc.styles["Titre"]
    h1 = doc.add_paragraph("Ingrédients")
    h1.style = doc.styles["Titre 1"]
    doc.add_paragraph("Citron, sucre, beurre, œufs")
    doc.save(str(FIXTURES_DIR / "french_headings.docx"))


def build_long_recipe() -> None:
    doc = Document()
    doc.add_paragraph("Recette longue")
    for i in range(1, 201):
        doc.add_paragraph(f"Paragraph {i}: lorem ipsum dolor sit amet.")
    doc.save(str(FIXTURES_DIR / "long_recipe.docx"))


def build_table_recipe() -> None:
    doc = Document()
    doc.add_paragraph("Tableau de garnitures")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Légume"
    table.cell(0, 1).text = "Quantité"
    table.cell(1, 0).text = "Carotte"
    table.cell(1, 1).text = "200g"
    doc.add_paragraph("Bon appétit.")
    doc.save(str(FIXTURES_DIR / "table_recipe.docx"))


def build_shared_image_a() -> None:
    doc = Document()
    doc.add_paragraph("Image partagée A")
    png = _write_png(FIXTURES_DIR / "shared_image.png")
    doc.add_picture(str(png), width=Inches(2.0) if Inches else None)
    doc.save(str(FIXTURES_DIR / "shared_image_a.docx"))


def build_shared_image_b() -> None:
    doc = Document()
    doc.add_paragraph("Image partagée B")
    png = _write_png(FIXTURES_DIR / "shared_image.png")
    doc.add_picture(str(png), width=Inches(2.0) if Inches else None)
    doc.save(str(FIXTURES_DIR / "shared_image_b.docx"))


def _add_numbered_paragraph(doc: Document, text: str, num_id: int) -> None:
    """Add a plain paragraph carrying a direct ``w:numPr`` (numId only)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    p = doc.add_paragraph(text)
    pPr = p._p.get_or_add_pPr()
    numPr = OxmlElement("w:numPr")
    numId = OxmlElement("w:numId")
    numId.set(qn("w:val"), str(num_id))
    numPr.append(numId)
    pPr.append(numPr)


def build_multi_preparation_recipe() -> None:
    """A recipe whose preparation is three numbered sub-lists (salade-like).

    Each preparation sub-section ("Les noix", "La vinaigrette", "Le
    montage") owns its decimal list (distinct numId, distinct abstractNum
    in the default numbering part): the step numbering must restart at 1
    in every sub-section instead of running 1..N across the recipe.
    """
    doc = Document()
    doc.add_paragraph("Salade composée du jardin")
    ing = doc.add_paragraph("Ingrédients")
    ing.runs[0].bold = True
    doc.add_paragraph("Une pomme", style="List Bullet")
    doc.add_paragraph("Salade verte", style="List Bullet")
    prep = doc.add_paragraph("Préparation")
    prep.runs[0].bold = True
    for heading, items, first_num in (
        ("Les noix", ["Tapisser la plaque.", "Porter à ébullition.", "Verser et étaler."], 2),
        ("La vinaigrette", ["Mélanger tous les ingrédients."], 3),
        ("Le montage", ["Laver et essorer la salade.", "Parsemer de noix."], 4),
    ):
        doc.add_paragraph(heading)
        for item in items:
            _add_numbered_paragraph(doc, item, first_num)
    doc.save(str(FIXTURES_DIR / "multi_preparation_recipe.docx"))


def main() -> int:
    build_pure_text()
    build_standard_recipe()
    build_hero_image_recipe()
    build_multi_image_recipe()
    build_french_headings()
    build_long_recipe()
    build_table_recipe()
    build_shared_image_a()
    build_shared_image_b()
    build_multi_preparation_recipe()
    print("Fixtures generated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
