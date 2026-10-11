"""Path-only types for the folder walker."""

from pathlib import Path

from pydantic import BaseModel


class RecipeStub(BaseModel, frozen=True):
    """Path-only recipe reference produced by the walker.

    ``section_name`` and ``is_legacy`` are carried forward into ``Recipe`` at parse time.
    """

    recipe_id: str
    source_path: Path
    section_name: str
    is_legacy: bool


class Section(BaseModel, frozen=True):
    """A top-level section discovered by the walker."""

    name: str
    path: Path
    is_legacy: bool
    recipes: list[RecipeStub]
    # INDEX mode only: one stub per index entry, in index order, ``None``
    # where the entry matched no recipe file. Lets the TOC number entries
    # that were matched and leave the rest blank.
    entry_stubs: list[RecipeStub | None] = []


class BookTree(BaseModel, frozen=True):
    """All sections discovered under a source root."""

    source_root: Path
    sections: list[Section]
