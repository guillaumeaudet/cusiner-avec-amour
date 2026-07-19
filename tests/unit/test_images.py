"""Tests for the OOXML image extractor."""

from pathlib import Path

import pytest
from docx import Document

from docbuilder.ir.images import extract_images


def test_extract_hero_image(fixtures_dir: Path) -> None:
    doc = Document(str(fixtures_dir / "hero_image_recipe.docx"))
    images = extract_images(doc, fixtures_dir / "tmp_images")
    assert len(images) == 1
    image = images[0]
    assert image.sha256
    assert image.width_emu is not None
    assert image.height_emu is not None
    assert image.local_path.exists()
    assert image.content_type is not None
    assert image.alt_text == ""


def test_extract_multi_image_emu_branches(fixtures_dir: Path) -> None:
    doc = Document(str(fixtures_dir / "multi_image_recipe.docx"))
    images = extract_images(doc, fixtures_dir / "tmp_images_multi")
    assert len(images) >= 3
    present = [img for img in images if img.width_emu is not None]
    assert len(present) >= 1


def test_extract_standard_has_no_images(fixtures_dir: Path) -> None:
    doc = Document(str(fixtures_dir / "standard_recipe.docx"))
    images = extract_images(doc, fixtures_dir / "tmp_images_none")
    assert images == []
