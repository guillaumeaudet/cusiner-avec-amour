"""Integration test: section divider slides carry chapter + section lines."""

from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file, write_index_docx


def _divider_slides(prs: Presentation) -> list[tuple[str, ...]]:
    """The text of each divider slide's paragraphs, in deck order.

    Recipe slides carry multi-line recipe text; a divider's text box holds
    exactly the chapter line (optional) and the section name.
    """
    out: list[tuple[str, ...]] = []
    for slide in prs.slides:
        if not slide.shapes:
            continue
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            texts = tuple(p.text for p in shape.text_frame.paragraphs if p.text)
            if len(texts) in (1, 2) and texts[-1] in {"PORC", "BOEUF", "GÂTEAU", "BONUS"}:
                out.append(texts)
    return out


def _section_color(slide, text: str) -> RGBColor | None:
    for shape in slide.shapes:
        if not shape.has_text_frame:
            continue
        for paragraph in shape.text_frame.paragraphs:
            for run in paragraph.runs:
                if run.text == text and run.font.color and run.font.color.type is not None:
                    return run.font.color.rgb
    return None


def test_divider_shows_chapter_section_with_colors(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    for stem, title in [
        ("Poulet roti", "Poulet rôti"),
        ("Boeuf", "Boeuf"),
        ("Mousse", "Mousse"),
        ("Tarte", "Tarte"),
    ]:
        _write_docx(recettes / f"{stem}.docx", title, [], [])
    index = tmp_path / "INDEX.docx"
    # PLATS PRINCIPAUX and DESSERTS carry no entries of their own: they are
    # chapters above the sections that follow them.
    write_index_docx(
        index,
        [
            ("PLATS PRINCIPAUX", []),
            ("PORC", ["POULET RÔTI"]),
            ("BOEUF", ["BOEUF"]),
            ("DESSERTS", []),
            ("GÂTEAU", ["MOUSSE"]),
            ("BONUS", ["TARTE"]),
        ],
    )
    config_path = make_config_file(tmp_path)
    config_path.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
index = "{index}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "image-top"

[styles.divider_section]
color = "#111111"

[styles.divider_chapter]
color = "#222222"

[section_chapters]
"BONUS" = ""
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config_path)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book/book.pptx"))
    dividers = _divider_slides(prs)
    # Two-line dividers for sections with a chapter, single-line for
    # BONUS (stripped of DESSERTS by [section_chapters]).
    assert dividers == [
        ("PLATS PRINCIPAUX", "PORC"),
        ("PLATS PRINCIPAUX", "BOEUF"),
        ("DESSERTS", "GÂTEAU"),
        ("BONUS",),
    ]

    # Config colors land on the right lines (#111111 / #222222). Page-number
    # footers are filtered out (pure digits).
    found = False
    for slide in prs.slides:
        shape_texts = [
            p.text
            for shape in slide.shapes
            if shape.has_text_frame
            for p in shape.text_frame.paragraphs
            if p.text and not p.text.strip().isdigit()
        ]
        if len(shape_texts) == 2 and shape_texts == ["PLATS PRINCIPAUX", "PORC"]:
            assert _section_color(slide, "PLATS PRINCIPAUX") == RGBColor(0x22, 0x22, 0x22)
            assert _section_color(slide, "PORC") == RGBColor(0x11, 0x11, 0x11)
            found = True
            break
    assert found, "PORC divider slide not found"

    # The HTML preview mirrors the two-line layout with the same colors.
    porc_page = (tmp_path / ".build/book/pages/porc/index.html").read_text(encoding="utf-8")
    assert "PLATS PRINCIPAUX" in porc_page
    assert "divider-chapter" in porc_page
    assert "#222222" in porc_page
    assert "#111111" in porc_page
    bonus_page = (tmp_path / ".build/book/pages/bonus/index.html").read_text(encoding="utf-8")
    assert "divider-chapter" not in bonus_page


def test_divider_rule_drawn_between_chapter_and_section(tmp_path: Path) -> None:
    """With [styles.divider_rule], dividers with a chapter line get a thin
    centered rule shape between the two lines; chapter-less dividers
    (BONUS) stay rule-free."""
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    for stem, title in [
        ("Poulet roti", "Poulet rôti"),
        ("Tarte", "Tarte"),
    ]:
        _write_docx(recettes / f"{stem}.docx", title, [], [])
    index = tmp_path / "INDEX.docx"
    write_index_docx(
        index,
        [
            ("PLATS PRINCIPAUX", []),
            ("PORC", ["POULET RÔTI"]),
            ("BONUS", ["TARTE"]),
        ],
    )
    config_path = make_config_file(tmp_path)
    config_path.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
index = "{index}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[styles.divider_rule]
color = "#FF0000"
thickness_pt = 2
width_pct = 30

[section_chapters]
"BONUS" = ""
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config_path)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book/book.pptx"))

    def _rule_shapes(slide):
        """Thin (≤ 3pt tall) non-placeholder autoshapes on the slide — the
        drawn rules. Autoshapes report has_text_frame, so filter by shape
        type and height instead."""
        return [
            shape
            for shape in slide.shapes
            if str(shape.shape_type).startswith("AUTO_SHAPE") and shape.height <= 3 * 12700
        ]

    rule_slides = []
    for slide in prs.slides:
        # Match the divider textbox by its exact two-paragraph text (the TOC
        # slide's index listing also contains "PORC").
        is_divider = any(
            shape.has_text_frame
            and tuple(p.text for p in shape.text_frame.paragraphs if p.text)
            == ("PLATS PRINCIPAUX", "PORC")
            for shape in slide.shapes
        )
        if not is_divider:
            continue
        rules = _rule_shapes(slide)
        assert len(rules) == 1, "PORC divider must carry exactly one rule shape"
        shape = rules[0]
        # Width is width_pct of the content box (cover template margins are
        # 0.5" on an 8.5" slide → 7.5" wide box), centered.
        assert shape.width == pytest.approx(0.30 * 7.5 * 914400)
        assert shape.fill.fore_color.rgb == RGBColor(0xFF, 0x00, 0x00)
        rule_slides.append(slide)

    assert rule_slides, "no divider slide with a rule found"

    # BONUS has no chapter line, so no rule shape on its slide.
    for slide in prs.slides:
        if any(
            shape.has_text_frame
            and tuple(p.text for p in shape.text_frame.paragraphs if p.text) == ("BONUS",)
            for shape in slide.shapes
        ):
            assert _rule_shapes(slide) == []

    # HTML: the PORC page carries the rule with the configured geometry;
    # the BONUS page does not.
    porc_page = (tmp_path / ".build/book/pages/porc/index.html").read_text(encoding="utf-8")
    assert "divider-rule" in porc_page
    assert "border-top: 2.0pt solid #ff0000" in porc_page
    assert "width: 30.0%" in porc_page
    bonus_page = (tmp_path / ".build/book/pages/bonus/index.html").read_text(encoding="utf-8")
    assert "divider-rule" not in bonus_page
