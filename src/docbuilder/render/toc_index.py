"""Source-faithful INDEX-as-TOC pages for the PPTX book (index mode).

In index mode the book's table of contents IS the original ``INDEX .docx``
look: same fonts, sizes and section order, re-flowed onto slides. The
source's colour coding is repurposed: each entry's colour becomes a bullet
of that colour at the start of the row while the item text itself is set to
black. The source's hand-typed indentation (staggered per-line) is levelled
out to real paragraph indents: section headings share one margin, entry rows
hang their bullet left of a common text margin, and the text snaps to that
margin with a left tab — so a wrapped line aligns under the entry text
instead of at the slide edge. The "N." row numbering is dropped and each
entry line that matched a recipe gains its deck page number (also black)
after a right-aligned tab stop. Every entry row renders bold whatever its
source runs' weight: the source's entries are bold, and rows that lost
their bold in a stray edit are normalized so the whole column reads even.
Text wraps short of a reserved right zone,
so even the longest entry leaves the page number clear. No hyperlinks,
matching the printed-book usage. Unmatched entries keep their line but no
page number.
"""

from __future__ import annotations

import math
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
# Textbox default internal insets (lIns/rIns): wrapping happens at the text
# area — the box narrowed by one inset per side — and a:tab positions are
# measured from the text area's left edge.
_TEXT_INSET_IN = 0.1
_TAB_INSET_IN = 0.05  # number tab sits just inside the text area's right edge
# The page-number column's clear zone: text wraps this far short of the
# text area's right edge (marR), so even the longest entry line leaves the
# number room. The number's right tab sits just inside the text area's
# edge — beyond the wrap boundary, in the reserved zone.
_NUMBER_CLEAR_IN = 0.5
# Fixed indent levels (inches): the source's hand-typed staggered indentation
# is levelled to real paragraph indents. Sections sit at one margin; entries
# hang their bullet _ENTRY_HANG_IN left of the entry text margin, and a left
# tab at that margin snaps the text to it — wrapped lines align under the
# entry text whatever the bullet's rendered width.
_SECTION_MARL_IN = 0.8
_ENTRY_MARL_IN = 1.2
_ENTRY_HANG_IN = 0.3
# Entries keep the pointers that structure the book (their source colour):
# the bullet run, then a tab snapping the text to the entry margin.
_ENTRY_BULLET = "\u2022"
_ENTRY_BLACK = "000000"
# Rendered-width calibration: average glyph ≈ 0.62em for the index's
# caps-heavy bold entries, space ≈ 0.3em. Coarse by design — a mixed-case
# Georgia line runs narrower, so estimates err wide (over-reserving vertical
# space, never under-reserving it), and large display sizes come out sane.
_AVG_CHAR_EM = 0.62
_SPACE_EM = 0.3
_ENTRY_NUMBER_RE = re.compile(r"^(\s*)(\d+\s*[.\)\-]?\s*)")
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


def toc_wrap_width_in(box_width_in: float) -> float:
    """Text-area width a TOC textbox of ``box_width_in`` wraps at."""
    return box_width_in - 2 * _TEXT_INSET_IN


def _text_width_in(text: str, size_pt: float) -> float:
    """Estimated rendered width of ``text`` at ``size_pt`` (coarse calibration)."""
    units = text.count(" ") * _SPACE_EM + (len(text) - text.count(" ")) * _AVG_CHAR_EM
    return units * size_pt / 72.0


def _rendered_line_count(line: IndexFlowLine, size_pt: float, wrap_width_in: float) -> int:
    """How many physical lines the entry renders at the text-area width.

    Content is measured after normalization (source whitespace and numbering
    gone — positioning is the paragraph's indent) at that kind's capacity:
    the text area minus its left margin and the number column's clear zone.
    The wrap boundary sits left of the page-number column, so the appended
    number always fits beside the last text line.
    """
    if not line.runs:
        return 1
    if line.kind == "entry":
        capacity = max(1.0, wrap_width_in - _ENTRY_MARL_IN - _NUMBER_CLEAR_IN)
        content = _bulletize_entry_runs(_normalize_entry_runs(line.runs))[1:]
    elif line.kind == "section":
        capacity = max(1.0, wrap_width_in - _SECTION_MARL_IN - _NUMBER_CLEAR_IN)
        content = _uniform_section_indent(line.runs)
    else:
        capacity = max(1.0, wrap_width_in)
        content = line.runs
    if not content:
        return 1
    width = sum(_text_width_in(spec.text, spec.size_pt or size_pt) for spec in content)
    return max(1, math.ceil(width / capacity - 1e-9))


def line_height_pt(line: IndexFlowLine, wrap_width_in: float | None = None) -> float:
    """Rendered height of one index line: largest explicit run size, else the
    paragraph-mark size for blank/inherited lines. ``wrap_width_in`` (the
    text-area width) folds wrapping in: a line whose estimated width exceeds
    its kind's capacity renders on extra lines."""
    sizes = [r.size_pt for r in line.runs if r.size_pt is not None]
    size = max(sizes) if sizes else line.mark_size_pt
    if wrap_width_in is None:
        return size * _LEADING
    return _rendered_line_count(line, size, wrap_width_in) * size * _LEADING


def plan_index_pages(
    lines: list[IndexFlowLine],
    usable_height_pt: float,
    wrap_width_in: float | None = None,
) -> list[list[IndexFlowLine]]:
    """Flow the index lines onto pages, breaking when the next line no longer
    fits. The source document is itself one long flow, so no keep-together
    blocks: faithful spacing, our own page breaks. ``wrap_width_in`` (the
    text-area width) makes long lines' wrapping count toward the budget;
    without it every line is budgeted as a single rendered line."""
    pages: list[list[IndexFlowLine]] = []
    current: list[IndexFlowLine] = []
    used = 0.0
    for line in lines:
        height = line_height_pt(line, wrap_width_in)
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
    # Tab stops are measured from the text area's left edge. The number's
    # stop sits just inside the text area's edge — beyond the wrap boundary,
    # which marR pulls further left — so text can never reach the number.
    tab_pos = Inches(width - 2 * _TEXT_INSET_IN - _TAB_INSET_IN)
    align_map = {
        WD_PARAGRAPH_ALIGNMENT.CENTER: PP_ALIGN.CENTER,
        WD_PARAGRAPH_ALIGNMENT.RIGHT: PP_ALIGN.RIGHT,
        WD_PARAGRAPH_ALIGNMENT.JUSTIFY: PP_ALIGN.JUSTIFY,
    }

    for page_lines in pages:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = box.text_frame
        # Long entries wrap inside the box instead of running through the
        # page number at the right tab stop.
        tf.word_wrap = True
        for idx, line in enumerate(page_lines):
            paragraph = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            if line.alignment is not None:
                target = align_map.get(line.alignment)
                if target is not None:
                    paragraph.alignment = target
            _pour_runs(paragraph, line)
            _apply_indent(paragraph, line)
            number = page_numbers.get((line.section_idx, line.entry_idx))
            if line.kind == "entry" and number is not None:
                _append_number(paragraph, line, number, int(tab_pos))


def _set_indent(paragraph: Any, marl_in: float, hang_in: float, marr_in: float = 0.0) -> None:
    """Real paragraph indents: wrapped lines align at ``marl_in``, the first
    line starts ``hang_in`` further left (the entry's bullet zone), and text
    wraps ``marr_in`` short of the text area's right edge (the page-number
    column's clear zone)."""
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(int(marl_in * 914400)))
    pPr.set("indent", str(int(-hang_in * 914400)))
    if marr_in:
        pPr.set("marR", str(int(marr_in * 914400)))


def _apply_indent(paragraph: Any, line: IndexFlowLine) -> None:
    """Give the line its levelled indent and, for entries, the left tab that
    snaps the text from the hung bullet to the entry text margin — so a
    wrapped line aligns under the entry text instead of at the slide edge.
    Both levels reserve the number column's clear zone on the right."""
    if line.kind == "section":
        _set_indent(paragraph, _SECTION_MARL_IN, 0.0, _NUMBER_CLEAR_IN)
    elif line.kind == "entry":
        _set_indent(paragraph, _ENTRY_MARL_IN, _ENTRY_HANG_IN, _NUMBER_CLEAR_IN)
        _add_tab(paragraph, int(_ENTRY_MARL_IN * 914400), algn="l")


def _normalize_entry_runs(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Level an entry row: drop the source's "N." numbering AND its
    hand-typed leading whitespace. Multi-run styling after the removed span
    is untouched; positioning is the paragraph's own hanging indent.
    """
    raw = "".join(spec.text for spec in runs)
    match = _ENTRY_NUMBER_RE.match(raw)
    number_start, number_end = (match.start(2), match.end(2)) if match is not None else (0, 0)
    # Leading whitespace plus the number are removed (they may span several
    # runs).
    spans = [(0, len(raw) - len(raw.lstrip(" ")))]
    if number_end:
        spans.append((number_start, number_end))

    out: list[IndexRun] = []
    pos = 0
    for spec in runs:
        start, end = pos, pos + len(spec.text)
        pos = end
        fragment_start = start
        kept = ""
        for lo, hi in sorted(spans):
            if end <= lo or fragment_start >= hi:
                continue
            overlap_lo = max(fragment_start, lo)
            overlap_hi = min(end, hi)
            if overlap_lo < overlap_hi:
                kept += spec.text[fragment_start - start : overlap_lo - start]
                fragment_start = overlap_hi
        if fragment_start < end:
            kept += spec.text[fragment_start - start :]
        if kept:
            out.append(replace(spec, text=kept))
    return tuple(out)


def _uniform_section_indent(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Drop a section heading's hand-typed leading whitespace; the
    paragraph's own indent (marL) positions it. Title text and any styling
    after the whitespace are untouched.
    """
    raw = "".join(spec.text for spec in runs)
    leading = len(raw) - len(raw.lstrip(" "))
    if not leading:
        return runs
    out: list[IndexRun] = []
    pos = 0
    for spec in runs:
        start, end = pos, pos + len(spec.text)
        pos = end
        if end <= leading:
            continue  # entirely whitespace: drop
        text = spec.text[max(0, leading - start) :]
        if text:
            out.append(replace(spec, text=text))
    return tuple(out)


def _bulletize_entry_runs(
    runs: tuple[IndexRun, ...],
) -> tuple[IndexRun, ...]:
    """Turn an entry's source colour into a coloured bullet and black text.

    Runs must already be normalized (whitespace and "N." numbering gone).
    The bullet run ends with a tab: a left tab stop at the entry text margin
    snaps the text to exactly where wrapped lines align, whatever the
    bullet's rendered width. The line's colour is the first explicit colour
    found; the bullet inherits the first content run's font, and every row
    renders bold — the source's entries are bold, and rows that lost their
    bold in a stray edit are normalized (even a run that says bold=False),
    so the column reads even. The item text (and the page number appended
    later) goes black.
    """
    if not runs:
        return runs
    color = next((spec.color for spec in runs if spec.color is not None), None)
    bullet = replace(runs[0], text=_ENTRY_BULLET + "\t", color=color, bold=True)

    out: list[IndexRun] = []
    for i, spec in enumerate(runs):
        text = spec.text.lstrip(" ") if i == 0 else spec.text
        if text:
            out.append(replace(spec, text=text, color=_ENTRY_BLACK, bold=True))
    return (bullet, *out)


def _pour_runs(paragraph: Any, line: IndexFlowLine) -> None:
    """Copy the source line's runs (fonts, sizes, weights); entries get the
    bullet+black pattern, sections their whitespace dropped (positioning is
    the paragraph's own indent, applied by ``_apply_indent``)."""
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


def _line_text_size_pt(line: IndexFlowLine, /) -> float:
    """Size the page number renders at: the line's visible-text size.

    Mirrors ``read_index_flow``'s classification: the largest explicit size
    among runs with visible text, else the paragraph-mark size. Blank runs —
    layout relics such as the source's hand-typed indent stored as an all-space
    run at another size — carry no item text and must not size the number,
    or one number towers over an otherwise even column.
    """
    sizes = [r.size_pt for r in line.runs if r.size_pt is not None and r.text.strip()]
    return max(sizes) if sizes else line.mark_size_pt


def _append_number(paragraph: Any, line: IndexFlowLine, number: int, tab_pos_emu: int) -> None:
    """Right-tab plus the deck page number, bold and black like every entry
    row, matching the recoloured item text. The size is the entry's
    visible-text size (``_line_text_size_pt``), not the line's tallest run:
    blank spacing runs must not inflate the number."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    _add_tab(paragraph, tab_pos_emu, algn="r")
    run = paragraph.add_run()
    run.text = f"\t{number}"
    font = run.font
    font.size = Pt(_line_text_size_pt(line))
    font.bold = True
    styled = next((spec for spec in reversed(line.runs) if spec.text.strip()), None)
    if styled is not None:
        if styled.font is not None:
            font.name = styled.font
        if styled.italic is not None:
            font.italic = styled.italic
        font.color.rgb = RGBColor.from_string(_ENTRY_BLACK)  # type: ignore[no-untyped-call]


def _add_tab(paragraph: Any, pos_emu: int, algn: str) -> None:
    """Append a tab stop at ``pos_emu`` to the paragraph's tab list.

    Stops must be appended in ascending position order (callers do: the
    entry's left snap tab at its margin, then the page number's right tab
    further right). ``a:tabLst`` must precede ``a:defRPr`` / ``a:extLst`` in
    the ``a:pPr`` child order.
    """
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls, qn

    pPr = paragraph._p.get_or_add_pPr()
    tab_lst = pPr.find(qn("a:tabLst"))
    if tab_lst is None:
        tab_lst = parse_xml(f"<a:tabLst {nsdecls('a')}/>")
        anchor = pPr.find(qn("a:defRPr"))
        if anchor is not None:
            anchor.addprevious(tab_lst)
        else:
            pPr.append(tab_lst)
    tab_lst.append(
        parse_xml(f'<a:tab {nsdecls("a")} pos="{pos_emu}" algn="{algn}" leader="none"/>')
    )
