"""Tests for the live `docbuilder validate` command."""

from pathlib import Path

from typer.testing import CliRunner

from docbuilder.cli import app


def test_validate_standard_recipe() -> None:
    result = CliRunner().invoke(app, ["validate", "tests/fixtures/standard_recipe.docx"])
    assert result.exit_code == 0, result.output
    assert '"recipe_id"' in result.output
    assert "standard_recipe" in result.output


def test_validate_pure_text_title() -> None:
    result = CliRunner().invoke(app, ["validate", "tests/fixtures/pure_text.docx"])
    assert result.exit_code == 0, result.output
    assert '"title"' in result.output


def test_validate_nonexistent_path() -> None:
    result = CliRunner().invoke(app, ["validate", "nonexistent.docx"])
    assert result.exit_code != 0


def test_validate_corrupt_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.docx"
    bad.write_text("not a docx", encoding="utf-8")
    result = CliRunner().invoke(app, ["validate", str(bad)])
    assert result.exit_code == 1


def test_validate_verbose_flag_accepted() -> None:
    result = CliRunner().invoke(
        app, ["validate", "tests/fixtures/standard_recipe.docx", "--verbose"]
    )
    assert result.exit_code == 0, result.output
