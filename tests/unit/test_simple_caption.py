"""Unit tests for the simple-caption template.

The header note's last non-empty paragraph renders as a caption directly
under the hero image (right column) instead of inside the header's note
flow. The plain ``simple`` layout keeps rendering it in the note flow.
"""

import importlib.util
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu, Inches

from docbuilder.config import Config, SourceConfig
from docbuilder.context import build_context
from docbuilder.ir.models import Block, Image, Recipe
from docbuilder.render.caption import header_caption
from docbuilder.render.simple_pages import plan_simple_pages
from docbuilder.templates._builtins.simple.render_pptx import (
    _PAGE_SIZE,
    _render_first_slide,
)
from docbuilder.templates.loader import load_templates
from docbuilder.templates.manifest import Margins

REPO_ROOT = Path(__file__).parents[2]
WRAPPER_DIR = REPO_ROOT / "src/docbuilder/templates/_builtins/simple-caption"
HERO_PNG = REPO_ROOT / "tests/fixtures/hero_image.png"


def _recipe(blocks: list[Block]) -> Recipe:
    return Recipe(recipe_id="r", source_path=Path("/tmp/r.docx"), title="R", blocks=blocks)


def _blocks() -> list[Block]:
    """A header (title, provenance, anecdote, caption), a hero image, sections."""
    return [
        Block(role="title", kind="text", style_name="Title", text="Pouding économique"),
        Block(role="body", kind="text", text="RECETTE DE MARGUERITE"),
        Block(
            role="body",
            kind="text",
            text="Une anecdote assez longue pour remplir la colonne d'en-tête.",
        ),
        Block(role="body", kind="text", text="Marguerite avec ses sœurs et belle-sœurs."),
        Block(kind="image", image=Image(local_path=HERO_PNG, sha256="x")),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="cassonade", is_ordered_list=False),
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="mélanger", is_ordered_list=True),
    ]


def _plan_first(blocks: list[Block]):
    plan = plan_simple_pages(_recipe(blocks), margins=Margins(), page_size=_PAGE_SIZE)
    return plan.first


def _load_wrapper(name: str):
    """Load a simple-caption renderer module the way the template loader does."""
    spec = importlib.util.spec_from_file_location(f"simple-caption.{name}", WRAPPER_DIR / name)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


# ---- docbuilder.render.caption ----


def test_header_caption_picks_last_header_text_block() -> None:
    first = _plan_first(_blocks())
    caption = header_caption(first)
    assert caption is not None
    assert caption[0].text == "Marguerite avec ses sœurs et belle-sœurs."


def test_header_caption_none_without_image() -> None:
    blocks = [b for b in _blocks() if b.kind != "image"]
    assert header_caption(_plan_first(blocks)) is None


def test_header_caption_none_for_headerless_recipe() -> None:
    blocks = [
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="eau", is_ordered_list=False),
        Block(kind="image", image=Image(local_path=HERO_PNG, sha256="x")),
    ]
    assert header_caption(_plan_first(blocks)) is None


# ---- PPTX geometry ----


def _slide(blocks: list[Block], image_caption) -> object:
    recipe = _recipe(blocks)
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE_SIZE)
    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    _render_first_slide(prs, recipe, plan.first, Margins(), image_caption=image_caption)
    return prs.slides[0]


def _shape_text(shape) -> str:
    return shape.text_frame.text if shape.has_text_frame else ""


def test_pptx_caption_box_sits_under_image() -> None:
    first = _plan_first(_blocks())
    caption = header_caption(first)
    slide = _slide(_blocks(), caption)
    caption_shape = next(
        s for s in slide.shapes if _shape_text(s) == "Marguerite avec ses sœurs et belle-sœurs."
    )
    picture = next(s for s in slide.shapes if s.shape_type is not None and not s.has_text_frame)
    assert Emu(caption_shape.top).inches >= Emu(picture.top).inches + Emu(picture.height).inches
    # The caption is right-anchored under the image: same left edge.
    assert abs(Emu(caption_shape.left).inches - Emu(picture.left).inches) < 0.01


def test_pptx_caption_out_of_note_column() -> None:
    caption = header_caption(_plan_first(_blocks()))
    slide = _slide(_blocks(), caption)
    note_shape = next(s for s in slide.shapes if "anecdote assez longue" in _shape_text(s))
    assert "belle-sœurs" not in note_shape.text_frame.text


def test_pptx_caption_clears_ingredients_anchor() -> None:
    first = _plan_first(_blocks())
    caption = header_caption(first)
    slide = _slide(_blocks(), caption)
    caption_shape = next(
        s for s in slide.shapes if _shape_text(s) == "Marguerite avec ses sœurs et belle-sœurs."
    )
    ingredients_shape = next(s for s in slide.shapes if _shape_text(s).strip() == "Ingrédients")
    caption_bottom = Emu(caption_shape.top).inches + Emu(caption_shape.height).inches
    assert Emu(ingredients_shape.top).inches > caption_bottom


def test_pptx_without_caption_keeps_note_in_header_column() -> None:
    slide = _slide(_blocks(), None)
    note_shape = next(s for s in slide.shapes if "anecdote assez longue" in _shape_text(s))
    assert "belle-sœurs" in note_shape.text_frame.text


# ---- Template loading + delegation ----


def test_simple_caption_template_loads() -> None:
    templates = load_templates(Config(source=SourceConfig(root=Path("data/Recettes"))))
    template = templates["simple-caption"]
    assert template.page_counter is not None  # TOC page counting delegated
    assert template.manifest.margins.top == 0.75


def test_wrapper_html_renders_figure_with_caption(tmp_path: Path) -> None:
    ctx = build_context(Config(source=SourceConfig(root=Path("data/Recettes"))))
    wrapper = _load_wrapper("render_html.py")
    wrapper.render_html(_recipe(_blocks()), ctx, tmp_path)
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert '<figure class="recipe-figure">' in page
    assert "<figcaption>" in page
    assert "Marguerite avec ses sœurs et belle-sœurs." in page
    # The caption renders only under the image, not in the intro note flow
    # (the intro div carries the header's note column).
    intro = page.split('<div class="recipe-intro">')[1].split("</div>")[0]
    assert "belle-sœurs" not in intro
