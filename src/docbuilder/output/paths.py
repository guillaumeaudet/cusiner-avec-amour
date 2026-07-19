"""Build output path helpers."""

from pathlib import Path

from pydantic import BaseModel


class BuildPaths(BaseModel, frozen=True):
    """Paths used during a build.

    ``target`` is the published output directory (e.g. ``.build/book/``).
    ``staging`` is its sibling used for atomic writes (e.g.
    ``.build/book.staging/``).  ``images`` is inside the staging directory.
    """

    target: Path
    staging: Path
    images: Path


def build_paths(output_dir: Path | None = None) -> BuildPaths:
    """Build default paths from an optional output directory.

    Defaults to ``.build/book/`` in the current working directory.
    """
    target = Path(output_dir) if output_dir else Path(".build/book")
    staging = target.parent / (target.name + ".staging")
    return BuildPaths(
        target=target.resolve(),
        staging=staging.resolve(),
        images=(staging / "images").resolve(),
    )
