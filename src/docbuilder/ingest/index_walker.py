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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document

from docbuilder.config import Config
from docbuilder.docx_util import paragraph_mark_size_pt
from docbuilder.ingest.book_tree import BookTree, RecipeStub, Section
from docbuilder.ingest.folder_walker import _is_junk
from docbuilder.ingest.title_match import MIN_SCORE, pair_score
from docbuilder.logging import get_logger

logger = get_logger()

_HEADING_PT = 16.0
_DOC_TITLE_PT = 30.0
_NUMBERING_RE = re.compile(r"^\s*\d+\s*[.\)\-]?\s*")

SectionTitle = tuple[str, list[str]]


@dataclass(frozen=True)
class IndexRun:
    """Formatting of one source run in the INDEX document."""

    text: str
    size_pt: float | None
    bold: bool | None
    italic: bool | None
    color: str | None  # "38761D" hex, or None
    font: str | None


@dataclass
class IndexFlowLine:
    """One paragraph of the INDEX document, classified for the TOC render.

    ``kind``: "blank" (no visible text), "title" (document title, >= 30pt),
    "section" (16pt heading), "entry" (a numbered/indented recipe entry) or
    "other" (visible text the index parser ignores — oddball sizes or
    inherited-only formatting). Entry lines carry their ``(section_idx,
    entry_idx)`` position in the parsed section list; unmatched entries have
    no stub counterpart in the tree.
    """

    kind: str
    text: str  # raw source text (manual-space indentation preserved)
    runs: tuple[IndexRun, ...]
    mark_size_pt: float
    alignment: Any = None  # docx WD_PARAGRAPH_ALIGNMENT, or None
    section_idx: int = -1
    entry_idx: int = -1


def read_index_flow(path: Path) -> tuple[list[IndexFlowLine], list[SectionTitle]]:
    """Parse the INDEX .docx into renderable lines plus the section list.

    The section/entry classification replays :func:`read_index` exactly so
    both stay in sync; the lines additionally keep everything needed to
    re-render the page 1:1 (runs, blank-line heights, raw indentation).
    """
    doc = Document(str(path))
    lines: list[IndexFlowLine] = []

    sections: list[SectionTitle] = []
    # Per-section entry references: ``(section_key, [(line, entry_idx)])``.
    # ``section_key`` is the IndexFlowLine of the heading, or a fresh sentinel
    # for entries that precede any heading (read_index's "" pseudo-section).
    pending: list[tuple[object, list[tuple[IndexFlowLine, int]]]] = []
    current_key: object | None = None
    current_entries: list[tuple[IndexFlowLine, int]] = []

    def flush() -> None:
        nonlocal current_key, current_entries
        if current_key is not None and current_entries:
            name = _section_name_of(current_key)
            titles = [
                _NUMBERING_RE.sub("", re.sub(r"\s+", " ", line.text).strip())
                for line, _ in current_entries
            ]
            sections.append((name, titles))
            pending.append((current_key, current_entries))
        current_key = None
        current_entries = []

    for paragraph in doc.paragraphs:
        raw = paragraph.text
        runs = tuple(
            IndexRun(
                text=run.text,
                size_pt=run.font.size.pt if run.font.size is not None else None,
                bold=run.font.bold,
                italic=run.font.italic,
                color=(
                    str(run.font.color.rgb)
                    if run.font.color is not None
                    and run.font.color.type is not None
                    and run.font.color.rgb is not None
                    else None
                ),
                font=run.font.name,
            )
            for run in paragraph.runs
        )
        mark = paragraph_mark_size_pt(paragraph, doc)
        text = re.sub(r"\s+", " ", raw).strip()

        if not text:
            lines.append(IndexFlowLine("blank", raw, runs, mark, paragraph.alignment))
            continue

        sizes = [r.size_pt for r in runs if r.text.strip() and r.size_pt is not None]
        size = max(sizes) if sizes else None

        if size is None or size >= _DOC_TITLE_PT or size > _HEADING_PT:
            kind = "title" if size is not None and size >= _DOC_TITLE_PT else "other"
            lines.append(IndexFlowLine(kind, raw, runs, mark, paragraph.alignment))
            continue

        if size >= _HEADING_PT:
            line = IndexFlowLine("section", raw, runs, mark, paragraph.alignment)
            flush()
            current_key = line
            lines.append(line)
        else:
            line = IndexFlowLine("entry", raw, runs, mark, paragraph.alignment)
            if current_key is None:
                current_key = object()
            current_entries.append((line, len(current_entries)))
            lines.append(line)
    flush()

    # Tag entry lines with their final (section_idx, entry_idx).
    section_of: dict[int, int] = {}
    for s_idx, (_, entries) in enumerate(pending):
        for line, e_idx in entries:
            section_of[id(line)] = s_idx
            line.entry_idx = e_idx
    for line in lines:
        if line.kind == "entry" and id(line) in section_of:
            line.section_idx = section_of[id(line)]

    return lines, sections


def _section_name_of(key: object) -> str:
    """The section heading text for ``key`` ("" for the pre-heading case)."""
    if isinstance(key, IndexFlowLine):
        return re.sub(r"\s+", " ", key.text).strip()
    return ""


def read_index(path: Path) -> list[SectionTitle]:
    """Parse the INDEX .docx into ordered ``(section, entry_titles)`` pairs.

    Derived from :func:`read_index_flow` so the tree walk and the TOC render
    always classify the document identically.
    """
    _, sections = read_index_flow(path)
    return sections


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
        entry_stubs: list[RecipeStub | None] = []
        for e_idx in range(len(entries)):
            matched: Path | None = assigned.get((s_idx, e_idx))
            if matched is None:
                logger.warning(
                    "INDEX: no recipe file for '%s' (section %s) — skipped",
                    entries[e_idx],
                    name,
                )
                entry_stubs.append(None)
                continue
            stub = RecipeStub(
                recipe_id=stems[matched],
                source_path=matched,
                section_name=name,
                is_legacy=_is_legacy(matched),
            )
            stubs.append(stub)
            entry_stubs.append(stub)
        out_sections.append(
            Section(
                name=name,
                path=root,
                is_legacy=False,
                recipes=stubs,
                entry_stubs=entry_stubs,
            )
        )
    return BookTree(source_root=root, sections=out_sections)


def walk_index(root: Path, index_path: Path, config: Config) -> BookTree:
    """Build a BookTree whose sections and recipe order come from the INDEX."""
    if not index_path.is_file():
        from docbuilder.ingest.folder_walker import walk_source_folder

        logger.warning("INDEX file not found: %s — falling back to folder walk", index_path)
        return walk_source_folder(root, config)

    sections = read_index(index_path)
    return _build_book_tree(root, sections)
