"""Tests for configuration loading and validation."""

import unicodedata
from pathlib import Path

import pytest

from docbuilder.config import (
    ConfigError,
    StyleToken,
    load_docbuilder_toml,
    resolve_cover_image,
)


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


def test_title_spacing_shipped_enabled_for_all() -> None:
    """The shipped build enables title spacing normalization for all recipes."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.templates.title_spacing == "all"


def test_item_spacing_defaults_normalize() -> None:
    """Without the [templates] keys, list-item normalization is enabled.

    The corpus's sources mix explicit and inherited paragraph spacing, so
    the vertical gaps inside one ingredient or steps list vary item to
    item; the default gives every list the corpus's uniform look.
    """
    config_text = "[source]\nroot = 'data'\n"
    path = Path("item_spacing_default.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.ingredient_spacing == "normalize"
        assert config.templates.steps_spacing == "normalize"
    finally:
        path.unlink(missing_ok=True)


def test_item_spacing_off_accepted() -> None:
    """ "off" keeps each source's own list-item spacing (faithful render)."""
    config_text = (
        "[source]\nroot = 'data'\n\n[templates]\n"
        "ingredient_spacing = 'off'\nsteps_spacing = 'off'\n"
    )
    path = Path("item_spacing_off.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.ingredient_spacing == "off"
        assert config.templates.steps_spacing == "off"
    finally:
        path.unlink(missing_ok=True)


def test_item_spacing_invalid_value_raises() -> None:
    config_text = "[source]\nroot = 'data'\n\n[templates]\ningredient_spacing = 'sometimes'\n"
    path = Path("item_spacing_invalid.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError):
            load_docbuilder_toml(path)
    finally:
        path.unlink(missing_ok=True)


def test_item_spacing_table_customizes_values() -> None:
    """The table form carries custom canonical values per role.

    Missing fields fall back to the corpus defaults (0pt gap, 1.15 line).
    """
    config_text = (
        "[source]\nroot = 'data'\n\n[templates.ingredient_spacing]\n"
        "gap_pt = 3.0\nline_spacing = 1.3\n\n[templates.steps_spacing]\n"
        "line_spacing = 1.2\n"
    )
    path = Path("item_spacing_table.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.ingredient_spacing.gap_pt == 3.0
        assert config.templates.ingredient_spacing.line_spacing == 1.3
        assert config.templates.steps_spacing.gap_pt == 0.0
        assert config.templates.steps_spacing.line_spacing == 1.2
    finally:
        path.unlink(missing_ok=True)


def test_item_spacing_bare_number_shorthand() -> None:
    """A bare number customizes the line spacing, keeping the 0pt gap."""
    config_text = "[source]\nroot = 'data'\n\n[templates]\ningredient_spacing = 1.3\n"
    path = Path("item_spacing_number.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.ingredient_spacing.gap_pt == 0.0
        assert config.templates.ingredient_spacing.line_spacing == 1.3
    finally:
        path.unlink(missing_ok=True)


def test_item_spacing_table_negative_gap_raises() -> None:
    config_text = "[source]\nroot = 'data'\n\n[templates.ingredient_spacing]\ngap_pt = -1.0\n"
    path = Path("item_spacing_negative.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError):
            load_docbuilder_toml(path)
    finally:
        path.unlink(missing_ok=True)


def test_notes_spacing_default_normalize() -> None:
    """Without the [templates] key, the notes-section gap normalization is on."""
    config_text = "[source]\nroot = 'data'\n"
    path = Path("notes_spacing_default.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.notes_spacing == "normalize"
    finally:
        path.unlink(missing_ok=True)


def test_notes_spacing_off_accepted() -> None:
    """ "off" keeps each source's own notes-section spacing (faithful render)."""
    config_text = "[source]\nroot = 'data'\n\n[templates]\nnotes_spacing = 'off'\n"
    path = Path("notes_spacing_off.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.notes_spacing == "off"
    finally:
        path.unlink(missing_ok=True)


def test_notes_spacing_table_customizes_gap() -> None:
    """The table form carries a custom gap; missing fields keep the default."""
    config_text = "[source]\nroot = 'data'\n\n[templates.notes_spacing]\ngap_pt = 18.0\n"
    path = Path("notes_spacing_table.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.notes_spacing.gap_pt == 18.0
        assert config.templates.notes_spacing.line_spacing == 1.15
    finally:
        path.unlink(missing_ok=True)


def test_notes_spacing_bare_number_shorthand() -> None:
    """A bare number customizes the gap (unlike the item keys' line-spacing)."""
    config_text = "[source]\nroot = 'data'\n\n[templates]\nnotes_spacing = 18\n"
    path = Path("notes_spacing_number.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.notes_spacing.gap_pt == 18.0
    finally:
        path.unlink(missing_ok=True)


def test_notes_spacing_invalid_value_raises() -> None:
    config_text = "[source]\nroot = 'data'\n\n[templates]\nnotes_spacing = 'sometimes'\n"
    path = Path("notes_spacing_invalid.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError):
            load_docbuilder_toml(path)
    finally:
        path.unlink(missing_ok=True)


def test_shipped_notes_spacing_matches_default() -> None:
    """The shipped docbuilder.toml pins the canonical one-blank-line gap."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.templates.notes_spacing.gap_pt == 12.0


def test_title_spacing_default_off() -> None:
    """Without the [templates] key, normalization is disabled."""
    config_text = "[source]\nroot = 'data'\n"
    path = Path("title_spacing_default.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.title_spacing == "off"
        assert config.templates.title_spacing_recipes == []
    finally:
        path.unlink(missing_ok=True)


def test_toc_font_overrides_default_none() -> None:
    """Without [toc] font keys, the TOC keeps the source document's fonts."""
    config_text = "[source]\nroot = 'data'\n"
    path = Path("toc_fonts_default.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.toc.doc_title_font is None
        assert config.toc.title_font is None
        assert config.toc.section_font is None
    finally:
        path.unlink(missing_ok=True)


def test_toc_font_overrides_parse() -> None:
    config_text = (
        "[source]\nroot = 'data'\n\n[toc]\ntitle_font = 'Bodoni 72'\n"
        "section_font = 'Helvetica Neue'\ndoc_title_font = 'Playfair Display'\n"
    )
    path = Path("toc_fonts.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.toc.title_font == "Bodoni 72"
        assert config.toc.section_font == "Helvetica Neue"
        assert config.toc.doc_title_font == "Playfair Display"
    finally:
        path.unlink(missing_ok=True)


def test_title_spacing_invalid_value_raises() -> None:
    config_text = "[source]\nroot = 'data'\n\n[templates]\ntitle_spacing = 'sometimes'\n"
    path = Path("title_spacing_invalid.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError):
            load_docbuilder_toml(path)
    finally:
        path.unlink(missing_ok=True)


def test_title_spacing_recipes_nfc_normalized() -> None:
    """List entries are NFC-normalized, like the other per-recipe keys."""
    nfd_title = unicodedata.normalize("NFD", "Potage à la courge butternut")
    nfc_title = unicodedata.normalize("NFC", "Potage à la courge butternut")
    assert nfd_title != nfc_title
    config_text = f"""
[source]
root = 'data'

[templates]
title_spacing = 'allowlist'
title_spacing_recipes = ['{nfd_title}']
"""
    path = Path("title_spacing_nfd.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        config = load_docbuilder_toml(path)
        assert config.templates.title_spacing_recipes == [nfc_title]
    finally:
        path.unlink(missing_ok=True)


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


def test_divider_tokens_parse(tmp_path: Path) -> None:
    """[styles.divider_section] / [styles.divider_chapter] load into tokens."""
    config_text = """
[source]
root = "data/Recettes"

[styles.divider_section]
font_family = "Arial"
size_pt = 28
color = "#2A8900"

[styles.divider_chapter]
size_pt = 20
bold = false
"""
    path = tmp_path / "divider_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.styles.divider_section.color == "#2A8900"
    assert config.styles.divider_section.font_family == "Arial"
    assert config.styles.divider_chapter.size_pt == 20.0
    assert config.styles.divider_chapter.bold is False
    # No [styles.divider_rule] table = no rule drawn on dividers.
    assert config.styles.divider_rule is None


def test_divider_rule_parses(tmp_path: Path) -> None:
    """[styles.divider_rule] loads with color normalization and defaults."""
    config_text = """
[source]
root = "data/Recettes"

[styles.divider_rule]
color = "F75D5D"
thickness_pt = 2
width_pct = 50
"""
    path = tmp_path / "rule_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    rule = config.styles.divider_rule
    assert rule is not None
    assert rule.color == "#f75d5d"
    assert rule.thickness_pt == 2.0
    assert rule.width_pct == 50.0
    assert rule.space_above_pt == 8.0
    assert rule.space_below_pt == 8.0


def test_section_chapters_table_parses(tmp_path: Path) -> None:
    """[section_chapters] maps section names to divider chapter lines."""
    config_text = """
[source]
root = "data/Recettes"

[section_chapters]
"Bonus" = ""
"PÂTES" = "Plats principaux"
"""
    path = tmp_path / "chapters_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    # Keys fold case (lookups are case-insensitive), values stay verbatim.
    assert config.section_chapters == {"bonus": "", "pâtes": "Plats principaux"}


def test_section_chapters_rejects_non_string(tmp_path: Path) -> None:
    config_text = """
[source]
root = "data/Recettes"

[section_chapters]
"Bonus" = 7
"""
    path = tmp_path / "bad_chapters_config.toml"
    path.write_text(config_text, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_docbuilder_toml(path)


def test_legacy_text_color_overrides_are_ignored(tmp_path: Path) -> None:
    """Old TOML with [[text_color_overrides]] still loads (extras ignored)."""
    config_text = """
[source]
root = "data/Recettes"

[[text_color_overrides]]
pattern = "suzanne"
color = "#3A7CA5"
"""
    path = tmp_path / "color_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    # Extra key is ignored (pydantic default), so the config still loads.
    assert config.source.root == Path("data/Recettes")


def test_note_full_width_table_parses(tmp_path: Path) -> None:
    """[templates.note_full_width] maps recipe ids to a boolean flag."""
    config_text = """
[source]
root = "data/Recettes"

[templates.note_full_width]
"Burger au poulet sur le BBQ" = true
"Autre recette" = false
"""
    path = tmp_path / "note_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.templates.note_full_width == {
        "Burger au poulet sur le BBQ": True,
        "Autre recette": False,
    }


def test_color_remap_default_empty(tmp_path: Path) -> None:
    """Without a [color_remap] table the mapping is empty (no-op)."""
    config_text = "[source]\nroot = 'data'\n"
    path = tmp_path / "no_remap.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.color_remap == {}


def test_color_remap_normalizes_hex(tmp_path: Path) -> None:
    """Remap keys/values are normalized to lowercase #rrggbb; 3-digit expands."""
    config_text = """
[source]
root = "data"

[color_remap]
"F75D5D" = "F75D4D"
"#fa0" = "#FFAA00"
"""
    path = tmp_path / "remap_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.color_remap == {
        "#f75d5d": "#f75d4d",
        "#ffaa00": "#ffaa00",
    }


def test_color_remap_invalid_hex_raises(tmp_path: Path) -> None:
    """Non-hex keys or values surface as ConfigError."""
    config_text = """
[source]
root = "data"

[color_remap]
"#F75D5D" = "coral"
"""
    path = tmp_path / "bad_remap.toml"
    path.write_text(config_text, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_docbuilder_toml(path)


def test_shipped_color_remap_parses() -> None:
    """The shipped docbuilder.toml remap table loads normalized."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.color_remap == {
        "#ff0000": "#cc0000",
        "#38761d": "#2a8900",
        "#0000ff": "#1155cc",
        "#00ffff": "#02b0b0",
        "#000000": "#323232",
    }


def test_font_remap_default_empty(tmp_path: Path) -> None:
    """Without a [font_remap] table the mapping is empty (no-op)."""
    config_text = "[source]\nroot = 'data'\n"
    path = tmp_path / "no_font_remap.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.font_remap == {}


def test_font_remap_normalizes_names(tmp_path: Path) -> None:
    """Font remap keys match case-insensitively (lowercased, trimmed)."""
    config_text = """
[source]
root = "data"

[font_remap]
" Georgia " = "Arial"
"Times New Roman" = "Courier"
"""
    path = tmp_path / "font_remap.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.font_remap == {
        "georgia": "Arial",
        "times new roman": "Courier",
    }


def test_font_remap_non_string_raises(tmp_path: Path) -> None:
    """Non-string keys or values surface as ConfigError."""
    config_text = """
[source]
root = "data"

[font_remap]
Georgia = 12
"""
    path = tmp_path / "bad_font_remap.toml"
    path.write_text(config_text, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_docbuilder_toml(path)


def test_shipped_font_remap_and_styles_parse() -> None:
    """The shipped docbuilder.toml maps the corpus fonts→Arial and re-points the tokens."""
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.font_remap == {"georgia": "Arial", "caudex": "Arial", "lato": "Arial"}
    assert config.styles.title.font_family == "Arial"
    assert config.styles.section_heading.font_family == "Arial"
    assert config.styles.body.font_family == "Arial"


def test_split_overrides_coercion_and_validation(tmp_path: Path) -> None:
    """The [templates.split_overrides] table coerces counts, normalizes
    keys NFC and rejects non-positive counts."""
    path = tmp_path / "config.toml"
    path.write_text(
        """
[source]
root = "data"

[templates.split_overrides]
"Gâteau é" = 4
""",
        encoding="utf-8",
    )
    config = load_docbuilder_toml(path)
    assert config.templates.split_overrides == {"Gâteau é": 4}

    path.write_text(
        """
[source]
root = "data"

[templates.split_overrides]
"recette" = "3"
""",
        encoding="utf-8",
    )
    config = load_docbuilder_toml(path)
    assert config.templates.split_overrides["recette"] == 3

    path.write_text(
        """
[source]
root = "data"

[templates.split_overrides]
"recette" = 0
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_docbuilder_toml(path)


def test_subrecipe_split_coercion_and_validation(tmp_path: Path) -> None:
    """The [templates.subrecipe_split] table coerces unit counts, normalizes
    keys NFC and rejects non-positive counts — same rules as
    split_overrides."""
    path = tmp_path / "config.toml"
    path.write_text(
        """
[source]
root = "data"

[templates.subrecipe_split]
"Sauce pour fondue é" = 1
""",
        encoding="utf-8",
    )
    config = load_docbuilder_toml(path)
    assert config.templates.subrecipe_split == {"Sauce pour fondue é": 1}

    path.write_text(
        """
[source]
root = "data"

[templates.subrecipe_split]
"recette" = "2"
""",
        encoding="utf-8",
    )
    config = load_docbuilder_toml(path)
    assert config.templates.subrecipe_split["recette"] == 2

    path.write_text(
        """
[source]
root = "data"

[templates.subrecipe_split]
"recette" = 0
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_docbuilder_toml(path)


def test_html_cover_image_default_none(tmp_path: Path) -> None:
    """Without an [html] section, no cover home page is configured."""
    config_text = "[source]\nroot = 'data'\n"
    path = tmp_path / "no_html.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.html.cover_image is None


def test_html_cover_image_parses(tmp_path: Path) -> None:
    """[html] cover_image round-trips as a Path."""
    config_text = """
[source]
root = "data"

[html]
cover_image = "data/Bookcover.png"
"""
    path = tmp_path / "html_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert config.html.cover_image == Path("data/Bookcover.png")


def test_resolve_cover_image_unset_returns_none(tmp_path: Path) -> None:
    """Unset cover_image resolves to None (no cover home page)."""
    config_text = "[source]\nroot = 'data'\n"
    path = tmp_path / "no_html.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert resolve_cover_image(config) is None


def test_resolve_cover_image_existing_file(tmp_path: Path) -> None:
    """A configured cover image that exists resolves to its path."""
    cover = tmp_path / "Bookcover.png"
    cover.write_bytes(b"\x89PNG\r\n\x1a\n")  # PNG magic; existence is all that matters
    config_text = f"""
[source]
root = "data"

[html]
cover_image = "{cover.as_posix()}"
"""
    path = tmp_path / "html_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    assert resolve_cover_image(config) == cover


def test_resolve_cover_image_missing_raises(tmp_path: Path) -> None:
    """A configured-but-missing cover image raises ConfigError naming the path.

    Hard error by design: the cover home page is opt-in, but once opted
    into, a broken path must fail the build early.
    """
    config_text = """
[source]
root = "data"

[html]
cover_image = "data/does-not-exist.png"
"""
    path = tmp_path / "html_bad_config.toml"
    path.write_text(config_text, encoding="utf-8")
    config = load_docbuilder_toml(path)
    with pytest.raises(ConfigError) as exc_info:
        resolve_cover_image(config)
    assert "does-not-exist.png" in exc_info.value.message
    assert exc_info.value.field == "html.cover_image"


def test_shipped_cover_image_parses_and_exists() -> None:
    """The shipped docbuilder.toml points cover_image at a real file.

    The build hard-errors when the configured cover is missing, so the
    repo must always carry the exported image alongside the config.
    """
    config = load_docbuilder_toml(Path("docbuilder.toml"))
    assert config.html.cover_image == Path("data/Bookcover.png")
    assert config.html.cover_image is not None
    assert config.html.cover_image.is_file()
