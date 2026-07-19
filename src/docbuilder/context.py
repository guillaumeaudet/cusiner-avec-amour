"""Build context shared between the CLI and renderers."""

from pathlib import Path

from pydantic import BaseModel

from docbuilder.config import Config
from docbuilder.output.paths import BuildPaths, build_paths
from docbuilder.templates.loader import Template, load_templates


class BuildContext(BaseModel, frozen=True):
    """Immutable context for one build."""

    paths: BuildPaths
    config: Config
    templates: dict[str, Template]


def build_context(config: Config) -> BuildContext:
    """Construct a ``BuildContext`` from a ``Config``."""
    return BuildContext(
        paths=build_paths(config.output.dir),
        config=config,
        templates=load_templates(config),
    )
