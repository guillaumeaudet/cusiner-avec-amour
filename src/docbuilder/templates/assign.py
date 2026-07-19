"""Resolve which template to use for a given recipe."""

import logging

from docbuilder.config import Config
from docbuilder.ir.models import Recipe
from docbuilder.templates.loader import Template

logger = logging.getLogger("docbuilder")


class TemplateLookupError(Exception):
    """Raised when a configured template name does not exist."""

    def __init__(self, name: str) -> None:
        super().__init__(f"Template not found: {name}")
        self.name = name


def assign_recipe(recipe: Recipe, config: Config, templates: dict[str, Template]) -> Template:
    """Resolve the template for ``recipe`` per the locked priority chain.

    Resolution order:
    1. Per-recipe override in ``config.templates.recipes``.
    2. Per-folder override in ``config.templates.folders``.
    3. Legacy folder force → ``simple``.
    4. Global default ``config.templates.default``.

    The chosen template name is written back to ``recipe.template_name``.
    """
    if recipe.recipe_id in config.templates.recipes:
        name = config.templates.recipes[recipe.recipe_id]
        reason = f"recipe={recipe.recipe_id}"
    elif recipe.section_name in config.templates.folders:
        name = config.templates.folders[recipe.section_name]
        reason = f"folder={recipe.section_name}"
    elif recipe.is_legacy:
        name = "simple"
        reason = "legacy"
    else:
        name = config.templates.default
        reason = "default"

    if name == "cover":
        logger.warning("'cover' template cannot be assigned to a recipe; falling back to default")
        name = config.templates.default
        reason = "default (cover rejected)"
        if name == "cover":
            name = "image-top"
            reason = "image-top (cover rejected and default was cover)"

    if name not in templates:
        raise TemplateLookupError(name)

    recipe.template_name = name
    logger.info(
        "[assign] recipe=%s → template=%s via %s",
        recipe.recipe_id,
        name,
        reason,
    )
    return templates[name]
