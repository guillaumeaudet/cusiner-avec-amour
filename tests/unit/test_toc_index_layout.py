"""Unit tests: index-mode TOC wrapping and page budget.

Long INDEX entries must wrap inside the TOC text area instead of running
through the page number at the right tab stop — and the planner must count
those extra rendered lines in its vertical budget.
"""

from docbuilder.ingest.index_walker import IndexFlowLine, IndexRun
from docbuilder.render.toc_index import (
    _AVG_CHAR_EM,
    _ENTRY_MARL_IN,
    _NUMBER_CLEAR_IN,
    line_height_pt,
    plan_index_pages,
    toc_wrap_width_in,
)

# The build box for an index .docx with 1" side margins on an 8.5" page:
# 6.5" box, 6.3" text area. Entry text renders right of its 1.6" margin and
# wraps short of the 0.5" number-column zone.
BOX_W = 6.5
WRAP_W = toc_wrap_width_in(BOX_W)
CAPACITY = WRAP_W - _ENTRY_MARL_IN - _NUMBER_CLEAR_IN

_ENTRY_PT = 12.0
_ENTRY_LINE_PT = _ENTRY_PT * 1.2


def _entry(text: str, size_pt: float = _ENTRY_PT) -> IndexFlowLine:
    """A single-run entry line (no spaces, so width == chars × 0.62em)."""
    return IndexFlowLine(
        "entry",
        text,
        (IndexRun(text, size_pt, True, None, None, None),),
        size_pt,
    )


def _chars_for_width(width_in: float, size_pt: float = _ENTRY_PT) -> int:
    """Non-space char count whose estimated width is ``width_in``."""
    return round(width_in * 72.0 / (size_pt * _AVG_CHAR_EM))


def test_short_lines_keep_single_line_height() -> None:
    line = _entry("POULET RÔTI")
    assert line_height_pt(line) == _ENTRY_LINE_PT
    assert line_height_pt(line, WRAP_W) == _ENTRY_LINE_PT


def test_long_entry_counts_wrapped_lines() -> None:
    # Wide enough for two physical lines inside the capacity.
    line = _entry("T" * _chars_for_width(2 * CAPACITY - 1.0))
    assert line_height_pt(line, WRAP_W) == 2 * _ENTRY_LINE_PT


def test_entry_at_capacity_is_one_line() -> None:
    # A line filled nearly to the capacity still counts once: the number
    # column's clear zone is structural (marR), not estimated, so the number
    # fits beside even the longest line.
    line = _entry("T" * _chars_for_width(CAPACITY - 0.2))
    assert line_height_pt(line, WRAP_W) == _ENTRY_LINE_PT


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
    assert line_height_pt(line, WRAP_W) == _ENTRY_LINE_PT


def test_blank_line_keeps_mark_size_height() -> None:
    line = IndexFlowLine("blank", "", (), 14.0)
    assert line_height_pt(line) == 14.0 * 1.2
    assert line_height_pt(line, WRAP_W) == 14.0 * 1.2


def test_wrapping_counts_toward_page_budget() -> None:
    # Four 2-line entries after a section heading: at the single-line
    # estimate they share one page; with wrapping they need two.
    lines = [
        _entry("SECTION", 16.0),
        *(_entry("T" * _chars_for_width(CAPACITY + 1.0)) for _ in range(4)),
    ]
    single_line_budget = 16.0 * 1.2 + 4 * _ENTRY_LINE_PT
    assert len(plan_index_pages(lines, single_line_budget)) == 1
    pages = plan_index_pages(lines, single_line_budget, wrap_width_in=WRAP_W)
    assert len(pages) == 2
    assert pages[0] == lines[:3]
    assert pages[1] == lines[3:]
