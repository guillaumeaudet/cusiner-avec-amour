"""Tests for the template assignment chain."""

from pathlib import Path

import pytest

from docbuilder.config import Config, SourceConfig
from docbuilder.ir.models import Recipe
from docbuilder.templates.assign import TemplateLookupError, assign_recipe
from docbuilder.templates.loader import load_templates


def _default_config() -> Config:
    return Config(source=SourceConfig(root=Path("data/Recettes")))


def test_assign_global_default() -> None:
    config = _default_config()
    config.templates.default = "simple"
    templates = load_templates(config)
    recipe = Recipe(recipe_id="x", source_path=Path("x.docx"), title="X")
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "simple"
    assert recipe.template_name == "simple"


def test_assign_per_folder_wins_over_default() -> None:
    config = _default_config()
    config.templates.default = "simple"
    config.templates.folders["Plats principaux"] = "image-top"
    templates = load_templates(config)
    recipe = Recipe(
        recipe_id="tarte",
        source_path=Path("tarte.docx"),
        title="Tarte",
        section_name="Plats principaux",
    )
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "image-top"


def test_assign_per_recipe_wins_over_folder() -> None:
    config = _default_config()
    config.templates.default = "simple"
    config.templates.folders["Plats principaux"] = "image-top"
    config.templates.recipes["tarte"] = "two-column"
    templates = load_templates(config)
    recipe = Recipe(
        recipe_id="tarte",
        source_path=Path("tarte.docx"),
        title="Tarte",
        section_name="Plats principaux",
    )
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "two-column"


def test_assign_legacy_wins_over_default() -> None:
    config = _default_config()
    config.templates.default = "image-top"
    templates = load_templates(config)
    recipe = Recipe(
        recipe_id="ancien", source_path=Path("ancien.docx"), title="Ancien", is_legacy=True
    )
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "simple"


def test_assign_folder_wins_over_legacy() -> None:
    config = _default_config()
    config.templates.default = "simple"
    config.templates.folders["Recette Ancien Format"] = "image-top"
    templates = load_templates(config)
    recipe = Recipe(
        recipe_id="ancien",
        source_path=Path("ancien.docx"),
        title="Ancien",
        section_name="Recette Ancien Format",
        is_legacy=True,
    )
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "image-top"


def test_assign_missing_template_raises() -> None:
    config = _default_config()
    config.templates.default = "nonexistent"
    templates = load_templates(config)
    recipe = Recipe(recipe_id="x", source_path=Path("x.docx"), title="X")
    with pytest.raises(TemplateLookupError) as exc_info:
        assign_recipe(recipe, config, templates)
    assert "nonexistent" in str(exc_info.value)


def test_assign_cover_not_assignable_to_recipe() -> None:
    config = _default_config()
    config.templates.default = "cover"
    templates = load_templates(config)
    recipe = Recipe(recipe_id="x", source_path=Path("x.docx"), title="X")
    template = assign_recipe(recipe, config, templates)
    # Falls back to image-top because cover is rejected for recipes.
    assert template.manifest.name == "image-top"
