"""Unit tests for "(suite)" continuation segmentation and rendering.

A continuation page keeps the page-1 look for moved ingredient groups
(heading full width, items in two columns); the rest flows full width.
"""

from pathlib import Path

import pytest
from pptx.util import Emu

from docbuilder.ir.models import Block, Recipe
from docbuilder.render.continuation import (
    continuation_segments,
    html_continuation_flow,
    pptx_continuation_slide,
    suite_title,
)
from docbuilder.render.simple_pages import ContinuationPagePlan
from docbuilder.templates.manifest import Margins


def _recipe() -> Recipe:
    heading = Block(kind="text", role="ingredients", text="Ingrédients")
    items = [Block(kind="list", role="ingredients", text=f"item {i}") for i in range(1, 5)]
    steps_heading = Block(kind="text", role="steps", text="Préparation")
    steps = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2, 3)
    ]
    return Recipe(
        recipe_id="r",
        source_path=Path("/tmp/r.docx"),
        title="Sauce spaghetti",
        blocks=[heading, *items, steps_heading, *steps],
    )


def test_segments_group_consecutive_ingredient_blocks() -> None:
    """The moved ingredient group is one segment; steps flow is another."""
    segments = continuation_segments(_recipe().blocks)
    assert len(segments) == 2
    assert segments[0].is_ingredients
    assert segments[0].heading is not None and segments[0].heading.text == "Ingrédients"
    assert [b.text for b in segments[0].blocks] == [
        "Ingrédients",
        "item 1",
        "item 2",
        "item 3",
        "item 4",
    ]
    assert not segments[1].is_ingredients
    assert [b.text for b in segments[1].blocks] == ["Préparation", "étape 1", "étape 2", "étape 3"]


def test_segments_keep_flow_between_groups() -> None:
    """Blocks without the ingredients role form plain flow segments."""
    heading = Block(kind="text", role="ingredients", text="Ingrédients")
    item = Block(kind="list", role="ingredients", text="sel")
    steps_heading = Block(kind="text", role="steps", text="Préparation")
    step = Block(kind="list", role="steps", text="étape 1", is_ordered_list=True)
    blocks = [steps_heading, step, heading, item, steps_heading, step]
    segments = continuation_segments(blocks)
    assert [s.is_ingredients for s in segments] == [False, True, False]
    assert segments[1].heading is not None and segments[1].heading.text == "Ingrédients"


def test_html_flow_wraps_items_in_two_column_div() -> None:
    """Ingredient items land in `.recipe-ingredients`; steps keep numbering."""
    plan = ContinuationPagePlan(blocks=_recipe().blocks, ordered_start=5, page_index=1)
    html = html_continuation_flow(plan)
    assert '<div class="recipe-ingredients">' in html
    assert html.index("Ingrédients") < html.index("recipe-ingredients")
    assert '<ol start="6">' in html  # numbered steps continue across pages


def test_pptx_suite_slide_renders_two_ingredient_columns() -> None:
    """The "(suite)" slide splits the ingredient items column-wise like page 1."""
    from pptx import Presentation

    plan = ContinuationPagePlan(blocks=_recipe().blocks, ordered_start=0, page_index=1)
    prs = Presentation()
    prs.slide_width = Emu(9144000)  # 10 in
    prs.slide_height = Emu(9144000)
    pptx_continuation_slide(_recipe(), plan, prs, Margins(), (10.0, 10.0))

    boxes = [shape for shape in prs.slides[0].shapes if shape.has_text_frame]
    texts = [shape.text_frame.text for shape in boxes]

    # Header "(suite)" box, then the ingredient group: heading + 2 columns.
    assert texts[0] == suite_title("Sauce spaghetti")
    assert texts[1] == "Ingrédients"
    bullets = sorted(texts[2].split("\n") + texts[3].split("\n"))
    assert bullets == ["• item 1", "• item 2", "• item 3", "• item 4"]
    left_x = boxes[2].left
    right_x = boxes[3].left
    assert left_x != right_x  # items render as two side-by-side columns
    assert boxes[2].width + boxes[3].width < boxes[1].width  # narrower than full width

    # Numbered steps flow full width below, continuing the ordering.
    assert texts[4] == "Préparation\n1. étape 1\n2. étape 2\n3. étape 3"


def test_pptx_step_numbering_continues_across_flow_segments() -> None:
    """A page's ordered numbering accounts for ordered blocks before a segment."""
    from pptx import Presentation

    steps_heading = Block(kind="text", role="steps", text="Préparation")
    steps = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2, 3)
    ]
    leading_text = Block(kind="text", role="steps", text="note du cuistot")
    plan = ContinuationPagePlan(
        blocks=[leading_text, steps_heading, *steps], ordered_start=9, page_index=1
    )
    prs = Presentation()
    prs.slide_width = Emu(9144000)
    prs.slide_height = Emu(9144000)
    pptx_continuation_slide(_recipe(), plan, prs, Margins(), (10.0, 10.0))
    steps_box = next(
        shape
        for shape in prs.slides[0].shapes
        if shape.has_text_frame and "10. étape 1" in shape.text_frame.text
    )
    assert "12. étape 3" in steps_box.text_frame.text


def test_html_flow_restarts_for_a_new_source_list_on_the_page() -> None:
    """A segment opening a different source list numbers from 1 again."""
    heading = Block(kind="text", role="ingredients", text="Ingrédients")
    items = [Block(kind="list", role="ingredients", text="item 1")]
    steps_heading = Block(kind="text", role="steps", text="Préparation")
    old_list = [
        Block(
            kind="list", role="steps", text="étape 6", is_ordered_list=True, numbering_ref="abs:2"
        )
    ]
    new_list = [
        Block(
            kind="list", role="steps", text="étape 1", is_ordered_list=True, numbering_ref="abs:3"
        )
    ]
    plan = ContinuationPagePlan(
        blocks=[heading, *items, steps_heading, *old_list, *new_list],
        ordered_start=5,
        ordered_start_ref="abs:2",
        page_index=1,
    )
    html = html_continuation_flow(plan)
    assert '<ol start="6">' in html  # the split list's tail keeps counting
    assert html.count("<ol>") == 1  # ...while the new sub-list restarts: no start attr


def test_html_flow_carries_start_ref_to_the_next_segment() -> None:
    """Ordered steps continue across an ingredient group of the same list."""
    steps_a = [
        Block(
            kind="list", role="steps", text="étape 6", is_ordered_list=True, numbering_ref="abs:2"
        )
    ]
    heading = Block(kind="text", role="ingredients", text="Ingrédients")
    items = [Block(kind="list", role="ingredients", text="sel")]
    steps_b = [
        Block(
            kind="list", role="steps", text="étape 7", is_ordered_list=True, numbering_ref="abs:2"
        )
    ]
    plan = ContinuationPagePlan(
        blocks=[step for step in steps_a] + [heading, *items, *steps_b],
        ordered_start=5,
        ordered_start_ref="abs:2",
        page_index=1,
    )
    html = html_continuation_flow(plan)
    assert '<ol start="6">' in html
    assert '<ol start="7">' in html


def test_pptx_subrecipe_title_gets_the_page1_row_gap() -> None:
    """A sub-recipe title on a "(suite)" page renders as the page-1 title
    row: the "Ingrédients" heading it introduces sits 0.5in below the
    title's top — the same gap page 1 shows ("Sauce moutarde" and
    "Sauce douce" in "Sauce pour fondue"), never butt against the text."""
    from pptx import Presentation

    blocks = [
        Block(kind="text", role="title", text="Sauce moutarde"),
        Block(kind="text", role="ingredients", text="Ingrédients"),
        Block(kind="list", role="ingredients", text="mayonnaise"),
        Block(kind="text", role="title", text="Sauce douce"),
        Block(kind="text", role="ingredients", text="Ingrédients"),
        Block(kind="list", role="ingredients", text="ketchup"),
    ]
    plan = ContinuationPagePlan(blocks=blocks, ordered_start=0, page_index=1)
    prs = Presentation()
    prs.slide_width = Emu(9144000)  # 10 in
    prs.slide_height = Emu(9144000)
    pptx_continuation_slide(_recipe(), plan, prs, Margins(), (10.0, 10.0))

    boxes = [shape for shape in prs.slides[0].shapes if shape.has_text_frame]
    texts = [shape.text_frame.text for shape in boxes]
    moutarde = boxes[texts.index("Sauce moutarde")]
    douce = boxes[texts.index("Sauce douce")]
    ing_boxes = [boxes[i] for i, t in enumerate(texts) if t == "Ingrédients"]
    ing1, ing2 = ing_boxes

    # Both titles render as the fixed full-width row, with the heading
    # exactly one row below the title's top (title box 0.35in + 0.15in gap).
    row = 0.5
    for title, following in ((moutarde, ing1), (douce, ing2)):
        assert Emu(following.top).inches - Emu(title.top).inches == pytest.approx(row, abs=0.01)
        assert Emu(title.width).inches > 6.0  # full width, like page 1
