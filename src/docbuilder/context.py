"""Build context shared between the CLI and renderers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from docbuilder.config import Config
from docbuilder.output.paths import BuildPaths, build_paths
from docbuilder.templates.loader import Template, load_templates

if TYPE_CHECKING:
    from docbuilder.render.style import StyleSet


class BuildContext(BaseModel, frozen=True):
    """Immutable context for one build."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    paths: BuildPaths
    config: Config
    templates: dict[str, Template]
    style_set: StyleSet


def build_context(config: Config) -> BuildContext:
    """Construct a ``BuildContext`` from a ``Config``."""
    from docbuilder.render.style import StyleSet

    return BuildContext(
        paths=build_paths(config.output.dir),
        config=config,
        templates=load_templates(config),
        style_set=StyleSet(config.styles, config.template_overrides),
    )
