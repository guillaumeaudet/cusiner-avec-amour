"""Integration test helpers."""

import base64
from pathlib import Path

from docx import Document
from docx.shared import Pt as DocxPt
from docx.shared import RGBColor as DocxRGB

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def make_corpus(root: Path) -> Path:
    """Create a minimal synthetic corpus under ``root/Recettes/``."""
    recettes = root / "Recettes"
    plats = recettes / "Plats principaux"
    desserts = recettes / "Desserts"
    plats.mkdir(parents=True)
    desserts.mkdir(parents=True)

    # Two recipes per section.
    _write_docx(plats / "a.docx", "Poulet rôti", ["Sel", "Poivre"], ["Cuire"], image=True)
    _write_docx(plats / "b.docx", "Boeuf", [], ["Griller"], image=False)
    _write_docx(desserts / "c.docx", "Mousse", ["Chocolat"], ["Battre"], image=False)
    _write_docx(desserts / "d.docx", "Tarte", [], ["Cuire"], image=False)

    return recettes


def _write_docx(
    path: Path,
    title: str,
    ingredients: list[str],
    steps: list[str],
    image: bool = False,
    subtitle: str | None = None,
    title_color: str | None = None,
    title_size_pt: float | None = None,
) -> None:
    doc = Document()
    p = doc.add_paragraph(title)
    if title_color and p.runs:
        p.runs[0].font.color.rgb = DocxRGB.from_string(title_color.lstrip("#"))
    if title_size_pt and p.runs:
        p.runs[0].font.size = DocxPt(int(title_size_pt))
    if subtitle:
        doc.add_paragraph(subtitle)
    if ingredients:
        doc.add_paragraph("Ingrédients")
        for item in ingredients:
            doc.add_paragraph(item, style="List Bullet")
    if steps:
        doc.add_paragraph("Préparation")
        for item in steps:
            doc.add_paragraph(item, style="List Number")
    if image:
        png_path = path.parent / "shared_image.png"
        png_path.write_bytes(PNG_BYTES)
        doc.add_picture(str(png_path))
    doc.save(str(path))


def make_config_file(tmp_path: Path) -> Path:
    """Write a minimal docbuilder.toml into ``tmp_path``."""
    config = f"""
[source]
root = "{tmp_path / "Recettes"}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "image-top"
"""
    path = tmp_path / "docbuilder.toml"
    path.write_text(config, encoding="utf-8")
    return path


def write_index_docx(path: Path, sections: list[tuple[str | None, list[str]]]) -> None:
    """Write a docx that mimics the INDEX RECETTES layout.

    ``sections`` holds ``(section_name_or_None, entries)``: a section name
    becomes a 16pt heading paragraph, an entry a 12pt bold paragraph, and a
    32pt "INDEX DES RECETTES" title is written first (it must be ignored by
    the parser).
    """
    doc = Document()
    title = doc.add_paragraph("       INDEX DES RECETTES")
    title.runs[0].font.size = DocxPt(32)
    for section_name, entries in sections:
        if section_name is None:
            for entry in entries:
                p = doc.add_paragraph(f"       {entry}")
                p.runs[0].bold = True
                p.runs[0].font.size = DocxPt(12)
        else:
            p = doc.add_paragraph(f"                    {section_name}")
            p.runs[0].font.size = DocxPt(16)
            for i, entry in enumerate(entries, start=1):
                numbered = f"       {i}. {entry}"
                p = doc.add_paragraph(numbered)
                p.runs[0].bold = True
                p.runs[0].font.size = DocxPt(12)
            # Two blank paragraphs between sections, as in the real index.
            doc.add_paragraph("")
            doc.add_paragraph("")
    doc.save(str(path))
