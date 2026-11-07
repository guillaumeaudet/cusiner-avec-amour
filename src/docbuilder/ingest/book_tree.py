"""Path-only types for the folder walker."""

import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from docbuilder.config import Config


class RecipeStub(BaseModel, frozen=True):
    """Path-only recipe reference produced by the walker.

    ``section_name`` and ``is_legacy`` are carried forward into ``Recipe`` at parse time.
    """

    recipe_id: str
    source_path: Path
    section_name: str
    is_legacy: bool


class Section(BaseModel, frozen=True):
    """A top-level section discovered by the walker.

    ``chapter_name`` is the parent group shown above the section name on
    its divider slide ("Plats principaux" over "Porc"), or ``""`` when the
    section answers to no chapter and shows its name alone.
    """

    name: str
    path: Path
    is_legacy: bool
    chapter_name: str = ""
    recipes: list[RecipeStub]
    # INDEX mode only: one stub per index entry, in index order, ``None``
    # where the entry matched no recipe file. Lets the TOC number entries
    # that were matched and leave the rest blank.
    entry_stubs: list[RecipeStub | None] = []


def chapter_override(name: str, config: "Config") -> str | None:
    """The ``[section_chapters]`` override for a section name, if any.

    Keys are NFC-normalized and matched case-insensitively (the loaders
    pre-fold them). Returns ``None`` when the section has no override, so
    walkers can fall back to their own chapter inference.
    """
    if not config.section_chapters:
        return None
    key = unicodedata.normalize("NFC", name).strip().casefold()
    return config.section_chapters.get(key, None)


class BookTree(BaseModel, frozen=True):
    """All sections discovered under a source root."""

    source_root: Path
    sections: list[Section]
