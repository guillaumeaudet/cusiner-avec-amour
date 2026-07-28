"""Tests for style token resolution and PPTX application."""

from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

from docbuilder.config import Config, SourceConfig, StyleToken, TextColorOverride
from docbuilder.context import build_context
from docbuilder.render.style import FALLBACK_TOKENS, StyleSet


def _default_config() -> Config:
    return Config(source=SourceConfig(root=Path("data/Recettes")))


def test_fallback_title_token() -> None:
    """No config returns the hardcoded reference title token."""
    style_set = StyleSet(_default_config().styles, {})
    token = style_set.resolve("title")
    assert token.font_family == "Georgia"
    assert token.size_pt == 28.0
    assert token.color == "#F75D5D"
    assert token.bold is None
    assert token.italic is None


def test_global_override_field_by_field() -> None:
    """Setting only color keeps fallback font and size."""
    config = _default_config()
    config.styles.title.color = "#000000"
    style_set = StyleSet(config.styles, {})
    token = style_set.resolve("title")
    assert token.font_family == "Georgia"
    assert token.size_pt == 28.0
    assert token.color == "#000000"


def test_template_override_field_by_field() -> None:
    """Template override merges on top of global defaults."""
    config = _default_config()
    config.styles.title.color = "#000000"
    config.template_overrides["simple"] = {"title": StyleToken(bold=True)}
    style_set = StyleSet(config.styles, config.template_overrides)
    token = style_set.resolve("title", template="simple")
    assert token.font_family == "Georgia"
    assert token.size_pt == 28.0
    assert token.color == "#000000"
    assert token.bold is True


def test_apply_to_run_sets_font_properties() -> None:
    """apply_to_run resolves a token and applies all non-None fields."""
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(0), Pt(0), Pt(100), Pt(50))
    run = box.text_frame.paragraphs[0].add_run()

    style_set = StyleSet(_default_config().styles, {})
    style_set.apply_to_run(run, "title")

    assert run.font.name == "Georgia"
    assert run.font.size == Pt(28)
    assert run.font.color.rgb == RGBColor.from_string("F75D5D")


def test_apply_to_run_skips_malformed_color() -> None:
    """A malformed global color does not crash apply_to_run."""
    config = _default_config()
    config.styles.title.color = "not-a-color"
    style_set = StyleSet(config.styles, {})

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(0), Pt(0), Pt(100), Pt(50))
    run = box.text_frame.paragraphs[0].add_run()

    style_set.apply_to_run(run, "title")
    assert run.font.name == "Georgia"
    assert run.font.size == Pt(28)


def test_apply_to_paragraph_applies_to_all_runs() -> None:
    """apply_to_paragraph styles every run in the paragraph."""
    config = _default_config()
    config.template_overrides["simple"] = {
        "section_heading": StyleToken(bold=True),
    }
    style_set = StyleSet(config.styles, config.template_overrides)

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(0), Pt(0), Pt(100), Pt(50))
    tf = box.text_frame
    tf.text = "Hello"
    # Add a second run so we can verify both are styled.
    p = tf.paragraphs[0]
    second = p.add_run()
    second.text = " World"

    style_set.apply_to_paragraph(p, "section_heading", template="simple")
    for run in p.runs:
        assert run.font.bold is True


def test_build_context_carries_style_set() -> None:
    """build_context constructs and exposes a StyleSet from the Config."""
    config = _default_config()
    config.styles.title.size_pt = 30.0
    ctx = build_context(config)
    assert isinstance(ctx.style_set, StyleSet)
    assert ctx.style_set.resolve("title").size_pt == 30.0


def test_resolve_text_color_match() -> None:
    """resolve_text_color returns the color when pattern substring-matches text."""
    style_set = StyleSet(_default_config().styles, {})
    result = style_set.resolve_text_color(
        "RECETTE DE SUZANNE",
        [TextColorOverride(pattern="suzanne", color="#3A7CA5")],
    )
    assert result == "#3A7CA5"


def test_resolve_text_color_no_match() -> None:
    """resolve_text_color returns None when no pattern matches."""
    style_set = StyleSet(_default_config().styles, {})
    result = style_set.resolve_text_color(
        "RECETTE DE CAROLE",
        [TextColorOverride(pattern="suzanne", color="#3A7CA5")],
    )
    assert result is None


def test_resolve_text_color_accent_insensitive() -> None:
    """resolve_text_color matches with accent-insensitive comparison."""
    style_set = StyleSet(_default_config().styles, {})
    result = style_set.resolve_text_color(
        "RECETTE DE HÉLÉNE",
        [TextColorOverride(pattern="helene", color="#FF0000")],
    )
    assert result == "#FF0000"


def test_resolve_text_color_first_match_wins() -> None:
    """When two overrides match, the first one in the list wins."""
    style_set = StyleSet(_default_config().styles, {})
    result = style_set.resolve_text_color(
        "RECETTE DE SUZANNE ET CAROLE",
        [
            TextColorOverride(pattern="suzanne", color="#3A7CA5"),
            TextColorOverride(pattern="carole", color="#FF0000"),
        ],
    )
    assert result == "#3A7CA5"
