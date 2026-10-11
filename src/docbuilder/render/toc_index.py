"""Source-faithful INDEX-as-TOC pages for the PPTX book (index mode).

In index mode the book's table of contents IS the original ``INDEX .docx``
look: same fonts, sizes and section order, re-flowed onto slides. The
source's colour coding is repurposed: each entry's colour becomes a bullet
of that colour at the start of the row while the item text itself is set to
black. The source's hand-typed indentation (staggered per-line) is levelled
out: section headings share one indent, entry rows a common deeper one; the
"N." row numbering is dropped and each entry line that matched a recipe
gains its deck page number (also black) after a right-aligned tab stop. No
hyperlinks, matching the printed-book usage. Unmatched entries keep their
line but no page number.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

from docbuilder.ingest.index_walker import IndexFlowLine, IndexRun
from docbuilder.logging import get_logger

if TYPE_CHECKING:
    from pptx.presentation import Presentation

_LEADING = 1.2  # PowerPoint renders ~1.2x the font size per line
_TAB_INSET_IN = 0.05  # number tab sits just inside the box's right edge
_ENTRY_NUMBER_RE = re.compile(r"^(\s*)(\d+\s*[.\)\-]?\s*)")
# The source's section headings and entry rows carry hand-typed leading
# spaces that vary wildly (sections 6–38, entries 0–38), so rows sit
# staggered. Every heading is re-indented to one fixed level (12 spaces at
# 16pt, ~1.2in — clear of entry indents yet safe for the longest title) and
# every entry row to one deeper fixed level (18 spaces at 12pt, ~1.3in).
_SECTION_INDENT_SPACES = 12
_ENTRY_INDENT_SPACES = 18
# Entries keep the pointers that structure the book (their source colour)
# but recolour the text itself: colour is carried by the prefix bullet.
_ENTRY_BULLET = "\u2022 "
_ENTRY_BLACK = "000000"

logger = get_logger()


def read_source_margins(path: Any) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) page margins in inches from the index .docx."""
    doc = Document(str(path))
    section = doc.sections[0]

    def _in(value: Any) -> float:
        return float(value.inches) if value is not None else 0.0

    return (
        _in(section.left_margin),
        _in(section.top_margin),
        _in(section.right_margin),
        _in(section.bottom_margin),
    )


def line_height_pt(line: IndexFlowLine) -> float:
    """Rendered height of one index line: largest explicit run size, else the
    paragraph-mark size for blank/inherited lines."""
    sizes = [r.size_pt for r in line.runs if r.size_pt is not None]
    size = max(sizes) if sizes else line.mark_size_pt
    return size * _LEADING


def plan_index_pages(
    lines: list[IndexFlowLine], usable_height_pt: float
) -> list[list[IndexFlowLine]]:
    """Flow the index lines onto pages, breaking when the next line no longer
    fits. The source document is itself one long flow, so no keep-together
    blocks: faithful spacing, our own page breaks."""
    pages: list[list[IndexFlowLine]] = []
    current: list[IndexFlowLine] = []
    used = 0.0
    for line in lines:
        height = line_height_pt(line)
        if current and used + height > usable_height_pt:
            pages.append(current)
            current = []
            used = 0.0
        current.append(line)
        used += height
    if current or not pages:
        pages.append(current)
    return pages


def render_index_toc_pages(
    prs: Presentation,
    pages: list[list[IndexFlowLine]],
    box_in: tuple[float, float, float, float],
    page_numbers: dict[tuple[int, int], int],
) -> None:
    """One slide per planned page, poured with the source-styled paragraphs.

    ``box_in`` is ``(left, top, width, height)`` in inches, taken from the
    index document's own page margins. ``page_numbers`` maps
    ``(section_idx, entry_idx)`` to the 1-based deck page of the recipe.
    """
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches

    left, top, width, height = box_in
    tab_pos = Inches(width - _TAB_INSET_IN)
    align_map = {
        WD_PARAGRAPH_ALIGNMENT.CENTER: PP_ALIGN.CENTER,
        WD_PARAGRAPH_ALIGNMENT.RIGHT: PP_ALIGN.RIGHT,
        WD_PARAGRAPH_ALIGNMENT.JUSTIFY: PP_ALIGN.JUSTIFY,
    }

    for page_lines in pages:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(
            Inches(left), Inches(top), Inches(width), Inches(height)
        )
        tf = box.text_frame
        tf.word_wrap = False
        for idx, line in enumerate(page_lines):
            paragraph = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            if line.alignment is not None:
                target = align_map.get(line.alignment)
                if target is not None:
                    paragraph.alignment = target
            _pour_runs(paragraph, line)
            number = page_numbers.get((line.section_idx, line.entry_idx))
            if line.kind == "entry" and number is not None:
                _append_number(paragraph, line, number, int(tab_pos))


def _normalize_entry_runs(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Level an entry row: drop the source's "N." numbering AND its
    hand-typed leading whitespace, then indent to one uniform level deeper
    than the section headings. Multi-run styling after the removed span is
    untouched.
    """
    raw = "".join(spec.text for spec in runs)
    match = _ENTRY_NUMBER_RE.match(raw)
    number_start, number_end = (
        (match.start(2), match.end(2)) if match is not None else (0, 0)
    )
    # Leading whitespace plus the number are removed (they may span several
    # runs); the uniform indent is inserted before the first kept character.
    spans = [(0, len(raw) - len(raw.lstrip(" ")))]
    if number_end:
        spans.append((number_start, number_end))

    out: list[IndexRun] = []
    indent_placed = False
    pos = 0
    for spec in runs:
        start, end = pos, pos + len(spec.text)
        pos = end
        kept = ""
        fragment_start = start
        for lo, hi in sorted(spans):
            if fragment_start >= hi:
                pass  # span already passed
            if end <= lo or fragment_start >= hi:
                continue
            overlap_lo = max(fragment_start, lo)
            overlap_hi = min(end, hi)
            if overlap_lo < overlap_hi:
                kept += spec.text[fragment_start - start: overlap_lo - start]
                fragment_start = overlap_hi
        if fragment_start < end:
            kept += spec.text[fragment_start - start:]
        if kept and not indent_placed:
            out.append(replace(spec, text=" " * _ENTRY_INDENT_SPACES + kept))
            indent_placed = True
        elif kept:
            out.append(replace(spec, text=kept))
    if not indent_placed and runs:
        out.append(replace(runs[0], text=" " * _ENTRY_INDENT_SPACES))
    return tuple(out)


def _uniform_section_indent(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Re-indent a section heading to one uniform level.

    The hand-typed leading whitespace is replaced by a fixed space run; the
    title text and any styling after it are untouched.
    """
    raw = "".join(spec.text for spec in runs)
    leading = len(raw) - len(raw.lstrip(" "))
    if leading == _SECTION_INDENT_SPACES:
        return runs
    out: list[IndexRun] = []
    indent_placed = False
    pos = 0
    for spec in runs:
        start, end = pos, pos + len(spec.text)
        pos = end
        if end <= leading:
            continue  # entirely whitespace: drop
        text = spec.text[max(0, leading - start):]
        if text and not indent_placed:
            text = " " * _SECTION_INDENT_SPACES + text
            indent_placed = True
        if text:
            out.append(replace(spec, text=text))
    if not indent_placed and runs:
        out.append(replace(runs[0], text=" " * _SECTION_INDENT_SPACES))
    return tuple(out)


def _bulletize_entry_runs(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Turn an entry's source colour into a coloured bullet and black text.

    Runs must already be normalized (uniform indent collapsed into the first
    content run, "N." numbering gone). The line's colour is the first
    explicit colour found; the bullet inherits the first content run's font
    and weight, the item text (and the page number appended later) goes
    black.
    """
    color = next((spec.color for spec in runs if spec.color is not None), None)
    head = runs[0].text
    split = len(head) - len(head.lstrip(" "))
    bullet = replace(
        runs[0], text=" " * split + _ENTRY_BULLET, color=color
    )

    out: list[IndexRun] = []
    for spec in runs:
        text = spec.text.lstrip(" ") if spec is runs[0] else spec.text
        if text:
            out.append(replace(spec, text=text, color=_ENTRY_BLACK))
    return (bullet, *out)


def _pour_runs(paragraph: Any, line: IndexFlowLine) -> None:
    """Copy the source line's runs (fonts, sizes, weights); entries get the
    bullet+black pattern, sections the uniform indent."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    if not line.runs:
        paragraph.font.size = Pt(line.mark_size_pt)
        return
    specs = line.runs
    if line.kind == "entry":
        specs = _bulletize_entry_runs(_normalize_entry_runs(specs))
    elif line.kind == "section":
        specs = _uniform_section_indent(specs)
    for spec in specs:
        run = paragraph.add_run()
        run.text = spec.text
        font = run.font
        if spec.size_pt is not None:
            font.size = Pt(spec.size_pt)
        if spec.font is not None:
            font.name = spec.font
        if spec.bold is not None:
            font.bold = spec.bold
        if spec.italic is not None:
            font.italic = spec.italic
        if spec.color is not None:
            font.color.rgb = RGBColor.from_string(spec.color)  # type: ignore[no-untyped-call]


def _append_number(
    paragraph: Any, line: IndexFlowLine, number: int, tab_pos_emu: int
) -> None:
    """Right-tab plus the deck page number, set in the entry's font/weight
    but black, matching the recoloured item text."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    _add_right_tab(paragraph, tab_pos_emu)
    run = paragraph.add_run()
    run.text = f"\t{number}"
    font = run.font
    font.size = Pt(line_height_pt(line) / _LEADING)
    styled = next(
        (spec for spec in reversed(line.runs) if spec.text.strip()), None
    )
    if styled is not None:
        if styled.font is not None:
            font.name = styled.font
        if styled.bold is not None:
            font.bold = styled.bold
        if styled.italic is not None:
            font.italic = styled.italic
        font.color.rgb = RGBColor.from_string(_ENTRY_BLACK)  # type: ignore[no-untyped-call]


def _add_right_tab(paragraph: Any, pos_emu: int) -> None:
    """Add a right-aligned (non-leading) tab stop at ``pos_emu``."""
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls, qn

    pPr = paragraph._p.get_or_add_pPr()
    tab_lst = pPr.find(qn("a:tabLst"))
    if tab_lst is None:
        tab_lst = parse_xml(
            f'<a:tabLst {nsdecls("a")}><a:tab pos="{pos_emu}" algn="r" leader="none"/></a:tabLst>'
        )
        anchor = pPr.find(qn("a:defRPr"))
        if anchor is not None:
            anchor.addprevious(tab_lst)
        else:
            pPr.append(tab_lst)
