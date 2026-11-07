"""Tests for the folder walker."""

import unicodedata
from pathlib import Path


from docbuilder.config import Config, SourceConfig, load_docbuilder_toml
from docbuilder.ingest.folder_walker import walk_source_folder


def _default_config():
    return load_docbuilder_toml(Path("docbuilder.toml"))


def test_walker_discovers_sections_in_toc_order() -> None:
    tree = walk_source_folder(Path("tests/fixtures/sample_tree"), _default_config())
    names = [s.name for s in tree.sections]
    assert names == ["Entrées", "Soupes", "Plats principaux", "Desserts", "Recette Ancien Format"]


def test_walker_skips_junk_files() -> None:
    tree = walk_source_folder(Path("tests/fixtures/sample_tree"), _default_config())
    all_recipe_files = [r.source_path.name for s in tree.sections for r in s.recipes]
    assert ".hidden.docx" not in all_recipe_files
    assert "~$lock.docx" not in all_recipe_files
    assert "._mac.docx" not in all_recipe_files


def test_walker_empty_section_is_kept() -> None:
    tree = walk_source_folder(Path("tests/fixtures/sample_tree"), _default_config())
    soupe = next(s for s in tree.sections if s.name == "Soupes")
    assert soupe.recipes == []


def test_walker_legacy_section_flag_and_warning(caplog) -> None:
    with caplog.at_level("WARNING"):
        tree = walk_source_folder(Path("tests/fixtures/sample_tree"), _default_config())
    legacy = next(s for s in tree.sections if s.is_legacy)
    assert legacy.name == "Recette Ancien Format"
    warning_messages = [r.message for r in caplog.records if r.levelname == "WARNING"]
    assert len(warning_messages) == 1
    assert "Recette Ancien Format" in warning_messages[0]


def test_walker_nfc_normalization(tmp_path: Path) -> None:
    """An NFD-encoded folder name on disk is normalized to NFC in Section.name."""
    nfd_name = unicodedata.normalize("NFD", "Déjeuners et collations")
    section_dir = tmp_path / nfd_name
    section_dir.mkdir()
    (section_dir / "crepes.docx").touch()

    config = _default_config()
    tree = walk_source_folder(tmp_path, config)
    assert len(tree.sections) == 1
    assert tree.sections[0].name == unicodedata.normalize("NFC", "Déjeuners et collations")
    assert tree.sections[0].recipes[0].recipe_id == "crepes"


def test_walker_recipe_id_is_filename_stem() -> None:
    tree = walk_source_folder(Path("tests/fixtures/sample_tree"), _default_config())
    plat = next(s for s in tree.sections if s.name == "Plats principaux")
    ids = {r.recipe_id for r in plat.recipes}
    assert ids == {"tarte", "mousse"}


def test_walker_subfolders_become_sections_under_chapter(tmp_path: Path) -> None:
    """Two-level folders mirror the chapter/section divider structure.

    A .docx directly inside a grown group keeps that group as its own
    section (no chapter line — the divider would repeat the name); each
    subfolder becomes a section whose chapter is the parent group name.
    """
    recettes = tmp_path / "Recettes"
    plats = recettes / "Plats principaux"
    porc = plats / "Porc"
    porc.mkdir(parents=True)
    (plats / "mijotee.docx").touch()
    (porc / "cotelettes.docx").touch()

    tree = walk_source_folder(recettes, Config(source=SourceConfig(root=recettes)))
    plats_section, porc_section = tree.sections
    # Ordering: the group's own loose recipes first, then its subfolders.
    assert (plats_section.name, plats_section.chapter_name) == ("Plats principaux", "")
    assert [r.recipe_id for r in plats_section.recipes] == ["mijotee"]
    assert (porc_section.name, porc_section.chapter_name) == ("Porc", "Plats principaux")
    assert [r.recipe_id for r in porc_section.recipes] == ["cotelettes"]


def test_walker_subfolder_section_chapter_override(tmp_path: Path) -> None:
    """[section_chapters] overrides the folder-derived chapter line."""
    recettes = tmp_path / "Recettes"
    bonus = recettes / "Desserts" / "Bonus"
    bonus.mkdir(parents=True)
    (bonus / "granola.docx").touch()

    config = Config(source=SourceConfig(root=recettes), section_chapters={"bonus": ""})
    tree = walk_source_folder(recettes, config)
    bonus_section = next(s for s in tree.sections if s.name == "Bonus")
    assert bonus_section.chapter_name == ""
