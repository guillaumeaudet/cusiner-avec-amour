"""INDEX-driven tree: read the INDEX .docx and build an order-faithful BookTree.

The index document drives sections and recipe order instead of the folder
hierarchy. Section headings are 16pt paragraphs; entries are 12pt bold
paragraphs (often numbered "1."). A document title (>=30pt) is skipped, and a
heading with no direct entries ("DESSERTS") is a chapter above the following
headings and produces no section of its own.

Recipe entries are matched to source .docx files by fuzzy title matching
(``title_match``). A recipe file not claimed by any index entry is skipped.
"""

import re
import unicodedata
from pathlib import Path

from docx import Document

from docbuilder.config import Config
from docbuilder.ingest.book_tree import BookTree, RecipeStub, Section
from docbuilder.ingest.folder_walker import _is_junk
from docbuilder.ingest.title_match import MIN_SCORE, pair_score
from docbuilder.logging import get_logger

logger = get_logger()

_HEADING_PT = 16.0
_DOC_TITLE_PT = 30.0
_NUMBERING_RE = re.compile(r"^\s*\d+\s*[.\)\-]?\s*")

SectionTitle = tuple[str, list[str]]


def read_index(path: Path) -> list[SectionTitle]:
    """Parse the INDEX .docx into ordered ``(section, entry_titles)`` pairs."""
    doc = Document(str(path))
    sections: list[SectionTitle] = []
    current: SectionTitle | None = None

    for paragraph in doc.paragraphs:
        text = re.sub(r"\s+", " ", paragraph.text).strip()
        if not text:
            continue
        sizes = [
            run.font.size.pt
            for run in paragraph.runs
            if run.text.strip() and run.font.size is not None
        ]
        size = max(sizes) if sizes else None
        if size is None or size >= _DOC_TITLE_PT:
            continue

        if size > _HEADING_PT:
            # Oddball sizes between 14pt and 16pt: ignore the paragraph.
            continue
        if size >= _HEADING_PT:
            if current is not None and current[1]:
                # A heading with no entries is a chapter (e.g. "DESSERTS"):
                # it produces no section of its own.
                sections.append(current)
            current = (text, [])
        else:
            title = _NUMBERING_RE.sub("", text)
            if current is None:
                current = ("", [])
            current[1].append(title)
    if current is not None and current[1]:
        sections.append(current)

    return [item for item in sections if item[1]]


def _is_legacy(path: Path) -> bool:
    return unicodedata.normalize("NFC", path.parent.name) == "Recette Ancien Format"


def _candidate_files(root: Path) -> list[Path]:
    """Every usable .docx under ``root``, NFC file-name sorted."""
    files: list[Path] = []
    if root.is_dir():
        for path in root.rglob("*.docx"):
            if not path.is_file():
                continue
            if _is_junk(path.name) or _is_junk(path.parent.name):
                continue
            files.append(path)
    files.sort(key=lambda p: unicodedata.normalize("NFC", str(p)))
    return files


def _build_book_tree(root: Path, sections: list[SectionTitle]) -> BookTree:
    """Match index entries to files (globally, score-first) and assemble.

    Greedy over all ``(score, stem, entry)`` pairs sorted by score: a file is
    consumed only once; an entry falls back to its next-best candidate when
    an earlier pair was already claimed. Entries with no qualifying match are
    skipped with a WARNING so missing recipes stay visible.
    """
    files = _candidate_files(root)
    stems = {path: unicodedata.normalize("NFC", path.stem) for path in files}

    pairs: list[tuple[float, str, int, int]] = []
    for s_idx, (_, entries) in enumerate(sections):
        for e_idx, title in enumerate(entries):
            for path, stem in stems.items():
                score = pair_score(title, stem)
                if score >= MIN_SCORE:
                    pairs.append((score, stem, s_idx, e_idx))

    # Score desc, then file stem, then entry position: deterministic.
    pairs.sort(key=lambda p: (-p[0], p[1], p[2], p[3]))

    assigned: dict[tuple[int, int], Path] = {}
    consumed: set[Path] = set()
    for score, stem, s_idx, e_idx in pairs:
        del score
        key = (s_idx, e_idx)
        if key in assigned:
            continue
        for path, path_stem in stems.items():
            if path_stem == stem and path not in consumed:
                assigned[key] = path
                consumed.add(path)
                break

    out_sections: list[Section] = []
    for s_idx, (name, entries) in enumerate(sections):
        stubs: list[RecipeStub] = []
        for e_idx, title in enumerate(entries):
            matched: Path | None = assigned.get((s_idx, e_idx))
            if matched is None:
                logger.warning(
                    "INDEX: no recipe file for '%s' (section %s) — skipped", title, name
                )
                continue
            stubs.append(
                RecipeStub(
                    recipe_id=stems[matched],
                    source_path=matched,
                    section_name=name,
                    is_legacy=_is_legacy(matched),
                )
            )
        out_sections.append(Section(name=name, path=root, is_legacy=False, recipes=stubs))
    return BookTree(source_root=root, sections=out_sections)


def walk_index(root: Path, index_path: Path, config: Config) -> BookTree:
    """Build a BookTree whose sections and recipe order come from the INDEX."""
    if not index_path.is_file():
        from docbuilder.ingest.folder_walker import walk_source_folder

        logger.warning("INDEX file not found: %s — falling back to folder walk", index_path)
        return walk_source_folder(root, config)

    sections = read_index(index_path)
    return _build_book_tree(root, sections)
