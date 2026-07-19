"""Integration test: clean command."""

from pathlib import Path

from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def test_clean_keep_images(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    runner = CliRunner()

    runner.invoke(app, ["build", "--config", str(config)])
    build_dir = tmp_path / ".build/book"
    assert build_dir.exists()

    runner.invoke(app, ["clean", "--config", str(config), "--keep-images"])
    assert build_dir.exists()
    assert (build_dir / "images").exists()
    assert not (build_dir / "index.html").exists()

    runner.invoke(app, ["clean", "--config", str(config)])
    assert not build_dir.exists()

    # Idempotent.
    result = runner.invoke(app, ["clean"])
    assert result.exit_code == 0
