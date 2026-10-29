"""Tests for the OOXML image extractor."""

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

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
    assert image.crop_left == 0.0
    assert image.rotation_deg == 0.0
    assert not image.flip_h
    assert not image.is_cropped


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


def _with_edits(
    source: Path,
    dest: Path,
    crops: dict[str, str] | None = None,
    rot: str | None = None,
    flips: dict[str, str] | None = None,
) -> None:
    """Save a copy of a fixture docx with Word-style image edits injected."""
    doc = Document(str(source))
    for blip_fill in doc.element.body.iter(qn("pic:blipFill")):
        if crops:
            # Schema order: a:blip, then a:srcRect, then the fill mode.
            src_rect = blip_fill.makeelement(qn("a:srcRect"), crops)
            blip = blip_fill.find(qn("a:blip"))
            if blip is not None:
                blip.addnext(src_rect)
    for xfrm in doc.element.body.iter(qn("a:xfrm")):
        if rot:
            xfrm.set("rot", rot)
        if flips:
            for k, v in flips.items():
                xfrm.set(k, v)
    doc.save(str(dest))


def test_extract_negative_crop_is_allowed(fixtures_dir: Path, tmp_path: Path) -> None:
    """Word writes negative srcRect values when the frame extends past the source edge."""
    source = fixtures_dir / "hero_image_recipe.docx"
    dest = tmp_path / "negative_crop.docx"
    _with_edits(source, dest, crops={"l": "-9230", "r": "-9230"})
    image = extract_images(Document(str(dest)), tmp_path / "images")[0]
    assert image.crop_left == -0.0923
    assert image.crop_right == -0.0923
    assert image.is_cropped


def test_extract_cropped_scaled_image(fixtures_dir: Path, tmp_path: Path) -> None:
    source = fixtures_dir / "hero_image_recipe.docx"
    dest = tmp_path / "cropped_image.docx"
    # Word srcRect units: 1/1000th of a percent; 25000 = 25% cropped away.
    _with_edits(
        source,
        dest,
        crops={"l": "25000", "t": "10000", "r": "0", "b": "5000"},
        rot="5400000",
        flips={"flipH": "1"},
    )
    images = extract_images(Document(str(dest)), tmp_path / "images")
    assert len(images) == 1
    image = images[0]
    assert image.is_cropped
    assert image.crop_left == 0.25
    assert image.crop_top == 0.1
    assert image.crop_right == 0.0
    assert image.crop_bottom == 0.05
    assert image.rotation_deg == 90.0
    assert image.flip_h
