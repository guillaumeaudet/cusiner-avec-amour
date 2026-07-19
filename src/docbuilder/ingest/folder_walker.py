"""Walk the source folder and produce a typed BookTree."""

import logging
import unicodedata
from pathlib import Path

from docbuilder.config import Config
from docbuilder.ingest.book_tree import BookTree, RecipeStub, Section

logger = logging.getLogger("docbuilder")


def _is_junk(name: str) -> bool:
    """Return True for names that should be skipped during traversal."""
    return name.startswith(".") or name.startswith("~$") or name.startswith("._")


def _sort_key(name: str, config: Config) -> tuple[int, str]:
    """Sort by configured TOC order, then NFC-alphabetical."""
    order = config.toc.order
    try:
        idx = order.index(name)
    except ValueError:
        idx = len(order)
    return (idx, unicodedata.normalize("NFC", name))


def walk_source_folder(root: Path, config: Config) -> BookTree:
    """Walk ``root`` one level deep and return a ``BookTree``.

    Only immediate child directories of ``root`` become sections. Each section
    contains its ``.docx`` files as ``RecipeStub`` entries. Hidden files, Word
    lock files, macOS metadata files, and non-``.docx`` files are skipped.
    Section names are NFC-normalized. The folder named exactly
    ``Recette Ancien Format`` is flagged ``is_legacy=True`` and emits one
    WARNING log per build.
    """
    root = Path(root)
    sections: list[Section] = []

    if not root.is_dir():
        logger.warning("Source folder does not exist: %s", root)
        return BookTree(source_root=root, sections=sections)

    child_dirs = [
        (entry.name, entry)
        for entry in root.iterdir()
        if entry.is_dir() and not _is_junk(entry.name)
    ]
    child_dirs.sort(key=lambda item: _sort_key(item[0], config))

    for name, path in child_dirs:
        nfc_name = unicodedata.normalize("NFC", name)
        is_legacy = nfc_name == "Recette Ancien Format"
        recipes: list[RecipeStub] = []

        for file in sorted(path.iterdir(), key=lambda f: unicodedata.normalize("NFC", f.name)):
            if not file.is_file():
                continue
            file_name = file.name
            if _is_junk(file_name):
                continue
            if file.suffix.casefold() != ".docx":
                continue
            recipe_id = unicodedata.normalize("NFC", file.stem)
            recipes.append(
                RecipeStub(
                    recipe_id=recipe_id,
                    source_path=file,
                    section_name=nfc_name,
                    is_legacy=is_legacy,
                )
            )

        if is_legacy:
            logger.warning(
                "Recette Ancien Format: forcing template 'simple' for all recipes (D-04); "
                "%d recipes included.",
                len(recipes),
            )

        sections.append(
            Section(
                name=nfc_name,
                path=path,
                is_legacy=is_legacy,
                recipes=recipes,
            )
        )

    return BookTree(source_root=root, sections=sections)
