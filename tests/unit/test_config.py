"""Tests for configuration loading and validation."""

import unicodedata
from pathlib import Path

import pytest

from docbuilder.config import ConfigError, StyleToken, TextColorOverride, load_docbuilder_toml


def test_default_config_from_docbuilder_toml(tmp_path: Path) -> None:
    """The shipped docbuilder.toml parses with expected defaults."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.source.root == Path("data/Recettes")
    assert config.output.dir == Path(".build/book")
    assert config.output.page_width_in == 8.5
    assert config.output.page_height_in == 11
    assert config.templates.default == "simple"
    assert config.templates.folders == {}
    assert config.toc.order[0] == "Entrées"


def test_missing_source_table_raises() -> None:
    """A TOML without [source] must raise a clear ConfigError."""
    config_text = "[output]\ndir = '.build/book'\n"
    path = Path("missing_source.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError) as exc_info:
            load_docbuilder_toml(path)
        assert (
            "source" in exc_info.value.message.lower()
            or "validation" in exc_info.value.message.lower()
        )
    finally:
        path.unlink(missing_ok=True)


def test_nfc_normalization_of_folder_keys() -> None:
    """NFD-encoded TOML folder keys are normalized to NFC internally."""
    # TOML does not allow non-ASCII bare keys, so we build the file with quoted keys.
    nfd_key = unicodedata.normalize("NFD", "Déjeuners et collations")
    nfc_key = unicodedata.normalize("NFC", "Déjeuners et collations")
    assert nfd_key != nfc_key

    config_text = f"""
[source]
root = "data/Recettes"

[templates.folders]
"{nfd_key}" = "image-top"
"""
    path = Path("nfd_config.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert nfc_key in config.templates.folders
        assert config.templates.folders[nfc_key] == "image-top"
    finally:
        path.unlink(missing_ok=True)


def test_invalid_toml_raises() -> None:
    """Malformed TOML surfaces as ConfigError."""
    path = Path("bad.toml")
    path.write_text('[source\nroot = "data"', encoding="utf-8")
    try:
        with pytest.raises(ConfigError) as exc_info:
            load_docbuilder_toml(path)
        assert "toml" in exc_info.value.message.lower()
    finally:
        path.unlink(missing_ok=True)


def test_missing_file_raises() -> None:
    """A missing config file raises ConfigError."""
    with pytest.raises(ConfigError) as exc_info:
        load_docbuilder_toml(Path("does_not_exist.toml"))
    assert "not found" in exc_info.value.message.lower()


def test_style_and_template_override_tables_parse(tmp_path: Path) -> None:
    """Phase 2 style tables and template overrides load into typed models."""
    config_text = """
[source]
root = "data/Recettes"

[styles.title]
font_family = "Georgia"
size_pt = 28
color = "#F75D5D"

[styles.section_heading]
bold = true

[template_overrides.simple.title]
bold = true
"""
    path = tmp_path / "styled_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)

    assert config.styles.title.font_family == "Georgia"
    assert config.styles.title.size_pt == 28.0
    assert config.styles.title.color == "#F75D5D"
    assert config.styles.section_heading.bold is True
    assert config.template_overrides["simple"]["title"] == StyleToken(bold=True)


def test_text_color_overrides_round_trip(tmp_path: Path) -> None:
    """[[text_color_overrides]] entries in TOML parse into TextColorOverride objects."""
    config_text = """
[source]
root = "data/Recettes"

[[text_color_overrides]]
pattern = "suzanne"
color = "#3A7CA5"

[[text_color_overrides]]
pattern = "carole"
color = "#FF0000"
"""
    path = tmp_path / "color_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)

    assert len(config.text_color_overrides) == 2
    assert config.text_color_overrides[0].pattern == "suzanne"
    assert config.text_color_overrides[0].color == "#3A7CA5"
    assert config.text_color_overrides[1].pattern == "carole"
    assert config.text_color_overrides[1].color == "#FF0000"


def test_text_color_overrides_defaults_empty(tmp_path: Path) -> None:
    """Config without [[text_color_overrides]] has an empty list by default."""
    config_text = """
[source]
root = "data/Recettes"
"""
    path = tmp_path / "no_overrides.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.text_color_overrides == []
