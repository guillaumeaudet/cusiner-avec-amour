"""Unit tests for the ingredients anchor in the simple PPTX template.

A deep header stack (long wrapped title, provenance, anecdote) must push
the "Ingrédients" section below the header column instead of letting the
column's text overflow straight into it.
"""

from pathlib import Path

from docbuilder.ir.models import Block, Recipe, TextRun
from docbuilder.render.simple_pages import plan_simple_pages
from docbuilder.templates._builtins.simple.render_pptx import _PAGE_SIZE, _render_first_slide
from docbuilder.templates.manifest import Margins
from pptx import Presentation
from pptx.util import Emu, Inches


def _recipe(blocks: list[Block]) -> Recipe:
    return Recipe(recipe_id="r", source_path=Path("/tmp/r.docx"), title="R", blocks=blocks)


def _render(blocks: list[Block]):
    recipe = _recipe(blocks)
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE_SIZE)
    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    _render_first_slide(prs, recipe, plan.first, Margins())
    return prs.slides[0]


def _shape_text(shape) -> str:
    return shape.text_frame.text if shape.has_text_frame else ""


def test_ingredients_anchor_below_deep_header() -> None:
    """A header stack deeper than the reserved 3.1in zone pushes Ingrédients
    below the column's real bottom."""
    blocks = [
        Block(
            role="title",
            kind="text",
            style_name="Title",
            text="Truite entière farcie aux herbes du potager et citron confit",
            runs=[
                TextRun(
                    text="Truite entière farcie aux herbes du potager et citron confit",
                    font_size_pt=32.0,
                )
            ],
        ),
        Block(role="body", kind="text", text="RECETTE DE FLORENCE"),
        Block(
            role="body", kind="text", text="Une anecdote assez longue pour garder le titre haut."
        ),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="une truite", is_ordered_list=False),
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="cuire", is_ordered_list=True),
    ]
    slide = _render(blocks)
    header_box = next(s for s in slide.shapes if "Truite" in _shape_text(s))
    ingredients_box = next(s for s in slide.shapes if _shape_text(s).strip() == "Ingrédients")
    header_bottom = Emu(header_box.top).inches + Emu(header_box.height).inches
    ingredients_top = Emu(ingredients_box.top).inches
    assert ingredients_top >= header_bottom - 0.05
    assert ingredients_top > 0.75 + 3.1  # deeper than the reserved zone


def test_ingredients_anchor_keeps_reserved_zone_for_shallow_header() -> None:
    """A shallow header keeps the standard fixed ingredients anchor."""
    blocks = [
        Block(role="title", kind="text", style_name="Title", text="Soupe"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="eau", is_ordered_list=False),
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="chauffer", is_ordered_list=True),
    ]
    slide = _render(blocks)
    ingredients_box = next(s for s in slide.shapes if _shape_text(s).strip() == "Ingrédients")
    assert abs(Emu(ingredients_box.top).inches - (0.75 + 3.1)) < 0.01
