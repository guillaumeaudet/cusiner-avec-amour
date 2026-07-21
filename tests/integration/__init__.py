"""Integration test helpers."""

import base64
from pathlib import Path

from docx import Document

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
) -> None:
    doc = Document()
    doc.add_paragraph(title)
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
