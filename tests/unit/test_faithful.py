"""Unit tests for the faithful rendering helpers."""

from pathlib import Path

from docbuilder.ir.models import Block, Image, Recipe, TextRun
from docbuilder.render.faithful import html_block, html_blocks, html_title, pptx_add_blocks


def test_html_block_preserves_run_formatting() -> None:
    block = Block(
        kind="text",
        role="body",
        text="hello world",
        runs=[
            TextRun(text="hello ", bold=True),
            TextRun(text="world", italic=True, color="#ff0000"),
        ],
    )
    html = html_block(block)
    assert "<strong>hello </strong>" in html
    assert "<em>world</em>" in html
    assert "color: #ff0000" in html


def test_html_blocks_wraps_lists() -> None:
    blocks = [
        Block(kind="list", role="ingredients", text="a", runs=[TextRun(text="a")], is_ordered_list=False),
        Block(kind="list", role="ingredients", text="b", runs=[TextRun(text="b")], is_ordered_list=False),
        Block(kind="list", role="steps", text="c", runs=[TextRun(text="c")], is_ordered_list=True),
    ]
    html = html_blocks(blocks)
    assert html.count("<ul>") == 1
    assert html.count("</ul>") == 1
    assert html.count("<ol>") == 1
    assert html.count("</ol>") == 1
    assert html.count("<li>") == 3


def test_html_blocks_headings_by_role() -> None:
    blocks = [
        Block(kind="text", role="title", text="T", runs=[TextRun(text="T")]),
        Block(kind="text", role="heading_1", text="H1", runs=[TextRun(text="H1")]),
        Block(kind="text", role="heading_2", text="H2", runs=[TextRun(text="H2")]),
        Block(kind="text", role="body", text="B", runs=[TextRun(text="B")]),
    ]
    html = html_blocks(blocks)
    assert "<h1>" in html and "</h1>" in html
    assert "<h2>" in html and "</h2>" in html
    assert "<h3>" in html and "</h3>" in html
    assert "<p>" in html and "</p>" in html


def test_html_blocks_image_uses_alt_text() -> None:
    img = Image(local_path=Path("/tmp/x.png"), sha256="a", alt_text="my alt")
    blocks = [Block(kind="image", role="body", image=img)]
    html = html_blocks(blocks)
    assert 'alt="my alt"' in html


def test_pptx_add_blocks_preserves_formatting(tmp_path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(5))
    tf = box.text_frame

    blocks = [
        Block(
            kind="text",
            role="body",
            text="hello world",
            runs=[
                TextRun(text="hello ", bold=True, font_size_pt=24),
                TextRun(text="world", italic=True, font_name="Arial", color="#800000"),
            ],
        )
    ]
    pptx_add_blocks(tf, blocks)

    runs = [r for p in tf.paragraphs for r in p.runs]
    assert runs[0].text == "hello "
    assert runs[0].font.bold is True
    assert runs[0].font.size.pt == 24
    assert runs[1].text == "world"
    assert runs[1].font.italic is True
    assert runs[1].font.name == "Arial"


def test_html_blocks_force_style_suppresses_font_styles() -> None:
    blocks = [
        Block(
            kind="text",
            role="body",
            text="hello",
            runs=[
                TextRun(text="hello ", font_name="Arial", font_size_pt=24, color="#ff0000"),
            ],
        )
    ]
    html = html_blocks(blocks, force_style=True)
    assert "hello" in html
    assert "font-family" not in html
    assert "font-size" not in html
    assert "color" not in html


def test_html_blocks_force_style_keeps_semantic_tags() -> None:
    blocks = [
        Block(
            kind="text",
            role="body",
            text="bold italic underline",
            runs=[
                TextRun(text="bold", bold=True),
                TextRun(text="italic", italic=True),
                TextRun(text="underline", underline=True),
            ],
        )
    ]
    html = html_blocks(blocks, force_style=True)
    assert "<strong>bold</strong>" in html
    assert "<em>italic</em>" in html
    assert "<u>underline</u>" in html


def test_html_blocks_without_force_style_preserves_source_formatting() -> None:
    blocks = [
        Block(
            kind="text",
            role="body",
            text="hello",
            runs=[
                TextRun(text="hello", font_name="Arial", font_size_pt=24, color="#ff0000"),
            ],
        )
    ]
    html = html_blocks(blocks)
    assert "font-family" in html
    assert "font-size" in html
    assert "color: #ff0000" in html


def test_html_block_alignment_and_line_spacing() -> None:
    block = Block(
        kind="text",
        role="body",
        text="hello",
        runs=[TextRun(text="hello")],
        alignment="right",
        line_spacing=1.5,
    )
    html = html_block(block)
    assert "text-align: right" in html
    assert "line-height: 1.5" in html


def test_html_block_exact_line_spacing() -> None:
    block = Block(
        kind="text",
        role="body",
        text="hello",
        runs=[TextRun(text="hello")],
        line_spacing_exact_pt=14.0,
    )
    html = html_block(block)
    assert "line-height: 14.0pt" in html


def test_pptx_add_blocks_applies_alignment_and_line_spacing(tmp_path: Path) -> None:
    from pptx import Presentation
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(5))
    blocks = [
        Block(
            kind="text",
            role="body",
            text="hello",
            runs=[TextRun(text="hello")],
            alignment="right",
            line_spacing=1.5,
        )
    ]
    pptx_add_blocks(box.text_frame, blocks)
    paragraph = box.text_frame.paragraphs[0]
    assert paragraph.alignment == PP_ALIGN.RIGHT
    assert paragraph.line_spacing == 1.5


def test_pptx_add_blocks_exact_line_spacing(tmp_path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(5))
    blocks = [
        Block(
            kind="text",
            role="body",
            text="hello",
            runs=[TextRun(text="hello")],
            line_spacing_exact_pt=14.0,
        )
    ]
    pptx_add_blocks(box.text_frame, blocks)
    paragraph = box.text_frame.paragraphs[0]
    assert paragraph.line_spacing == Pt(14)


def test_html_title_uses_title_block_formatting() -> None:

    recipe = Recipe(
        recipe_id="t",
        source_path=Path("/tmp/t.docx"),
        title="Tarte",
        blocks=[
            Block(
                kind="text",
                role="title",
                text="Tarte",
                runs=[TextRun(text="Tarte", font_name="Georgia", font_size_pt=28, color="#123456", bold=True)],
            )
        ],
    )
    html = html_title(recipe)
    assert '<h1 class="recipe-title"' in html
    assert "font-family: Georgia" in html
    assert "font-size: 28.0pt" in html
    assert "color: #123456" in html
    assert "<strong>Tarte</strong>" in html


def test_html_title_plain_fallback_without_title_block() -> None:

    recipe = Recipe(
        recipe_id="t2",
        source_path=Path("/tmp/t2.docx"),
        title="Tarte aux pommes",
        blocks=[Block(kind="text", role="body", text="Ingrédients", runs=[TextRun(text="Ingrédients")])],
    )
    html = html_title(recipe)
    assert html == '<h1 class="recipe-title">Tarte aux pommes</h1>'
