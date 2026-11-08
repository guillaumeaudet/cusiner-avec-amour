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

TWO-COLUMN COMPACT MODE (``[toc] two_column = true``): the flow re-packs
into full-height columns, two per slide, with the indent geometry narrowed
to the column's width (:data:`_TWO_COLUMN_GEOMETRY`) and a small budget
safety factor (:func:`TWO_COLUMN_SAFETY`) so a mis-estimated wrap cannot
spill a column out of the page. The source's title line(s) are pulled out
of the flow (:func:`split_header_lines`) and pour full-width above the
first slide's columns. The source's blank spacer lines are dropped and its
manual page breaks ignored — they encode the source's hand-set pagination,
meaningless once the column re-flows — so slides break where the height
estimate says a column is full, not where the document's pages did. A
section heading never ends a column alone. Page numbering is unaffected:
one deck page per *slide*, exactly as before.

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
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Callable, Any

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

from docbuilder.docx_util import pg_dim_in, section_page_box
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
# The number's right tab sits flush with the text area's right edge — the
# Word/PowerPoint TOC convention (a page number right-aligned at the right
# margin). Going *past* that edge is not a leaver: tab stops beyond the text
# area either collapse or wrap the number onto its own line.
_TAB_INSET_IN = 0.0
# The page-number column's clear zone: text wraps this far short of the
# text area's right edge (marR). With PowerPoint's clamp (right tab lands on
# the right indent), this same value also IS the number column's width: the
# number's right edge sits marR short of the text area's edge, and the air
# between a line's last word and the number is what remains inside the
# reserve beyond the number itself (up to 3 digits ≈ 0.23" at 10pt).
_NUMBER_CLEAR_IN = 0.45
# Fixed indent levels (inches): the source's hand-typed staggered indentation
# is levelled to real paragraph indents. Sections sit at one margin; entries
# hang their bullet _ENTRY_HANG_IN left of the entry text margin, and a left
# tab at that margin snaps the text to it — wrapped lines align under the
# entry text whatever the bullet's rendered width.
_SECTION_MARL_IN = 0.8
_ENTRY_MARL_IN = 1.2
_ENTRY_HANG_IN = 0.3  # Entries keep the pointers that structure the book (their source colour):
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


@dataclass(frozen=True)
class _Geometry:
    """The indent geometry a wrap estimate, a plan and the rendered
    paragraphs must share: section/entry left margins, the entry bullet's
    hang, and the page-number column's clear zone (inches). Single-column
    mode reproduces the source document's geometry; two-column mode narrows
    it to the half-width column so entries don't wrap away the density."""

    section_marl_in: float
    entry_marl_in: float
    entry_hang_in: float
    number_clear_in: float
    # Space before a section heading (pt): in the tight compact columns the
    # heading needs a visible pause above it, so the plan must carry it too.
    section_gap_pt: float = 0.0
    # And after it: the pause between the heading and its first entry.
    section_after_pt: float = 0.0
    # Wrap-estimate glyph width (em per char): the fixture constants are
    # calibrated for the source's Georgia; a font remap to Arial bold caps
    # runs wider, so a geometry may plan with a wider figure —
    # over-anticipating wraps beats spilling a column out of the page.
    char_em: float = _AVG_CHAR_EM


# Single-column (source-faithful) geometry: the fixture constants.
_SOURCE_GEOMETRY = _Geometry(_SECTION_MARL_IN, _ENTRY_MARL_IN, _ENTRY_HANG_IN, _NUMBER_CLEAR_IN)
# Georgia-caps vs Arial-bold-caps: the compact columns plan with the wider
# glyph (fit through ``_Geometry.char_em``).
_TWO_COLUMN_CHAR_EM = 0.70
# Breathing room in compact mode: space before each section heading, and the
# gap between the full-width title header and the columns under it. The two
# heading pauses re-partition a fixed heading total — before 8 / after 6 —
# because the forced chapter pages have almost no slack: more space ANYWHERE
# would spill lines across the (deliberate) page boundaries. The planner
# carries the same pauses, so the plan cannot drift from the render.
_TWO_COLUMN_SECTION_GAP_PT = 8.0
# And just after each heading: the pause between it and its first entry.
_TWO_COLUMN_SECTION_AFTER_PT = 6.0
# PowerPoint (verified against a real export) clamps a right-tab stop to the
# paragraph's right indent: the number's right edge lands exactly on the wrap
# boundary (textarea - marR), never on the tab's own position. So marR plays
# two roles: it is both the wrap reserve AND the number column's position.
# The user's lever trio: entries sit closer to the left (marL), the number
# column hugs further right (smaller marR), and the whole thing keeps an air
# gap from the wrap boundary for typical line ends.
_TWO_COLUMN_GEOMETRY = _Geometry(
    0.2,
    0.3,
    0.15,
    0.4,
    _TWO_COLUMN_SECTION_GAP_PT,
    _TWO_COLUMN_SECTION_AFTER_PT,
    _TWO_COLUMN_CHAR_EM,
)
TWO_COLUMN_HEADER_GAP_PT = 18.0
# The gutter between the two TOC columns on one slide.
_TWO_COLUMN_GUTTER_IN = 0.15
# Column-budget safety factor. Wrap widths are a *coarse* 0.62em-per-glyph
# estimate calibrated for the source's Georgia; after a font remap to Arial
# bold — wider caps — a line planned as one physical line sometimes renders
# as two, which the fixed-height column cannot absorb. Reserving headroom
# for a few mis-estimated wraps keeps the column inside the page box: an
# underestimated budget costs only a column break, an overestimated one
# spills lines outside the printable area.
TWO_COLUMN_SAFETY = 0.95
# Bottom clearance: the slide's page-number callout sits below the columns;
# a full-height column ends right above it and reads cramped. The compact
# columns stop this much short of the page box's bottom margin — the plan
# and the render must both carry it.
TWO_COLUMN_BOTTOM_CLEAR_IN = 0.35
# Entry text size: the TOC's recipe rows read — and pack — better a couple
# of points under the source's 12pt. Applied to entry lines only (sections
# and the title keep the source's sizes) before planning, so the plan and
# the render see the same geometry.
TWO_COLUMN_ENTRY_FONT_SHRINK_PT = 2.0


def split_header_lines(
    lines: list[IndexFlowLine],
) -> tuple[list[IndexFlowLine], list[IndexFlowLine]]:
    """The flow's leading title line(s) (kind ``'title'``) and the rest.

    The title is poured above the two columns, spanning the full box width,
    not sunk into the first column.
    """
    header: list[IndexFlowLine] = []
    for line in lines:
        if line.kind != "title":
            break
        header.append(line)
    return header, lines[len(header) :]


def override_line_fonts(
    lines: list[IndexFlowLine],
    title_font: str | None = None,
    section_font: str | None = None,
    doc_title_font: str | None = None,
) -> list[IndexFlowLine]:
    """``[toc]`` font-family overrides for the TOC's chrome lines.

    ``title_font`` renames the font of every run on ``kind='title'`` lines
    (the full-width header poured above the columns); ``doc_title_font``
    targets the same lines but wins when both are set — a separate lever for
    the document title ("INDEX DES RECETTES") itself. ``section_font`` does
    the same for ``kind='section'`` headings. Each line's paragraph-mark font
    is renamed too — empty runs and line heights render in it, so a mark in
    the old face would skew the vertical model. ``None`` (any argument)
    leaves that kind untouched, and entries/blanks/``other`` lines always
    keep their source fonts. New line instances carry the renamed fonts, so
    a height estimate and a render poured from the result agree: callers
    must plan *and* render from the returned flow.
    """
    wanted: dict[str, str] = {}
    title = doc_title_font or title_font
    if title:
        wanted["title"] = title
    if section_font:
        wanted["section"] = section_font
    if not wanted:
        return lines
    flow: list[IndexFlowLine] = []
    for line in lines:
        font = wanted.get(line.kind)
        if font is None:
            flow.append(line)
            continue
        runs = tuple(replace(run, font=font) if run.font != font else run for run in line.runs)
        flow.append(replace(line, runs=runs, mark_font=font))
    return flow


def shrink_entry_fonts(lines: list[IndexFlowLine], amount_pt: float, /) -> list[IndexFlowLine]:
    """Compact-mode text sizing: each entry line's runs drop ``amount_pt``.

    The TOC's recipe rows read — and pack — better slightly smaller;
    sections and titles keep the source's sizes. New line instances carry
    the shrunk sizes, so a height estimate and a render poured from the
    result agree: callers must plan *and* render from the returned flow.
    """
    flow: list[IndexFlowLine] = []
    for line in lines:
        if line.kind != "entry":
            flow.append(line)
            continue
        runs = tuple(
            replace(run, size_pt=(run.size_pt - amount_pt) if run.size_pt is not None else None)
            for run in line.runs
        )
        mark = line.mark_size_pt - amount_pt
        flow.append(replace(line, runs=runs, mark_size_pt=mark))
    return flow


def two_column_box(box_w_in: float) -> tuple[float, float]:
    """``(column_width, gutter)`` for the two TOC columns sharing a
    ``box_w_in`` wide text area."""
    return (box_w_in - _TWO_COLUMN_GUTTER_IN) / 2, _TWO_COLUMN_GUTTER_IN


def read_source_page_box(path: Any) -> tuple[float, float, float, float, float, float]:
    """The index .docx's own page geometry in inches:
    ``(page_width, page_height, left, top, right, bottom)`` margins. The TOC
    flows into this box so slides break where the document's pages do."""
    doc = Document(str(path))
    return section_page_box(doc.sections[0])


def _pg_dim_in(pgEl: Any, attr_val: str) -> float:
    """Deprecated alias kept for external callers: see
    :func:`docbuilder.docx_util.pg_dim_in`."""
    return pg_dim_in(pgEl, attr_val)


def toc_wrap_width_in(box_width_in: float) -> float:
    """Text-area width a TOC textbox of ``box_width_in`` wraps at."""
    return box_width_in - 2 * _TEXT_INSET_IN


def _text_width_in(text: str, size_pt: float, /, char_em: float = _AVG_CHAR_EM) -> float:
    """Estimated rendered width of ``text`` at ``size_pt`` (coarse calibration)."""
    units = text.count(" ") * _SPACE_EM + (len(text) - text.count(" ")) * char_em
    return units * size_pt / 72.0


def _rendered_line_count(
    line: IndexFlowLine,
    wrap_width_in: float,
    geometry: _Geometry = _SOURCE_GEOMETRY,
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
        capacity = max(1.0, wrap_width_in - geometry.entry_marl_in - geometry.number_clear_in)
        content = _bulletize_entry_runs(_normalize_entry_runs(line.runs))[1:]
    elif line.kind == "section":
        capacity = max(1.0, wrap_width_in - geometry.section_marl_in - geometry.number_clear_in)
        content = _uniform_section_indent(line.runs)
    else:
        capacity = max(1.0, wrap_width_in)
        content = line.runs
    if not content:
        return 1
    sizes = [r.size_pt for r in content if r.text.strip() and r.size_pt is not None]
    dominant = max(sizes) if sizes else line.mark_size_pt
    width = sum(
        _text_width_in(spec.text, spec.size_pt or dominant, geometry.char_em) for spec in content
    )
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
    geometry: _Geometry = _SOURCE_GEOMETRY,
) -> float:
    """Rendered height of one index line under the paragraph's line rule:
    max ascent + max descent (single line), multiplied by an auto rule's
    multiple / fixed at an exact-or-atLeast rule's twips height.
    ``wrap_width_in`` (the text-area width) folds wrapping in: a line whose
    estimated width exceeds its kind's capacity renders on extra lines,
    each ``height`` tall. ``geometry`` supplies that capacity's indents —
    the planner, the renderer and the wrap estimate must share it."""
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
        if line.kind == "section":
            height += geometry.section_gap_pt + geometry.section_after_pt
        return height
    height = _rendered_line_count(line, wrap_width_in, geometry) * height
    if line.kind == "section":
        height += geometry.section_gap_pt + geometry.section_after_pt
    return height


def plan_index_pages(
    lines: list[IndexFlowLine],
    usable_height_pt: float,
    wrap_width_in: float | None = None,
    *,
    pair_em: FontPairEm = font_ascent_descent_em,
    geometry: _Geometry = _SOURCE_GEOMETRY,
) -> list[list[IndexFlowLine]]:
    """Flow the index lines onto pages, breaking when the next line no longer
    fits, or where the source carries an explicit page break: with manual
    breaks pinned at Word's own auto-break positions, slides break at
    exactly the document's boundaries and no height-estimate drift can move
    a section across one. ``wrap_width_in`` (the text-area width) makes long
    lines' wrapping count toward the budget; without it every line is
    budgeted as a single rendered line. ``geometry`` supplies the wrap
    capacity's indents."""
    pages: list[list[IndexFlowLine]] = []
    current: list[IndexFlowLine] = []
    used = 0.0
    forced_break = False  # the previous line ends with a manual page break
    for line in lines:
        height = line_height_pt(line, wrap_width_in, pair_em=pair_em, geometry=geometry)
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


def plan_two_column_pages(
    lines: list[IndexFlowLine],
    column_usable_pt: float,
    column_wrap_width_in: float,
    /,
    *,
    pair_em: FontPairEm = font_ascent_descent_em,
    first_column_usable_pt: float | None = None,
    break_before: frozenset[str] = frozenset(),
) -> list[tuple[list[IndexFlowLine], list[IndexFlowLine]]]:
    """Flow the index lines into full-height columns packed two per slide.

    Compact mode (``[toc] two_column = true``): the source's blank spacer
    lines are dropped — they only separated the document's hand-set column —
    and its manual page breaks are ignored: a forced break encodes where the
    paper page ended, which a re-flowed half-width column abandons.
    ``column_usable_pt`` is each column's height budget and
    ``column_wrap_width_in`` its text-area width; both must come from the
    :func:`two_column_box` geometry so the plan matches the render.
    ``first_column_usable_pt`` shrinks the *first page's* two columns — the
    budget already paid for the title the renderer pours above them.

    A section heading never ends a column alone: if its first entry would
    not fit under it, the heading moves to the next column with the entry.
    Section headings named in ``break_before`` (via :func:`break_before_set`)
    force a page boundary instead — a page may then end early, pared short
    of a full column.
    Returns ``[(left_lines, right_lines), ...]``; the last page's right
    column is empty when the column count is odd.
    """
    flow: list[IndexFlowLine] = []
    for line in lines:
        if line.kind == "blank":
            continue  # the source's blank spacers set its hand-set column
        if line.page_break_before or line.page_break_after:
            # Manual breaks pin the document's own page layout, which a
            # re-flowed half-width column abandons.
            line = replace(line, page_break_before=False, page_break_after=False)
        flow.append(line)
    columns = _pack_columns(
        flow,
        column_usable_pt,
        column_wrap_width_in,
        pair_em=pair_em,
        first_usable_pt=first_column_usable_pt,
        break_before=break_before,
    )
    pages: list[tuple[list[IndexFlowLine], list[IndexFlowLine]]] = []
    for i in range(0, len(columns), 2):
        left = columns[i]
        right = columns[i + 1] if i + 1 < len(columns) else []
        pages.append((left, right))
    return pages


def _pack_columns(
    flow: list[IndexFlowLine],
    usable_pt: float,
    wrap_width_in: float,
    /,
    *,
    pair_em: FontPairEm,
    first_usable_pt: float | None = None,
    break_before: frozenset[str] = frozenset(),
) -> list[list[IndexFlowLine]]:
    """Fill consecutive columns to ``usable_pt`` with the flowing lines.

    ``first_usable_pt`` shrinks the first page's two columns (the title
    renders above them). The budget is plain overflow, plus a
    keep-with-next rule: a section heading is placed only where room remains
    for its first entry too, so a heading never strands at a column's end (a
    heading-plus-entry pair taller than a whole column cannot be honored and
    splits). A heading named in ``break_before`` (normalized) forces a
    *page* boundary: the pair closes right there — an odd column count pads
    with an empty filler so the heading opens the next page's left column."""

    def _height(line: IndexFlowLine) -> float:
        return line_height_pt(line, wrap_width_in, pair_em=pair_em, geometry=_TWO_COLUMN_GEOMETRY)

    columns: list[list[IndexFlowLine]] = []
    current: list[IndexFlowLine] = []
    used = 0.0
    for i, line in enumerate(flow):
        # The first page's columns carry the shrunk budget for their whole
        # extent — the title renders above them.
        budget = (
            first_usable_pt if (first_usable_pt is not None and len(columns) < 2) else usable_pt
        )
        height = _height(line)
        break_first = bool(current) and used + height > budget
        forced_page = False
        if line.kind == "section" and _normalize_section_name(line.text) in break_before:
            # A named heading starts a fresh page: anything packed after it
            # belongs to the next slide pair.
            break_first = bool(current)
            forced_page = break_first
        elif not break_first and line.kind == "section":
            next_line = flow[i + 1] if i + 1 < len(flow) else None
            if next_line is not None and next_line.kind == "entry":
                with_next = height + _height(next_line)
                if with_next <= budget and used + with_next > budget:
                    break_first = bool(current)
        if break_first:
            columns.append(current)
            current = []
            used = 0.0
            if forced_page and len(columns) % 2 == 1:
                # The heading would open on a right-hand column: pad the
                # pair with an empty filler so it opens a fresh *left*.
                columns.append([])
        current.append(line)
        used += height
    if current or not columns:
        columns.append(current)
    return columns


def _normalize_section_name(text: str) -> str:
    """The heading's match key: trimmed, case-folded (config names are
    compared loosely — "Desserts" matches the source's "DESSERTS")."""
    return text.strip().casefold()


def break_before_set(names: list[str], /) -> frozenset[str]:
    """Normalize the configured section names for :func:`_pack_columns`."""
    return frozenset(name for name in (_normalize_section_name(n) for n in names) if name)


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
    from pptx.util import Inches

    left, top, width, height = box_in
    for page_lines in pages:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = box.text_frame
        # Long entries wrap inside the box instead of running through the
        # page number at the right tab stop.
        tf.word_wrap = True
        _pour_column(tf, page_lines, width, page_numbers, geometry=_SOURCE_GEOMETRY)


def render_two_column_toc_pages(
    prs: Presentation,
    pages: list[tuple[list[IndexFlowLine], list[IndexFlowLine]]],
    box_in: tuple[float, float, float, float],
    page_numbers: dict[tuple[int, int], int],
    header_lines: list[IndexFlowLine] | None = None,
    header_height_pt: float = 0.0,
) -> None:
    """One slide per planned two-column page: a full-height column box per
    half of the TOC text area (:func:`two_column_box`), each poured with its
    share of the re-flowed lines. ``pages`` comes from
    :func:`plan_two_column_pages`; ``box_in`` and ``page_numbers`` mean the
    single-column renderer's ``(left, top, w, h)`` box and ``(section_idx,
    entry_idx)`` → deck page map. ``header_lines`` (the title
    :func:`split_header_lines` pulled out of the flow, ``header_height_pt``
    its planned height) pour into a full-width box spanning both columns at
    the top of the *first* slide — the plan shrank that page's columns by
    the same height.
    """
    from pptx.util import Inches

    left, top, width, height = box_in
    col_w, gutter = two_column_box(width)
    header_h_in = header_height_pt / 72.0
    header_gap_in = TWO_COLUMN_HEADER_GAP_PT / 72.0
    bottom_clear_in = TWO_COLUMN_BOTTOM_CLEAR_IN
    for p_idx, (left_lines, right_lines) in enumerate(pages):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        first_page_header = p_idx == 0 and header_lines
        if first_page_header:
            header = slide.shapes.add_textbox(
                Inches(left), Inches(top), Inches(width), Inches(header_h_in)
            )
            header.text_frame.word_wrap = True
            _pour_column(
                header.text_frame, header_lines, width, page_numbers, geometry=_SOURCE_GEOMETRY
            )
        col_top = top + (header_h_in if first_page_header else 0.0)
        col_height = height - (header_h_in if first_page_header else 0.0)
        # Every page's columns stop short of the page-number callout.
        col_height -= bottom_clear_in
        if first_page_header:
            # The title needs air: the columns start below a small gap.
            col_top += header_gap_in
            col_height -= header_gap_in
        for offset, column_lines in ((0.0, left_lines), (col_w + gutter, right_lines)):
            if not column_lines:
                continue  # an odd final column leaves the right half empty
            col = slide.shapes.add_textbox(
                Inches(left + offset), Inches(col_top), Inches(col_w), Inches(col_height)
            )
            tf = col.text_frame
            # Long entries wrap inside the column instead of running through
            # the page number at the column's right tab stop.
            tf.word_wrap = True
            _pour_column(tf, column_lines, col_w, page_numbers, geometry=_TWO_COLUMN_GEOMETRY)


def _pour_column(
    tf: Any,
    lines: list[IndexFlowLine],
    box_width_in: float,
    page_numbers: dict[tuple[int, int], int],
    /,
    *,
    geometry: _Geometry,
) -> None:
    """Write ``lines`` into a column's text frame, one paragraph per line,
    with the geometry's indents and — for entries — the page number after a
    right tab just inside the column box's right edge."""
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    align_map = {
        WD_PARAGRAPH_ALIGNMENT.CENTER: PP_ALIGN.CENTER,
        WD_PARAGRAPH_ALIGNMENT.RIGHT: PP_ALIGN.RIGHT,
        WD_PARAGRAPH_ALIGNMENT.JUSTIFY: PP_ALIGN.JUSTIFY,
    }
    # Tab stops are measured from the text area's left edge. The number's
    # stop sits just inside the text area's edge — beyond the wrap boundary,
    # which marR pulls further left — so text can never reach the number.
    tab_pos = Inches(box_width_in - 2 * _TEXT_INSET_IN - _TAB_INSET_IN)
    for idx, line in enumerate(lines):
        paragraph = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        if line.alignment is not None:
            target = align_map.get(line.alignment)
            if target is not None:
                paragraph.alignment = target
        _apply_line_spacing(paragraph, line)
        if line.kind == "section" and geometry.section_gap_pt:
            paragraph.space_before = Pt(geometry.section_gap_pt)
        if line.kind == "section" and geometry.section_after_pt:
            paragraph.space_after = Pt(geometry.section_after_pt)
        _pour_runs(paragraph, line)
        _apply_indent(paragraph, line, geometry)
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


def _apply_indent(
    paragraph: Any, line: IndexFlowLine, geometry: _Geometry = _SOURCE_GEOMETRY
) -> None:
    """Give the line its levelled indent and, for entries, the left tab that
    snaps the text from the hung bullet to the entry text margin — so a
    wrapped line aligns under the entry text instead of at the slide edge.
    Both levels reserve the number column's clear zone on the right."""
    if line.kind == "section":
        _set_indent(paragraph, geometry.section_marl_in, 0.0, geometry.number_clear_in)
    elif line.kind == "entry":
        _set_indent(
            paragraph,
            geometry.entry_marl_in,
            geometry.entry_hang_in,
            geometry.number_clear_in,
        )
        _add_tab(paragraph, int(geometry.entry_marl_in * 914400), algn="l")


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
    # Leading whitespace — spaces OR hand-typed tabs ("  \\t\\t  2. BROWNIES")
    # — plus the number are removed (they may span several runs).
    spans = [(0, len(raw) - len(raw.lstrip(" \t")))]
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
    """Drop a section heading's hand-typed leading whitespace — spaces and
    tabs; some headings indent with one, some with the other ("  \\tBRUNCH"
    vs "  LÉGUMES") — so they level onto the paragraph's own indent (marL)
    identically. Title text and any styling after the whitespace are
    untouched.
    """
    raw = "".join(spec.text for spec in runs)
    leading = len(raw) - len(raw.lstrip(" \t"))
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
