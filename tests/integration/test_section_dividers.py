"""Integration test: section divider slides carry chapter + section lines."""

from pathlib import Path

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
