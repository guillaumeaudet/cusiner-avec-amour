"""INDEX-driven tree: read the INDEX .docx and build an order-faithful BookTree.

The index document drives sections and recipe order instead of the folder
hierarchy. Section headings are 16pt paragraphs; entries are 12pt bold
paragraphs (often numbered "1."). A document title (>=30pt) is skipped, and a
heading with no direct entries ("DESSERTS") is a chapter above the following
headings: it produces no section of its own, but is carried as the ``chapter``
of the sections that follow (divider slides show it above the section name).

Recipe entries are matched to source .docx files by fuzzy title matching
(``title_match``). A recipe file not claimed by any index entry is skipped.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from docx import Document
from docx.oxml.ns import qn

from docbuilder.config import Config
from docbuilder.docx_util import paragraph_mark_size_pt
from docbuilder.ingest.book_tree import BookTree, RecipeStub, Section, chapter_override
from docbuilder.ingest.folder_walker import _is_junk
from docbuilder.ingest.title_match import MIN_SCORE, pair_score
from docbuilder.ir.font_remap import normalize_font_key
from docbuilder.logging import get_logger

logger = get_logger()

_HEADING_PT = 16.0
_DOC_TITLE_PT = 30.0
_NUMBERING_RE = re.compile(r"^\s*\d+\s*[.\)\-]?\s*")


class SectionTitle(NamedTuple):
    """One parsed INDEX section, in document order.

    ``chapter`` is the chapter heading above it ("" when the section
    answers to no chapter) — the most recent heading that carried no
    direct entries. ``entries`` are the entry titles in index order.
    """

    chapter: str
    name: str
    entries: list[str]


@dataclass(frozen=True)
class IndexRun:
    """Formatting of one source run in the INDEX document."""

    text: str
    size_pt: float | None
    bold: bool | None
    italic: bool | None
    color: str | None  # "38761D" hex, or None
    font: str | None


def _doc_default_font(doc: Any) -> str | None:
    """The ``docDefaults`` ``w:rFonts`` font: what an unstyled run renders in.

    Word resolves a run's font through w:rPr → character/paragraph style
    chain → docDefaults; the pptx TOC render has no such machinery (it just
    re-emits the font name we give it), so an unfilled name there falls to
    the deck's theme font — a different look than the source document.
    An ``asciiTheme`` reference is resolved through the package's theme part.
    """
    rfonts = doc.styles.element.find(
        f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}/{qn('w:rFonts')}"
    )
    if rfonts is None:
        return None
    name: str | None = rfonts.get(qn("w:ascii")) or rfonts.get(qn("w:hAnsi"))
    if name:
        return name
    theme_kind: str | None = _THEME_FONT_KIND.get(rfonts.get(qn("w:asciiTheme")) or "")
    if theme_kind is not None:
        name = _theme_font(doc, theme_kind)
        if name:
            return name
    return None


_THEME_FONT_KIND = {
    # asciiTheme values → the theme part's font group that backs Latin text.
    "majorHAnsi": "majorFont",
    "minorHAnsi": "minorFont",
    "majorBidi": "majorFont",
    "minorBidi": "minorFont",
}


def _theme_font(doc: Any, kind: str) -> str | None:
    """The ``<a:latin>`` typeface of ``majorFont``/``minorFont`` in theme1.xml."""
    themes = [p for p in doc.part.package.parts if str(p.partname) == "/word/theme/theme1.xml"]
    if not themes:
        return None
    match = re.search(rf'<a:{kind}>\s*<a:latin typeface="([^"]*)"', themes[0].blob.decode("utf-8"))
    return str(match.group(1)) if match else None


def _paragraph_style_font(paragraph: Any) -> str | None:
    """First font named on the paragraph's style chain (w:pPr → w:rPr)."""
    style = paragraph.style
    seen: set[str] = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        name = style.font.name
        if name:
            return str(name)
        style = style.base_style
    return None


def _effective_run_font(run: Any, paragraph: Any, doc: Any) -> str | None:
    """The font a word processor actually paints this run in: the run's own
    name, else its styles, else the document default. The pptx render sets
    ``font.name`` only when this is non-None, so None must mean "literally
    unstyled" — in practice the source always resolves to a real font
    (docDefaults), and the deck then matches the document's look exactly.
    """
    if run.font.name:
        return str(run.font.name)
    return _paragraph_style_font(paragraph) or _doc_default_font(doc)


def _page_break_position(paragraph: Any) -> str | None:
    """Where this paragraph's explicit page break sits, as the TOC planner
    quarters it: ``"before"`` when the paragraph's first visible text (or,
    for an empty break-paragraph, its mark) falls after a ``w:br
    type="page"`` run — the cursor-then-Ctrl+Enter layout — or ``"after"``
    when visible text precedes the break. ``None`` when the paragraph has
    no explicit break (``w:pageBreakBefore`` is checked separately)."""
    seen_text = False
    for run in paragraph.runs:
        if run.text:
            seen_text = True
        for br in run._r.findall(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                return "after" if seen_text else "before"
    return None


def _pagebreaks_before(paragraph: Any) -> bool:
    """``w:pageBreakBefore`` with its default-on semantics: present and not
    explicitly val=0/false means Word starts this paragraph on a new page."""
    pPr = paragraph._p.pPr
    el = pPr.find(qn("w:pageBreakBefore")) if pPr is not None else None
    return el is not None and el.get(qn("w:val")) not in ("0", "false")


@dataclass(frozen=True)
class LineSpacing:
    """A ``w:spacing`` line rule as the TOC layout and the PPTX render use
    it: ``auto`` multiples the font's own line pitch by ``value``/240;
    ``exact``/``atLeast`` fix the line height at ``value``/20 pt; ``none``
    means single spacing (Word's default when no rule is inherited)."""

    kind: str = "none"  # "auto" | "exact" | "atLeast" | "none"
    value: float | None = None  # 240ths of a line, or twips


@dataclass
class IndexFlowLine:
    """One paragraph of the INDEX document, classified for the TOC render.

    ``kind``: "blank" (no visible text), "title" (document title, >= 30pt),
    "section" (16pt heading), "entry" (a numbered/indented recipe entry) or
    "other" (visible text the index parser ignores — oddball sizes or
    inherited-only formatting). Entry lines carry their ``(section_idx,
    entry_idx)`` position in the parsed section list; unmatched entries have
    no stub counterpart in the tree. ``spacing`` is the paragraph's
    effective line rule (vertical layout must match Word's); ``mark_font``
    is what an unfilled paragraph mark renders in.
    """

    kind: str
    text: str  # raw source text (manual-space indentation preserved)
    runs: tuple[IndexRun, ...]
    mark_size_pt: float
    alignment: Any = None  # docx WD_PARAGRAPH_ALIGNMENT, or None
    spacing: LineSpacing = LineSpacing()
    mark_font: str | None = None
    page_break_before: bool = False  # explicit source break lands before this line
    page_break_after: bool = False  # explicit source break lands after this line
    section_idx: int = -1
    entry_idx: int = -1


def _resolved_spacing(paragraph: Any, doc: Any) -> LineSpacing:
    """Effective ``w:spacing`` line rule: the paragraph's own pPr, then its
    style chain (nearest ancestor first), then docDefaults pPrDefault.
    Before/after spacing is ignored: this INDEX uses blank paragraphs, not
    before/after, for its vertical rhythm."""
    spacing_el = paragraph._p.pPr.find(qn("w:spacing")) if paragraph._p.pPr is not None else None
    if spacing_el is None:
        style = paragraph.style
        seen: set[str] = set()
        while style is not None and style.style_id not in seen:
            seen.add(style.style_id)
            pPr = style.element.find(qn("w:pPr"))
            spacing_el = pPr.find(qn("w:spacing")) if pPr is not None else None
            if spacing_el is not None:
                break
            style = style.base_style
    if spacing_el is None:
        docDefaults = doc.styles.element.find(qn("w:docDefaults"))
        if docDefaults is not None:
            pPrDefault = docDefaults.find(f"{qn('w:pPrDefault')}/{qn('w:pPr')}")
            spacing_el = pPrDefault.find(qn("w:spacing")) if pPrDefault is not None else None
    if spacing_el is None or spacing_el.get(qn("w:line")) is None:
        return LineSpacing()
    rule = spacing_el.get(qn("w:lineRule")) or "auto"
    if rule not in ("auto", "exact", "atLeast"):
        return LineSpacing()
    return LineSpacing(kind=rule, value=float(spacing_el.get(qn("w:line"))))


def read_index_flow(
    path: Path,
    color_remap: dict[str, str] | None = None,
    font_remap: dict[str, str] | None = None,
) -> tuple[list[IndexFlowLine], list[SectionTitle]]:
    """Parse the INDEX .docx into renderable lines plus the section list.

    The section/entry classification replays :func:`read_index` exactly so
    both stay in sync; the lines additionally keep everything needed to
    re-render the page 1:1 (runs, blank-line heights, raw indentation).
    ``color_remap`` (build config) find/replaces run colors on the rendered
    lines, so the TOC matches the remapped provenance colors.
    ``font_remap`` (build config) likewise find/replaces run font names —
    including the paragraph-mark font — so the TOC matches the remapped
    recipe typography.
    """
    doc = Document(str(path))
    remap = color_remap or {}
    font_map = font_remap or {}

    def _run_color(rgb: object) -> str | None:
        if rgb is None:
            return None
        color = str(rgb)
        hex_part = color.strip().lstrip("#").lower()
        if len(hex_part) == 3:
            hex_part = "".join(c * 2 for c in hex_part)
        # IndexRun colors are bare hex (no '#'), like str(rgb).
        return remap.get(f"#{hex_part}", color).lstrip("#")

    def _run_font(name: object) -> str | None:
        """Remap an (already resolved) font name; None passes through."""
        if name is None:
            return None
        return font_map.get(normalize_font_key(str(name)), str(name))

    lines: list[IndexFlowLine] = []
    doc_default_font = _run_font(_doc_default_font(doc))

    sections: list[SectionTitle] = []
    # Per-section entry references: ``(section_key, [(line, entry_idx)])``.
    # ``section_key`` is the IndexFlowLine of the heading, or a fresh sentinel
    # for entries that precede any heading (read_index's "" pseudo-section).
    pending: list[tuple[object, list[tuple[IndexFlowLine, int]]]] = []
    current_key: object | None = None
    current_entries: list[tuple[IndexFlowLine, int]] = []
    # The most recent entry-free heading: the chapter the following sections
    # sit under ("" before any). It persists across sibling sections —
    # BOEUF, PORC... all sit under PLATS PRINCIPAUX — until the next
    # entry-free heading (DESSERTS) replaces it. ``[section_chapters]`` can
    # override it per section when the source groups things wrongly
    # (e.g. BONUS would inherit DESSERTS).
    chapter = ""

    def flush() -> None:
        nonlocal current_key, current_entries, chapter
        if current_key is not None:
            name = _section_name_of(current_key)
            if current_entries:
                titles = [
                    _NUMBERING_RE.sub("", re.sub(r"\s+", " ", line.text).strip())
                    for line, _ in current_entries
                ]
                sections.append(SectionTitle(chapter=chapter, name=name, entries=titles))
                pending.append((current_key, current_entries))
            else:
                # Entry-free heading: a chapter above the sections that
                # follow, and no section of its own.
                chapter = name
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
                    _run_color(run.font.color.rgb)
                    if run.font.color is not None
                    and run.font.color.type is not None
                    and run.font.color.rgb is not None
                    else None
                ),
                font=_run_font(_effective_run_font(run, paragraph, doc)),
            )
            for run in paragraph.runs
        )
        break_pos = _page_break_position(paragraph)
        mark = paragraph_mark_size_pt(paragraph, doc)
        spacing = _resolved_spacing(paragraph, doc)
        text = re.sub(r"\s+", " ", raw).strip()

        if not text:
            lines.append(
                IndexFlowLine(
                    "blank",
                    raw,
                    runs,
                    mark,
                    paragraph.alignment,
                    spacing,
                    doc_default_font,
                    break_pos == "before",
                    break_pos == "after",
                )
            )
            continue

        sizes = [r.size_pt for r in runs if r.text.strip() and r.size_pt is not None]
        size = max(sizes) if sizes else None

        if size is None or size >= _DOC_TITLE_PT or size > _HEADING_PT:
            kind = "title" if size is not None and size >= _DOC_TITLE_PT else "other"
            lines.append(
                IndexFlowLine(
                    kind,
                    raw,
                    runs,
                    mark,
                    paragraph.alignment,
                    spacing,
                    doc_default_font,
                    break_pos == "before",
                    break_pos == "after",
                )
            )
            continue

        if size >= _HEADING_PT:
            line = IndexFlowLine(
                "section",
                raw,
                runs,
                mark,
                paragraph.alignment,
                spacing,
                doc_default_font,
                break_pos == "before" or _pagebreaks_before(paragraph),
                break_pos == "after",
            )
            flush()
            current_key = line
            lines.append(line)
        else:
            line = IndexFlowLine(
                "entry",
                raw,
                runs,
                mark,
                paragraph.alignment,
                spacing,
                doc_default_font,
                break_pos == "before" or _pagebreaks_before(paragraph),
                break_pos == "after",
            )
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


def _build_book_tree(root: Path, sections: list[SectionTitle], config: Config) -> BookTree:
    """Match index entries to files (globally, score-first) and assemble.

    Greedy over all ``(score, stem, entry)`` pairs sorted by score: a file is
    consumed only once; an entry falls back to its next-best candidate when
    an earlier pair was already claimed. Entries with no qualifying match are
    skipped with a WARNING so missing recipes stay visible. ``Chapter_name``
    comes from the parsed section (the most recent entry-free heading),
    overridden by ``[section_chapters]``.
    """
    files = _candidate_files(root)
    stems = {path: unicodedata.normalize("NFC", path.stem) for path in files}

    pairs: list[tuple[float, str, int, int]] = []
    for s_idx, section in enumerate(sections):
        for e_idx, title in enumerate(section.entries):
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
    for s_idx, section in enumerate(sections):
        entries = section.entries
        chapter = chapter_override(section.name, config)
        if chapter is None:
            chapter = section.chapter
        stubs: list[RecipeStub] = []
        entry_stubs: list[RecipeStub | None] = []
        for e_idx in range(len(entries)):
            matched: Path | None = assigned.get((s_idx, e_idx))
            if matched is None:
                logger.warning(
                    "INDEX: no recipe file for '%s' (section %s) — skipped",
                    entries[e_idx],
                    section.name,
                )
                entry_stubs.append(None)
                continue
            stub = RecipeStub(
                recipe_id=stems[matched],
                source_path=matched,
                section_name=section.name,
                is_legacy=_is_legacy(matched),
            )
            stubs.append(stub)
            entry_stubs.append(stub)
        out_sections.append(
            Section(
                name=section.name,
                path=root,
                is_legacy=False,
                chapter_name=chapter,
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
    return _build_book_tree(root, sections, config)
