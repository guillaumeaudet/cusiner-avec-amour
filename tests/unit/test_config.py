"""Tests for configuration loading and validation."""

import unicodedata
from pathlib import Path

import pytest

from docbuilder.config import ConfigError, load_docbuilder_toml


def test_default_config_from_docbuilder_toml(tmp_path: Path) -> None:
    """The shipped docbuilder.toml parses with expected defaults."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.source.root == Path("data/Recettes")
    assert config.output.dir == Path(".build/book")
    assert config.output.page_width_in == 6
    assert config.output.page_height_in == 9
    assert config.templates.default == "image-top"
    assert config.templates.folders["Plats principaux"] == "image-top"
    assert config.templates.folders["Desserts"] == "two-column"
    assert config.templates.folders["Entrées"] == "image-left"
    assert config.toc.order[0] == "Plats principaux"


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
