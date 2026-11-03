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
