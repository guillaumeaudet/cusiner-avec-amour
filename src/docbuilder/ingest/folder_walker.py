"""Walk the source folder and produce a typed BookTree."""

import logging
import unicodedata
from pathlib import Path

from docbuilder.config import Config
from docbuilder.ingest.book_tree import BookTree, RecipeStub, Section, chapter_override

logger = logging.getLogger("docbuilder")


def _is_junk(name: str) -> bool:
    """Return True for names that should be skipped during traversal."""
    return name.startswith(".") or name.startswith("~$") or name.startswith("._")


def _docx_files(directory: Path) -> list[Path]:
    """The usable .docx files directly inside ``directory``, NFC-sorted."""
    files: list[Path] = []
    for file in sorted(directory.iterdir(), key=lambda f: unicodedata.normalize("NFC", f.name)):
        if not file.is_file():
            continue
        if _is_junk(file.name):
            continue
        if file.suffix.casefold() != ".docx":
            continue
        files.append(file)
    return files


def _sort_key(name: str, config: Config) -> tuple[int, str]:
    """Sort by configured TOC order, then NFC-alphabetical."""
    order = config.toc.order
    try:
        idx = order.index(name)
    except ValueError:
        idx = len(order)
    return (idx, unicodedata.normalize("NFC", name))


def _section_for(
    folder: Path,
    name: str,
    chapter: str,
    config: Config,
    is_legacy: bool,
) -> Section:
    """Build one Section from ``folder``'s .docx files, honoring overrides."""
    override = chapter_override(name, config)
    if override is not None:
        chapter = override
    nfc_name = unicodedata.normalize("NFC", name)
    recipes = [
        RecipeStub(
            recipe_id=unicodedata.normalize("NFC", file.stem),
            source_path=file,
            section_name=nfc_name,
            is_legacy=is_legacy,
        )
        for file in _docx_files(folder)
    ]
    return Section(
        name=nfc_name, path=folder, is_legacy=is_legacy, chapter_name=chapter, recipes=recipes
    )


def walk_source_folder(root: Path, config: Config) -> BookTree:
    """Walk ``root`` two levels deep and return a ``BookTree``.

    Immediate child directories of ``root`` are the book's main groups
    (chapters): .docx files directly inside a group form the group's own
    section (divider shows the group name alone), and each child directory
    becomes a section under that chapter — its divider shows the group
    name above the subfolder name ("Plats principaux" over "Porc").
    Directory names NFC-normalize; hidden files, Word lock files, macOS
    metadata files, and non-.docx files are skipped, and empty folders
    still produce an (empty) section. The folder named exactly
    ``Recette Ancien Format`` is flagged ``is_legacy=True`` and emits one
    WARNING log per build.
    """
    root = Path(root)
    sections: list[Section] = []

    if not root.is_dir():
        logger.warning("Source folder does not exist: %s", root)
        return BookTree(source_root=root, sections=sections)

    child_dirs = [entry for entry in root.iterdir() if entry.is_dir() and not _is_junk(entry.name)]
    child_dirs.sort(key=lambda entry: _sort_key(entry.name, config))

    for group in child_dirs:
        group_name = unicodedata.normalize("NFC", group.name)
        is_legacy = group_name == "Recette Ancien Format"

        subsections = [
            entry for entry in group.iterdir() if entry.is_dir() and not _is_junk(entry.name)
        ]
        subsections.sort(key=lambda entry: _sort_key(entry.name, config))

        # The group's own loose recipes come first, as its own section
        # with no chapter line (the divider would repeat the name).
        direct = _docx_files(group)
        if direct or not subsections:
            sections.append(_section_for(group, group_name, "", config, is_legacy))

        for sub in subsections:
            sections.append(_section_for(sub, sub.name, group_name, config, is_legacy))

        if is_legacy:
            logger.warning(
                "Recette Ancien Format: forcing template 'simple' for all recipes (D-04); "
                "%d recipes included.",
                len(direct) + sum(len(_docx_files(sub)) for sub in subsections),
            )

    return BookTree(source_root=root, sections=sections)
