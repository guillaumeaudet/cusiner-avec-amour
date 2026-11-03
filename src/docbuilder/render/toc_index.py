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

VERTICAL MODEL (page breaks match the source document): every line's
height is Word's — max ascent + max descent across the line's runs (each
run's own font raises its ascent/descent, measured at build time in em
fractions by :mod:`docbuilder.text_metrics`), else the paragraph mark's
size — multiplied by the paragraph's effective line rule (auto multiples,
exact/atLeast twips, inherited pPr → style chain → docDefaults). The deck
paragraphs carry the same rule, so PowerPoint lays the reflowed column out
with the source's spacing too. Planning uses the source's own page box
(page size and margins), one Word page per slide, so slides break at the
same entries the document does.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import TYPE_CHECKING, Callable, Any

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn

from docbuilder.ingest.index_walker import IndexFlowLine, IndexRun
from docbuilder.logging import get_logger
from docbuilder.text_metrics import font_ascent_descent_em

if TYPE_CHECKING:
    from pptx.presentation import Presentation

# A font-metrics provider: font name → (ascent, descent) in em fractions.
# The injected default measures real fonts; tests pin flat tables to stay
# hermetic and platform-independent.
FontPairEm = Callable[[str | None], tuple[float, float]]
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


def read_source_page_box(path: Any) -> tuple[float, float, float, float, float, float]:
    """The index .docx's own page geometry in inches:
    ``(page_width, page_height, left, top, right, bottom)`` margins. The TOC
    flows into this box so slides break where the document's pages do."""
    doc = Document(str(path))
    section = doc.sections[0]
    sectPr = section._sectPr
    pgSz = sectPr.find(qn("w:pgSz"))
    pgMar = sectPr.find(qn("w:pgMar"))
    return (
        _pg_dim_in(pgSz, "w:w"),
        _pg_dim_in(pgSz, "w:h"),
        _pg_dim_in(pgMar, "w:left"),
        _pg_dim_in(pgMar, "w:top"),
        _pg_dim_in(pgMar, "w:right"),
        _pg_dim_in(pgMar, "w:bottom"),
    )


_MEASURE_IN = re.compile(r"^\s*([+-]?[0-9]+(?:\.[0-9]*)?)\s*(mm|cm|in|pt|pc|pi)\s*$")
_MEASURE_EM = {"mm": 36000, "cm": 360000, "in": 914400, "pt": 12700, "pc": 152400, "pi": 152400}


def _pg_dim_in(pgEl: Any, attr_val: str) -> float:
    """One ``pgSz``/``pgMar`` dimension in inches, tolerant of non-integer
    twip text ('1440.0000000000002') and universal measures ('1in', '2cm').

    python-docx's typed attributes parse these strictly (``int(str_value)``)
    and crash on the stray-float margins some editors leave in the file, so
    the raw attribute is read directly; a missing attribute falls back to a
    0 margin (python-docx's own default)."""
    if pgEl is None:
        return 0.0
    raw = pgEl.get(qn(attr_val))
    if raw is None:
        return 0.0
    try:
        return float(raw) / 1440.0  # twips → inches
    except ValueError:
        pass
    match = _MEASURE_IN.match(raw)
    if match is None:
        logger.warning("INDEX page geometry attribute %s=%r is unusable; assuming 0", attr_val, raw)
        return 0.0
    return float(match.group(1)) * _MEASURE_EM[match.group(2)] / 914400.0


def toc_wrap_width_in(box_width_in: float) -> float:
    """Text-area width a TOC textbox of ``box_width_in`` wraps at."""
    return box_width_in - 2 * _TEXT_INSET_IN


def _text_width_in(text: str, size_pt: float) -> float:
    """Estimated rendered width of ``text`` at ``size_pt`` (coarse calibration)."""
    units = text.count(" ") * _SPACE_EM + (len(text) - text.count(" ")) * _AVG_CHAR_EM
    return units * size_pt / 72.0


def _rendered_line_count(
    line: IndexFlowLine,
    wrap_width_in: float,
) -> int:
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
    sizes = [r.size_pt for r in content if r.text.strip() and r.size_pt is not None]
    dominant = max(sizes) if sizes else line.mark_size_pt
    width = sum(_text_width_in(spec.text, spec.size_pt or dominant) for spec in content)
    return max(1, math.ceil(width / capacity - 1e-9))


def _line_base_height_pt(line: IndexFlowLine, pair_em: FontPairEm) -> float:
    """Word's single-line height for this line: max ascent + max descent
    across the line's sized runs (each run's own font measures the em pair;
    Word takes the maxima separately, not the tallest run's pair), else the
    paragraph mark's size raised in its mark font. Runs with inherited sizes
    are covered by that mark: the inherited size IS the document default
    the mark falls back to, so the contribution would be identical."""
    ascents: list[float] = []
    descents: list[float] = []
    for run in line.runs:
        if run.text == "" or run.size_pt is None:
            continue
        asc, des = pair_em(run.font)
        ascents.append(asc * run.size_pt)
        descents.append(des * run.size_pt)
    if ascents:
        return max(ascents) + max(descents)
    asc, des = pair_em(line.mark_font)
    return line.mark_size_pt * (asc + des)


def line_height_pt(
    line: IndexFlowLine,
    wrap_width_in: float | None = None,
    /,
    *,
    pair_em: FontPairEm = font_ascent_descent_em,
) -> float:
    """Rendered height of one index line under the paragraph's line rule:
    max ascent + max descent (single line), multiplied by an auto rule's
    multiple / fixed at an exact-or-atLeast rule's twips height.
    ``wrap_width_in`` (the text-area width) folds wrapping in: a line whose
    estimated width exceeds its kind's capacity renders on extra lines,
    each ``height`` tall."""
    base = _line_base_height_pt(line, pair_em)
    spacing = line.spacing
    if spacing.kind == "exact":
        base = (spacing.value or 0.0) / 20.0
    elif spacing.kind == "atLeast":
        base = max(base, (spacing.value or 0.0) / 20.0)
    if spacing.kind != "auto" or spacing.value is None:
        height = base
    else:
        height = base * spacing.value / 240.0
    if wrap_width_in is None:
        return height
    return _rendered_line_count(line, wrap_width_in) * height


def plan_index_pages(
    lines: list[IndexFlowLine],
    usable_height_pt: float,
    wrap_width_in: float | None = None,
    *,
    pair_em: FontPairEm = font_ascent_descent_em,
) -> list[list[IndexFlowLine]]:
    """Flow the index lines onto pages, breaking when the next line no longer
    fits, or where the source carries an explicit page break: with manual
    breaks pinned at Word's own auto-break positions, slides break at
    exactly the document's boundaries and no height-estimate drift can move
    a section across one. ``wrap_width_in`` (the text-area width) makes long
    lines' wrapping count toward the budget; without it every line is
    budgeted as a single rendered line."""
    pages: list[list[IndexFlowLine]] = []
    current: list[IndexFlowLine] = []
    used = 0.0
    forced_break = False  # the previous line ends with a manual page break
    for line in lines:
        height = line_height_pt(line, wrap_width_in, pair_em=pair_em)
        overflow = current and used + height > usable_height_pt
        if current and (overflow or line.page_break_before or forced_break):
            pages.append(current)
            current = []
            used = 0.0
        current.append(line)
        used += height
        forced_break = line.page_break_after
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
            _apply_line_spacing(paragraph, line)
            _pour_runs(paragraph, line)
            _apply_indent(paragraph, line)
            number = page_numbers.get((line.section_idx, line.entry_idx))
            if line.kind == "entry" and number is not None:
                _append_number(paragraph, line, number, int(tab_pos))


def _apply_line_spacing(paragraph: Any, line: IndexFlowLine) -> None:
    """Give the deck paragraph the source's own line rule (already resolved
    per line by the walker): auto rules become PowerPoint multiples, exact /
    atLeast twips rules become a fixed pt height. ``none`` leaves the deck
    default (single) — Word's implied rule is the same."""
    from pptx.util import Pt

    if line.spacing.kind == "auto" and line.spacing.value is not None:
        paragraph.line_spacing = line.spacing.value / 240.0
    elif line.spacing.kind in ("exact", "atLeast") and line.spacing.value is not None:
        paragraph.line_spacing = Pt(line.spacing.value / 20.0)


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
        # Empty paragraphs render their paragraph mark in a deck-default
        # font whose pitch differs: name the mark font so PowerPoint's own
        # line height matches the plan (Word's mark renders the same).
        if line.mark_font:
            paragraph.font.name = line.mark_font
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
