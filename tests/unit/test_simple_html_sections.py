"""Unit tests for the simple-layout HTML page-1 section markup."""

from pathlib import Path

from docbuilder.ir.models import Block, Recipe
from docbuilder.templates._builtins.simple.render_html import (
    _ingredients_html,
    _steps_heading_html,
)


def _recipe(blocks: list[Block]) -> Recipe:
    return Recipe(recipe_id="r", source_path=Path("/tmp/r.docx"), title="Ma recette", blocks=blocks)


def test_headingless_group_gets_fallback_heading() -> None:
    """List items before any heading render under a plain fallback heading."""
    items = [Block(role="ingredients", kind="list", text="beurre", is_ordered_list=False)]
    html = _ingredients_html([(None, items)])
    assert '<h2 class="recipe-section-heading">Ingrédients</h2>' in html
    assert '<div class="recipe-ingredients">' in html
    assert "beurre" in html


def test_no_groups_renders_nothing() -> None:
    """A page with no ingredient groups renders no orphan fallback heading."""
    assert _ingredients_html([]) == ""
    assert _ingredients_html([(None, [])]) == ""
    assert _ingredients_html([(None, [])]) == ""


def test_each_group_keeps_its_own_heading_and_box() -> None:
    """Several groups render one heading + one list box each, in order."""
    cake = [Block(role="ingredients", kind="list", text="farine", is_ordered_list=False)]
    glaze = [Block(role="ingredients", kind="list", text="beurre", is_ordered_list=False)]
    html = _ingredients_html(
        [
            (
                Block(role="ingredients", kind="text", text="Ingrédients Gâteau"),
                cake,
            ),
            (
                Block(role="ingredients", kind="text", text="Ingrédients Glace"),
                glaze,
            ),
        ]
    )
    assert html.count('<div class="recipe-ingredients">') == 2
    cake_zone, glaze_zone = html.split('class="recipe-ingredients"')[1:]
    assert "farine" in cake_zone and "beurre" not in cake_zone
    assert "beurre" in glaze_zone and "farine" not in glaze_zone
    assert html.index("Ingrédients Gâteau") < html.index("Ingrédients Glace")
    assert "farine" in html[html.index("Ingrédients Gâteau") : html.index("Ingrédients Glace")]


def test_steps_fallback_heading() -> None:
    """Step flow without a source heading gets a plain fallback heading."""
    steps = [Block(role="steps", kind="list", text="Cuire.", is_ordered_list=True)]
    assert _steps_heading_html(steps, "Préparation") == (
        '<h2 class="recipe-section-heading">Préparation</h2>'
    )


def test_side_by_side_pair_renders_two_half_width_groups() -> None:
    """A source pair ("PARTIE 1" | "PARTIE 2" in one two-column section)
    renders as one flex row of two titled single-column groups."""
    partie1 = [
        Block(role="ingredients", kind="list", text="eau tiède", is_ordered_list=False),
        Block(role="ingredients", kind="list", text="sucre", is_ordered_list=False),
    ]
    partie2 = [
        Block(role="ingredients", kind="list", text="farine", is_ordered_list=False),
    ]
    html = _ingredients_html(
        [
            (Block(role="ingredients", kind="text", text="Ingrédients"), []),
            (Block(role="ingredients", kind="text", text="PARTIE 1"), partie1),
            (Block(role="ingredients", kind="text", text="PARTIE 2"), partie2),
        ],
        pairs=((1, 2),),
    )
    assert html.count('<div class="recipe-ingredient-pair">') == 1
    assert html.count('<div class="recipe-ingredient-group">') == 2
    # The pair's lists render single-column, not the full-width bullet split.
    assert html.count('class="recipe-ingredients recipe-ingredients-column"') == 2
    # The headingless "Ingrédients" group stays full width above the pair.
    assert html.index("Ingrédients") < html.index("recipe-ingredient-pair")
    left, right = html.split("recipe-ingredient-group")[1:3]
    assert "PARTIE 1" in left and "eau tiède" in left and "farine" not in left
    assert "PARTIE 2" in right and "farine" in right and "eau tiède" not in right


def test_subrecipe_title_renders_above_its_group() -> None:
    """A sub-recipe unit title renders as a source-formatted heading
    above the unit's first ingredient group."""
    items = [Block(role="ingredients", kind="list", text="ail", is_ordered_list=False)]
    title = Block(role="title", kind="text", text="Sauce du Diable")
    html = _ingredients_html(
        [(Block(role="ingredients", kind="text", text="Ingrédients"), items)],
        unit_titles=((0, title),),
    )
    assert "<h1" in html
    assert html.index("Sauce du Diable") < html.index("Ingrédients")
    assert html.index("Sauce du Diable") < html.index("ail")
