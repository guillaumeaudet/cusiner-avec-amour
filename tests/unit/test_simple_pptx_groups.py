"""Unit tests for ingredient grouping in the simple PPTX template."""

from pathlib import Path

from docbuilder.ir.models import Block, Recipe
from docbuilder.templates._builtins.simple.render_pptx import _ingredient_groups


def _recipe(blocks: list[Block]) -> Recipe:
    return Recipe(recipe_id="r", source_path=Path("/tmp/r.docx"), title="R", blocks=blocks)


def test_two_ingredient_groups() -> None:
    """Two headings each start their own (heading, items) group."""
    recipe = _recipe(
        [
            Block(role="title", text="R", runs=[]),
            Block(role="ingredients", kind="text", text="Ingrédients de la salade"),
            Block(role="ingredients", kind="list", text="orzo", is_ordered_list=False),
            Block(role="ingredients", kind="list", text="épinards", is_ordered_list=False),
            Block(role="ingredients", kind="text", text="Ingrédients de la vinaigrette"),
            Block(role="ingredients", kind="list", text="huile", is_ordered_list=False),
            Block(role="steps", kind="text", text="Préparation"),
            Block(role="steps", kind="list", text="mélanger", is_ordered_list=True),
        ]
    )
    groups = _ingredient_groups(recipe)
    assert len(groups) == 2
    head1, items1 = groups[0]
    head2, items2 = groups[1]
    assert head1 is not None and head1.text == "Ingrédients de la salade"
    assert [b.text for b in items1] == ["orzo", "épinards"]
    assert head2 is not None and head2.text == "Ingrédients de la vinaigrette"
    assert [b.text for b in items2] == ["huile"]


def test_continuation_fuses_into_previous_item() -> None:
    """A plain-text fragment after a list item fuses into that item."""
    recipe = _recipe(
        [
            Block(role="ingredients", kind="text", text="Ingrédients"),
            Block(
                role="ingredients",
                kind="list",
                text="2 tasses d'épinards finement",
                is_ordered_list=False,
                runs=[],
            ),
            Block(role="ingredients", kind="text", text="ciselés", runs=[]),
            Block(
                role="ingredients",
                kind="list",
                text=" ½ tasse de mayonnaise",
                is_ordered_list=False,
                runs=[],
            ),
        ]
    )
    groups = _ingredient_groups(recipe)
    assert len(groups) == 1
    heading, items = groups[0]
    assert heading.text == "Ingrédients"
    assert [b.text for b in items] == [
        "2 tasses d'épinards finement ciselés",
        " ½ tasse de mayonnaise",
    ]
    assert all(b.kind == "list" for b in items)


def test_items_without_heading_form_first_group() -> None:
    """List items before any heading get heading=None."""
    recipe = _recipe(
        [
            Block(role="ingredients", kind="list", text="beurre", is_ordered_list=False),
            Block(role="ingredients", kind="list", text="sucre", is_ordered_list=False),
        ]
    )
    groups = _ingredient_groups(recipe)
    assert groups == [(None, recipe.blocks[0:2])]


def test_empty_spacer_text_blocks_are_ignored() -> None:
    """Empty paragraphs between items do not split groups."""
    recipe = _recipe(
        [
            Block(role="ingredients", kind="text", text="Ingrédients"),
            Block(role="ingredients", kind="text", text="   ", runs=[]),
            Block(role="ingredients", kind="list", text="sel", is_ordered_list=False),
        ]
    )
    groups = _ingredient_groups(recipe)
    assert len(groups) == 1
    assert [b.text for b in groups[0][1]] == ["sel"]


def test_side_by_side_pair_two_half_width_columns() -> None:
    """A planner pair renders as two half-width titled columns on one row:
    each box carries its group's heading and its own items only."""
    from docbuilder.render.simple_pages import plan_simple_pages
    from docbuilder.templates._builtins.simple.render_pptx import (
        _PAGE_SIZE,
        _render_first_slide,
    )
    from docbuilder.templates.manifest import Margins
    from pptx import Presentation
    from pptx.util import Inches

    def col_blocks(section: int, columns: int = 2):
        return dict(source_section=section, source_columns=columns)

    blocks = [
        Block(role="title", kind="text", text="Pain blanc maison", runs=[]),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="text", text="PARTIE 1", **col_blocks(1)),
        Block(
            role="ingredients",
            kind="list",
            text="eau tiède",
            is_ordered_list=False,
            **col_blocks(1),
        ),
        Block(role="ingredients", kind="text", text="PARTIE 2", **col_blocks(1)),
        Block(
            role="ingredients",
            kind="list",
            text="farine",
            is_ordered_list=False,
            **col_blocks(1),
        ),
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="mélanger", is_ordered_list=True),
    ]
    recipe = _recipe(blocks)
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE_SIZE)
    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    _render_first_slide(prs, recipe, plan.first, Margins())
    slide = prs.slides[0]

    def box_with(text: str):
        return next(sh for sh in slide.shapes if sh.has_text_frame and text in sh.text_frame.text)

    left, right = box_with("PARTIE 1"), box_with("PARTIE 2")
    # Same row (top), same half width, left column starts at the content edge.
    from pptx.util import Emu

    assert Emu(left.top) == Emu(right.top)
    assert abs(Emu(left.width).inches - Emu(right.width).inches) < 0.01
    assert Emu(left.width).inches < Emu(right.left - left.left).inches
    # Each column carries only its own group.
    assert "farine" not in left.text_frame.text
    assert "eau tiède" not in right.text_frame.text
    assert "PARTIE 1" in left.text_frame.text and "eau tiède" in left.text_frame.text
    assert "PARTIE 2" in right.text_frame.text and "farine" in right.text_frame.text


def test_subrecipe_title_renders_full_width_above_its_group() -> None:
    """A pinned sub-recipe plan renders each unit title as a full-width
    heading above its unit's first group; page 1 carries only unit 1."""
    from docbuilder.render.simple_pages import plan_simple_pages
    from docbuilder.templates._builtins.simple.render_pptx import (
        _PAGE_SIZE,
        _render_first_slide,
    )
    from docbuilder.templates.manifest import Margins
    from pptx import Presentation
    from pptx.util import Emu, Inches

    diable_items = [
        Block(role="ingredients", kind="list", text=f"item diable {i}", is_ordered_list=False)
        for i in range(1, 4)
    ]
    moutarde_items = [
        Block(role="ingredients", kind="list", text=f"item moutarde {i}", is_ordered_list=False)
        for i in range(1, 4)
    ]
    blocks = [
        Block(role="title", kind="text", text="Sauce pour fondue"),
        Block(role="body", kind="text", text="RECETTE DE CAROLE"),
        Block(role="title", kind="text", text="Sauce du Diable"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *diable_items,
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="Cuire.", is_ordered_list=True),
        Block(role="title", kind="text", text="Sauce moutarde"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *moutarde_items,
    ]
    recipe = _recipe(blocks)
    recipe = recipe.model_copy(update={"page_hint": 2})
    plan = plan_simple_pages(
        recipe, margins=Margins(), page_size=_PAGE_SIZE, subrecipe_split={"r": 1}
    )
    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    _render_first_slide(prs, recipe, plan.first, Margins())
    slide = prs.slides[0]

    def box_with(text: str):
        return next(sh for sh in slide.shapes if sh.has_text_frame and text in sh.text_frame.text)

    title_box = box_with("Sauce du Diable")
    group_heading = box_with("Ingrédients")
    # Full width, anchored above the group heading it introduces.
    assert Emu(title_box.width).inches > 6.9
    assert Emu(title_box.top) < Emu(group_heading.top)
    # Page 1 carries only unit 1: the later units' content stays off it.
    slide_text = " ".join(sh.text_frame.text for sh in slide.shapes if sh.has_text_frame)
    assert "moutarde" not in slide_text
    assert "Cuire." in slide_text
