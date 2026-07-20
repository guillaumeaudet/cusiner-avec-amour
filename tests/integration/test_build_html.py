"""Integration test: HTML build output."""

from pathlib import Path

from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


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
    page = build_dir / "pages" / "plats-principaux" / "a.html"
    assert page.exists()
    page_text = page.read_text(encoding="utf-8")
    assert "Poulet rôti" in page_text
    assert "Sel" in page_text or "Poivre" in page_text or "Cuire" in page_text
