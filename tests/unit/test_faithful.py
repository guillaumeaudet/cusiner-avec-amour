"""Unit tests for the faithful rendering helpers."""

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from pptx import Presentation

from docbuilder.ir.images import extract_images
from docbuilder.ir.models import Block, Image, Recipe, TextRun
from docbuilder.render.faithful import (
    _html_block_image,
    html_block,
    html_blocks,
    html_title,
    pptx_add_blocks,
    pptx_add_image,
)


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
        Block(
            kind="list",
            role="ingredients",
            text="a",
            runs=[TextRun(text="a")],
            is_ordered_list=False,
        ),
        Block(
            kind="list",
            role="ingredients",
            text="b",
            runs=[TextRun(text="b")],
            is_ordered_list=False,
        ),
        Block(kind="list", role="steps", text="c", runs=[TextRun(text="c")], is_ordered_list=True),
    ]
    html = html_blocks(blocks)
    assert html.count("<ul>") == 1
    assert html.count("</ul>") == 1
    assert html.count("<ol>") == 1
    assert html.count("</ol>") == 1
    assert html.count("<li>") == 3


def test_html_blocks_ordered_numbering_continues_across_text() -> None:
    """A sub-heading between ordered steps keeps the numbering running.

    Mirrors ``pptx_add_blocks``: only a bullet group restarts the count;
    a text block between two ordered groups does not.
    """
    steps = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2)
    ]
    subheading = Block(kind="text", role="steps", text="En accompagnement")
    rest = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (3, 4)
    ]
    html = html_blocks([*steps, subheading, *rest])
    assert '<ol start="3">' in html


def test_html_blocks_ordered_numbering_restarts_after_bullets() -> None:
    """A bullet group between ordered steps restarts the numbering."""
    ordered = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2)
    ]
    bullets = [
        Block(kind="list", role="ingredients", text=f"{i} tasse de sucre", is_ordered_list=False)
        for i in (1, 2)
    ]
    rest = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2)
    ]
    html = html_blocks([*ordered, *bullets, *rest])
    # Only the first <ol> carries a start attribute here (none at all:
    # the flow starts at 1); the post-bullet <ol> restarts at 1.
    assert "<ol>" in html
    assert "start=" not in html


def test_html_blocks_ordered_start_applies_to_first_group() -> None:
    """``ordered_start`` numbers the flow's first ordered group."""
    steps = [
        Block(kind="list", role="steps", text=f"étape {i}", is_ordered_list=True) for i in (1, 2)
    ]
    html = html_blocks(steps, ordered_start=5)
    assert '<ol start="6">' in html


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
                runs=[
                    TextRun(
                        text="Tarte",
                        font_name="Georgia",
                        font_size_pt=28,
                        color="#123456",
                        bold=True,
                    )
                ],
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
        blocks=[
            Block(kind="text", role="body", text="Ingrédients", runs=[TextRun(text="Ingrédients")])
        ],
    )
    html = html_title(recipe)
    assert html == '<h1 class="recipe-title">Tarte aux pommes</h1>'


def _real_image(tmp_path: Path, fixtures_dir: Path) -> Image:
    """Return an Image extracted from the hero fixture, with real bytes."""
    images = extract_images(
        Document(str(fixtures_dir / "hero_image_recipe.docx")), tmp_path / "images"
    )
    assert images, "expected the hero fixture to contain one image"
    return images[0]


def test_pptx_add_image_applies_document_edits(tmp_path: Path, fixtures_dir: Path) -> None:
    from pptx.util import Emu

    image = _real_image(tmp_path, fixtures_dir)
    edited = image.model_copy(
        update={
            "crop_left": 0.25,
            "crop_top": 0.1,
            "rotation_deg": 90.0,
            "flip_h": True,
        }
    )
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    picture = pptx_add_image(slide, edited, 0, 0, width=Emu(914400), height=Emu(914400))
    assert picture.crop_left == 0.25
    assert picture.crop_top == 0.1
    assert picture.rotation == 90.0
    xfrm = picture._element.spPr.find(qn("a:xfrm"))
    assert xfrm is not None
    assert xfrm.get("flipH") == "1"


def test_pptx_add_image_untouched_without_edits(tmp_path: Path, fixtures_dir: Path) -> None:
    from pptx.util import Emu

    image = _real_image(tmp_path, fixtures_dir)
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    picture = pptx_add_image(slide, image, 0, 0, width=Emu(914400), height=Emu(914400))
    assert picture.crop_left == 0.0
    assert picture.rotation == 0.0
    xfrm = picture._element.spPr.find(qn("a:xfrm"))
    assert xfrm is not None
    assert xfrm.get("flipH") is None


def test_html_block_image_cropped_uses_clip_wrapper(tmp_path: Path, fixtures_dir: Path) -> None:
    image = _real_image(tmp_path, fixtures_dir)
    assert image.width_emu and image.height_emu
    edited = image.model_copy(update={"crop_left": 0.25, "crop_top": 0.1})
    html = _html_block_image(edited, image_base="../images/")
    assert 'class="cropped-image"' in html
    assert "overflow:hidden" in html
    assert "width:133.3333%" in html  # 1 / (1 - 0.25) keeps aspect correct
    assert "height:111.1111%" in html  # 1 / (1 - 0.1)
    assert "left:-33.3333%" in html
    assert "top:-11.1111%" in html


def test_html_block_image_uncropped_is_plain_img(tmp_path: Path, fixtures_dir: Path) -> None:
    image = _real_image(tmp_path, fixtures_dir)
    html = _html_block_image(image, image_base="../images/")
    assert "cropped-image" not in html
    assert html.startswith("<img")


def test_html_block_image_negative_crop_is_clamped(tmp_path: Path, fixtures_dir: Path) -> None:
    """CSS cannot paint beyond the source edge; negative crops clamp to plain crops."""
    image = _real_image(tmp_path, fixtures_dir)
    edited = image.model_copy(update={"crop_left": -0.0923, "crop_right": 0.2})
    html = _html_block_image(edited, image_base="../images/")
    # vis_w = 1 - 0 (clamped) - 0.2 = 0.8 → source shown at 125%, offset 0.
    assert "width:125.0000%" in html
    assert "left:-0.0000%" in html
