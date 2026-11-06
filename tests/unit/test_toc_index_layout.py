"""Unit tests: index-mode TOC wrapping and page budget.

Long INDEX entries must wrap inside the TOC text area instead of running
through the page number at the right tab stop — and the planner must count
those extra rendered lines in its vertical budget. Line heights follow the
source document: max ascent + max descent in the runs' real fonts, times
the paragraph's line rule — so every test pins a flat metrics table
(ascent + descent = 1.0 em for every font) and stays hermetic.
"""

from dataclasses import replace

from docbuilder.ingest.index_walker import IndexFlowLine, IndexRun, LineSpacing
from docbuilder.render.toc_index import (
    _AVG_CHAR_EM,
    _ENTRY_MARL_IN,
    _NUMBER_CLEAR_IN,
    _TWO_COLUMN_GEOMETRY,
    break_before_set,
    plan_index_pages,
    plan_two_column_pages,
    line_height_pt,
    split_header_lines,
    toc_wrap_width_in,
    two_column_box,
)

# The build box for an index .docx with 1" side margins on an A4 page:
# 6.27" box, ~6.07" text area. Entry text renders right of its 1.6" margin
# and wraps short of the 0.5" number-column zone.
BOX_W = 6.27
WRAP_W = toc_wrap_width_in(BOX_W)
CAPACITY = WRAP_W - _ENTRY_MARL_IN - _NUMBER_CLEAR_IN

_ENTRY_PT = 12.0


def _flat(name: str | None) -> tuple[float, float]:
    """Every font pitches 1.0 em (ascent .5 + descent .5): height == size."""
    return (0.5, 0.5)


def _entry(
    text: str,
    size_pt: float = _ENTRY_PT,
    spacing: LineSpacing | None = None,
) -> IndexFlowLine:
    """A single-run entry line (no spaces, so width == chars × 0.62em)."""
    return IndexFlowLine(
        "entry",
        text,
        (IndexRun(text, size_pt, True, None, None, None),),
        size_pt,
        None,
        spacing or LineSpacing(),
    )


def _section(text: str) -> IndexFlowLine:
    """A single-run 16pt section heading (a `section`, not an entry)."""
    return IndexFlowLine("section", text, (IndexRun(text, 16.0, True, None, None, None),), 16.0)


def _chars_for_width(width_in: float, size_pt: float = _ENTRY_PT) -> int:
    """Non-space char count whose estimated width is ``width_in``."""
    return round(width_in * 72.0 / (size_pt * _AVG_CHAR_EM))


def test_short_lines_keep_single_line_height() -> None:
    line = _entry("POULET RÔTI")
    assert line_height_pt(line, pair_em=_flat) == _ENTRY_PT
    assert line_height_pt(line, WRAP_W, pair_em=_flat) == _ENTRY_PT


def test_line_height_uses_the_runs_own_fonts() -> None:
    # Tallest-run pitch: a 16pt Georgia run raises the line, whatever its
    # neighbors, through its own font's metrics (same font, size dominates).
    line = IndexFlowLine(
        "other",
        "SECTION",
        (
            IndexRun("SECTION", 16.0, None, None, None, "Georgia"),
            IndexRun("  ", 12.0, True, None, None, "Georgia"),
        ),
        11.0,
        None,
        LineSpacing(),
    )
    real = {"Georgia": (0.89, 0.246), None: (0.9, 0.25)}

    def _real(name: str | None) -> tuple[float, float]:
        return real[name if name in real else None]

    assert abs(line_height_pt(line, pair_em=_real) - 16.0 * 1.136) < 1e-9


def test_auto_rule_multiplies_the_single_line() -> None:
    # The source document's rule: line=276 lineRule=auto → 1.15 lines.
    line = _entry("POULET RÔTI", spacing=LineSpacing("auto", 276.0))
    assert abs(line_height_pt(line, pair_em=_flat) - _ENTRY_PT * 1.15) < 1e-9


def test_exact_rule_pins_the_height() -> None:
    line = _entry("POULET RÔTI", spacing=LineSpacing("exact", 380.0))
    assert line_height_pt(line, pair_em=_flat) == 19.0


def test_at_least_rule_keeps_the_taller_height() -> None:
    tall = _entry("POULET RÔTI", spacing=LineSpacing("atLeast", 380.0))
    short = _entry("POULET", spacing=LineSpacing("atLeast", 100.0))
    assert line_height_pt(tall, pair_em=_flat) == 19.0
    assert line_height_pt(short, pair_em=_flat) == 12.0


def test_blank_line_pitch_used_the_mark_fixture() -> None:
    line = IndexFlowLine("blank", "", (), 14.0)
    assert line_height_pt(line, pair_em=_flat) == 14.0
    assert line_height_pt(line, WRAP_W, pair_em=_flat) == 14.0


def test_blank_line_height_follows_its_mark_font() -> None:
    # A blank paragraph's mark renders in the document default font: its
    # pitch — not a flat fallback — sets the line height.
    line = IndexFlowLine("blank", "", (), 12.0, None, LineSpacing(), "Arial")
    real = {"Arial": (0.905, 0.212), None: (0.9, 0.25)}

    def _real(name: str | None) -> tuple[float, float]:
        return real[name if name in real else None]

    assert abs(line_height_pt(line, pair_em=_real) - 12.0 * 1.117) < 1e-6


def test_long_entry_counts_wrapped_lines() -> None:
    # Wide enough for two physical lines inside the capacity.
    line = _entry("T" * _chars_for_width(2 * CAPACITY - 1.0))
    assert line_height_pt(line, WRAP_W, pair_em=_flat) == 2 * _ENTRY_PT


def test_entry_at_capacity_is_one_line() -> None:
    # A line filled nearly to the capacity still counts once: the number
    # column's clear zone is structural (marR), not estimated, so the number
    # fits beside even the longest line.
    line = _entry("T" * _chars_for_width(CAPACITY - 0.2))
    assert line_height_pt(line, WRAP_W, pair_em=_flat) == _ENTRY_PT


def test_entry_width_measured_after_normalization() -> None:
    # The source's hand-typed indent and "N." numbering are not rendered
    # (positioning is the paragraph's indent): only the title's width counts.
    raw = " " * 100 + "1. " + "T" * 10
    line = IndexFlowLine(
        "entry",
        raw,
        (IndexRun(raw, _ENTRY_PT, True, None, None, None),),
        _ENTRY_PT,
    )
    assert len(raw) > _chars_for_width(CAPACITY)  # raw text alone would wrap
    assert line_height_pt(line, WRAP_W, pair_em=_flat) == _ENTRY_PT


def test_explicit_page_break_starts_a_new_page() -> None:
    """A manual break in the source pins the page boundary exactly: no
    height-estimate drift can pull the next section back onto the full
    page. Supports both Word insertion forms — a ``w:br type=page`` run
    before the line's text, and a ``w:pageBreakBefore`` paragraph property."""
    lines = [_entry("ENTRY 1"), _entry("SECTION BOEUF", 16.0), _entry("ENTRY 2")]
    # Simulate the walker's detection on either form:
    lines[1].page_break_before = True
    pages = plan_index_pages(lines, 10_000.0, pair_em=_flat)  # budget fits all
    assert len(pages) == 2
    assert pages[0] == [lines[0]]
    assert pages[1] == lines[1:]

    # ...and the run-with-trailing-break form: "after" breaks the next line.
    lines2 = [_entry("ENTRY 1"), _entry("ENTRY 2"), _entry("SECTION", 16.0)]
    lines2[1].page_break_after = True
    pages2 = plan_index_pages(lines2, 10_000.0, pair_em=_flat)
    assert len(pages2) == 2
    assert pages2[0] == lines2[:2]
    assert pages2[1] == [lines2[2]]


def test_wrapping_counts_toward_page_budget() -> None:
    # Four 2-line entries after a section heading: at the single-line
    # estimate they share one page; with wrapping they need two.
    lines = [
        _entry("SECTION", 16.0),
        *(_entry("T" * _chars_for_width(CAPACITY + 1.0)) for _ in range(4)),
    ]
    single_line_budget = 16.0 + 4 * _ENTRY_PT
    assert len(plan_index_pages(lines, single_line_budget, pair_em=_flat)) == 1
    pages = plan_index_pages(lines, single_line_budget, wrap_width_in=WRAP_W, pair_em=_flat)
    assert len(pages) == 2
    assert pages[0] == lines[:3]
    assert pages[1] == lines[3:]


# --- Two-column compact mode ---------------------------------------------

COL_W = two_column_box(BOX_W)[0]  # half the TOC area, minus the gutter
COL_WRAP_W = toc_wrap_width_in(COL_W)
COL_CAPACITY = (
    COL_WRAP_W - _TWO_COLUMN_GEOMETRY.entry_marl_in - _TWO_COLUMN_GEOMETRY.number_clear_in
)


def test_two_column_box_halves_the_area_around_the_gutter() -> None:
    col_w, gutter = two_column_box(BOX_W)
    assert 2 * col_w + gutter == BOX_W
    assert col_w < BOX_W / 2  # the gutter leaves a visible seam


def test_compact_wrap_capacity_uses_the_narrow_geometry() -> None:
    # The compact geometry's smaller margins give a wider text capacity per
    # column than the source's 1.2" entry margin would; the capacity counts
    # the compact estimate's wider Arial-bold glyphs (char_em).
    chars = int((COL_CAPACITY - 0.2) * 72.0 / (_ENTRY_PT * _TWO_COLUMN_GEOMETRY.char_em))
    line = _entry("T" * chars)
    assert (
        line_height_pt(line, COL_WRAP_W, pair_em=_flat, geometry=_TWO_COLUMN_GEOMETRY) == _ENTRY_PT
    )
    # At the source geometry's margins the same text would wrap.
    assert line_height_pt(line, COL_WRAP_W, pair_em=_flat) == 2 * _ENTRY_PT


def test_two_column_planner_groups_columns_in_pairs() -> None:
    # 60pt of column budget holds five 12pt lines; eleven entries then pack
    # into columns of 5, 5 and 1, paired two per slide — the lone third
    # column pairs with an empty right column.
    lines = [_entry("T" * 5) for _ in range(11)]
    pages = plan_two_column_pages(lines, 60.0, COL_WRAP_W, pair_em=_flat)
    assert pages == [
        (lines[:5], lines[5:10]),
        (lines[10:], []),
    ]


def test_two_column_planner_drops_blanks_and_forced_breaks() -> None:
    """Blank spacers and the source's manual page breaks encode the
    document's hand-set pagination; a re-flowed column ignores both."""
    blank = IndexFlowLine("blank", "", (), 12.0)
    blank.page_break_before = True
    entry = _entry("T" * 5)
    section = _section("SECTION")
    lines = [blank, blank, section, blank, entry, blank]
    for line in (section, entry):
        line.page_break_after = True
    pages = plan_two_column_pages(lines, 10_000.0, COL_WRAP_W, pair_em=_flat)
    # The flags themselves are ignored, so the plan carries stripped copies.
    assert pages == [
        (
            [
                replace(section, page_break_after=False),
                replace(entry, page_break_after=False),
            ],
            [],
        )
    ]


# A section heading's compact rendered height: 16pt of text + the pauses
# before and after it (the plan and render carry both).
SECTION_TOTAL = 16.0 + (_TWO_COLUMN_GEOMETRY.section_gap_pt + _TWO_COLUMN_GEOMETRY.section_after_pt)


def test_section_heading_moves_with_its_first_entry() -> None:
    # Two entries (24pt) fill the column before the heading; the
    # heading+entry pair still fits a fresh column (budget = 24 + part of
    # the pair), so both start the next column instead of splitting the
    # heading — the move only triggers while room remains for neither.
    entries = [_entry("T" * 5) for _ in range(2)]
    section = _section("SECTION")
    first_entry = _entry("T" * 5)
    lines = [*entries, section, first_entry]
    pages = plan_two_column_pages(lines, 24.0 + SECTION_TOTAL + 6.0, COL_WRAP_W, pair_em=_flat)
    assert pages == [(entries, [section, first_entry])]


def test_section_heading_stays_when_its_entry_fits() -> None:
    # Heading plus its first entry share the remaining budget: no move.
    entries = [_entry("T" * 5) for _ in range(2)]  # 24pt
    section = _section("SECTION")  # 16pt + the compact section gap
    first_entry = _entry("T" * 5)  # 24 + 16 + gap + 12 = exactly the budget
    lines = [*entries, section, first_entry]
    pages = plan_two_column_pages(lines, 24.0 + SECTION_TOTAL + 12.0, COL_WRAP_W, pair_em=_flat)
    assert pages == [(lines, [])]


def test_split_header_lines_lifts_leading_titles() -> None:
    title = IndexFlowLine(
        "title",
        "INDEX DES RECETTES",
        (IndexRun("INDEX DES RECETTES", 32.0, True, None, None, None),),
        32.0,
    )
    entry = _entry("T" * 5)
    section = _section("SECTION")
    header, flow = split_header_lines([title, entry, section])
    assert header == [title]
    assert flow == [entry, section]
    # A title bounded by other lines is *not* split out mid-flow.
    header_mid, flow_mid = split_header_lines([entry, title])
    assert header_mid == []
    assert flow_mid == [entry, title]


def test_break_before_starts_a_fresh_page() -> None:
    # A section named in break_before closes the page at its column: the
    # first column ends after two entries and — the heading would otherwise
    # open on a right (odd) column — an empty filler keeps the pairing, so
    # the section opens the NEXT page's left column. The budget there holds
    # the heading + first entry pair but not a second entry: plain overflow
    # splits the remaining entries across the right column.
    entries_a = [_entry("T" * 5) for _ in range(2)]
    section_b = _section("SECTION B")
    entries_b = [_entry("T" * 5) for _ in range(3)]
    lines = [*entries_a, section_b, *entries_b]
    pages = plan_two_column_pages(
        lines,
        16.0
        + _TWO_COLUMN_GEOMETRY.section_gap_pt
        + _TWO_COLUMN_GEOMETRY.section_after_pt
        + 12.0
        + 6.0,  # pair fits, a 3rd doesn't
        COL_WRAP_W,
        pair_em=_flat,
        break_before=break_before_set(["SECTION B"]),
    )
    assert pages == [(entries_a, []), ([section_b, entries_b[0]], entries_b[1:])]


def test_first_column_budget_shrinks_first_page_only() -> None:
    # The title pours above the first page's columns, so they budget for
    # it: 48pt instead of 60pt packs four 12pt lines each; later columns
    # keep the full budget.
    lines = [_entry("T" * 5) for _ in range(11)]
    pages = plan_two_column_pages(
        lines, 60.0, COL_WRAP_W, pair_em=_flat, first_column_usable_pt=48.0
    )
    assert pages == [
        (lines[:4], lines[4:8]),
        (lines[8:], []),
    ]
