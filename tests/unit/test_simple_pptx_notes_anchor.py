"""Unit tests for the notes anchor in the simple PPTX template.

A trailing prose section ("Astuces") must sit where the steps pour
actually ends — the renderer's measured flow bottom — not where the
planner's conservative characters-per-line estimate puts it, which pins
short recipes' notes near the page bottom under a void.
"""

import sys
from pathlib import Path

import pytest

from docbuilder.ir.models import Block, Recipe, TextRun
from docbuilder.render.simple_pages import (
    flow_height_in,
    measured_flow_height_in,
    plan_simple_pages,
)
from docbuilder.templates._builtins.simple.render_pptx import (
    _PAGE_SIZE,
    _SECTION_GAP_IN,
    _render_first_slide,
)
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


def _step_run(text: str) -> TextRun:
    return TextRun(text=text, font_name="Arial", font_size_pt=12.0, bold=True)


_STEPS = [
    "Apporter le sirop d'érable à ébullition dans une grande casserole peu profonde.",
    "Battre le lait avec les œufs.",
    "Mélanger les ingrédients secs ensemble.",
    "Incorporer les ingrédients secs dans le mélange de lait avec une fourchette.",
    "Jeter cette pâte à la cuillère dans le sirop bouillant.",
    "Baisser le feu, et laisser cuire les boules de pâte.",
    "Retirer du feu quand les boules de pâte sont cuites jusqu'au milieu.",
]

_NOTES_HEADING = Block(
    role="notes",
    kind="text",
    text=" Astuces",
    runs=[TextRun(text=" Astuces", font_name="Arial", font_size_pt=12.0, bold=True)],
)


def _grand_pere_blocks() -> list[Block]:
    blocks: list[Block] = [
        Block(role="title", kind="text", style_name="Title", text="Grand-père au sirop"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
    ]
    for item in ["1 boîte de sirop d'érable (540 ml)", "1 ½ tasse de farine", "2 oeufs"]:
        blocks.append(
            Block(
                role="ingredients",
                kind="list",
                text=item,
                is_ordered_list=False,
                runs=[_step_run(item)],
                line_spacing=1.3,
            )
        )
    blocks.append(Block(role="steps", kind="text", text="Préparation"))
    for idx, step in enumerate(_STEPS):
        blocks.append(
            Block(
                role="steps",
                kind="list",
                text=step,
                is_ordered_list=True,
                numbering_ref="n",
                runs=[_step_run(step)],
                line_spacing=1.3,
                space_before_pt=6.0 if idx == 0 else 0.0,
            )
        )
    blocks.append(_NOTES_HEADING)
    tip = "C'est possible aussi de les faire à la rhubarbe, il faut juste remplacer le sirop."
    blocks.append(Block(role="notes", kind="text", text=tip, runs=[_step_run(tip)]))
    return blocks


def test_notes_anchor_at_measured_steps_bottom() -> None:
    """The notes box top is the steps box top plus the measured steps pour
    plus the section transition — where the slide's text actually ends,
    not the page bottom."""
    blocks = _grand_pere_blocks()
    slide = _render(blocks)
    steps_flow = [b for b in blocks if b.role == "steps" and b.kind == "list"]
    steps_box = next(s for s in slide.shapes if _shape_text(s).startswith("1. "))
    notes_box = next(s for s in slide.shapes if "Astuces" in _shape_text(s))
    steps_top = Emu(steps_box.top).inches
    notes_top = Emu(notes_box.top).inches
    expected = steps_top + measured_flow_height_in(steps_flow, 7.0) + _SECTION_GAP_IN
    assert abs(notes_top - expected) < 0.02


@pytest.mark.skipif(sys.platform != "darwin", reason="measured wrap comes from CoreText")
def test_notes_anchor_above_the_estimate_anchor() -> None:
    """With a measurable face the measured anchor sits strictly higher than
    the conservative estimate's — the page-bottom pin the estimate produced."""
    blocks = _grand_pere_blocks()
    slide = _render(blocks)
    steps_flow = [b for b in blocks if b.role == "steps" and b.kind == "list"]
    steps_box = next(s for s in slide.shapes if _shape_text(s).startswith("1. "))
    notes_box = next(s for s in slide.shapes if "Astuces" in _shape_text(s))
    notes_top = Emu(notes_box.top).inches
    estimate_anchor = Emu(steps_box.top).inches + flow_height_in(steps_flow, 7.0) + _SECTION_GAP_IN
    assert notes_top < estimate_anchor - 0.05


def test_measured_flow_falls_back_to_estimate_without_explicit_sizes() -> None:
    """Blocks whose pour cannot be measured (no explicit run size) ride the
    characters-per-line estimate, so the function always answers."""
    blocks = [Block(role="steps", kind="list", text="chauffer", is_ordered_list=True)]
    assert measured_flow_height_in(blocks, 7.0) == flow_height_in(blocks, 7.0)
