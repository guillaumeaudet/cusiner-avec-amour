"""Tests for image deduplication by SHA-256."""

from pathlib import Path

from docx import Document

from docbuilder.ir.images import extract_images


def test_shared_image_dedup(fixtures_dir: Path) -> None:
    tmp_dir = fixtures_dir / "tmp_images_dedup"
    doc_a = Document(str(fixtures_dir / "shared_image_a.docx"))
    doc_b = Document(str(fixtures_dir / "shared_image_b.docx"))

    images_a = extract_images(doc_a, tmp_dir)
    images_b = extract_images(doc_b, tmp_dir)

    assert len(images_a) == 1
    assert len(images_b) == 1
    assert images_a[0].sha256 == images_b[0].sha256
    assert images_a[0].local_path == images_b[0].local_path
    assert images_a[0].local_path.exists()
    # Only one file should exist on disk.
    files = [p for p in tmp_dir.iterdir() if p.is_file()]
    assert len(files) == 1
