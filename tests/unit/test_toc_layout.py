"""Unit tests: TOC pagination planner."""

from docbuilder.render.toc import (
    _TOC_BOTTOM_IN,
    _TOC_TOP_IN,
    _toc_line_height_pt,
    _toc_title_height_pt,
    plan_toc_pages,
)

SLIDE_H = 11.0


def _usable_pt() -> float:
    return (SLIDE_H - _TOC_TOP_IN - _TOC_BOTTOM_IN) * 72


def _flat_lines(sections: list[tuple[str, int]]) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    for name, count in sections:
        lines.append((0, name))
        lines.extend((1, f"{name} recette {i}") for i in range(count))
    return lines


def _page_budget_ok(pages: list[list[tuple[int, str]]]) -> bool:
    return all(
        _toc_title_height_pt() + sum(_toc_line_height_pt(level) for level, _ in page)
        <= _usable_pt() + 1e-9
        for page in pages
    )


def test_empty_lines_yields_single_page() -> None:
    assert plan_toc_pages([], SLIDE_H) == [[]]


def test_small_toc_fits_one_page() -> None:
    lines = _flat_lines([("PLATS", 3), ("DESSERTS", 3)])
    pages = plan_toc_pages(lines, SLIDE_H)
    assert len(pages) == 1
    assert pages[0] == lines


def test_all_lines_kept_in_order() -> None:
    lines = _flat_lines([(f"S{i:02d}", 10) for i in range(12)])
    pages = plan_toc_pages(lines, SLIDE_H)
    assert [line for page in pages for line in page] == lines


def test_sections_stay_whole_across_pages() -> None:
    lines = _flat_lines([(f"S{i:02d}", 8) for i in range(12)])
    pages = plan_toc_pages(lines, SLIDE_H)
    assert len(pages) > 1
    assert _page_budget_ok(pages)
    # A page never starts with a recipe line: that would mean its section
    # header stayed on the previous page.
    assert all(page[0][0] == 0 for page in pages)


def test_page_count_for_engineered_corpus() -> None:
    # Block of (1 section + 8 recipes) = 21.6 + 8*15.8 = 148pt; a page holds
    # title (36.4pt) + 4 blocks (628.4pt) and rejects the 5th (776.4 > 705.6).
    lines = _flat_lines([(f"S{i:02d}", 8) for i in range(12)])
    pages = plan_toc_pages(lines, SLIDE_H)
    assert len(pages) == 3
    assert all(sum(1 for level, _ in page if level == 0) == 4 for page in pages)


def test_oversized_section_flows_across_pages() -> None:
    lines = _flat_lines([("GEANTE", 200)])
    pages = plan_toc_pages(lines, SLIDE_H)
    assert len(pages) > 1
    assert _page_budget_ok(pages)
    assert [line for page in pages for line in page] == lines
    # The section header starts page 0; the overflow carries only recipes.
    assert pages[0][0] == (0, "GEANTE")
    assert all(level == 1 for level, _ in pages[1])


def test_keep_together_pushes_block_to_fresh_page() -> None:
    # One page filled to just below capacity: the last small section moves
    # whole to the next page instead of splitting.
    recipe_h = _toc_line_height_pt(1)
    section_h = _toc_line_height_pt(0)
    title_h = _toc_title_height_pt()
    usable = _usable_pt()
    n = int((usable - title_h - section_h) // recipe_h)  # fills page 1
    lines: list[tuple[int, str]] = [(0, "GROSSE")]
    lines.extend((1, f"g{i}") for i in range(n))
    lines.append((0, "PETITE"))
    lines.append((1, "p0"))
    pages = plan_toc_pages(lines, SLIDE_H)
    assert len(pages) == 2
    assert pages[1] == [(0, "PETITE"), (1, "p0")]
