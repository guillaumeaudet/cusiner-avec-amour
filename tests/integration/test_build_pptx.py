"""Integration test: PPTX build output."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file, make_corpus


def _make_config_with_styles(tmp_path: Path, template: str, extra_toml: str) -> Path:
    """Write a docbuilder.toml that uses ``template`` and appends style config."""
    config = f"""
[source]
root = "{tmp_path / "Recettes"}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "{template}"

{extra_toml}
"""
    path = tmp_path / "docbuilder.toml"
    path.write_text(config, encoding="utf-8")
    return path


def _find_title_run(prs: Presentation, title: str):
    """Return the first run whose text contains ``title`` in a recipe slide.

    Skips the TOC slide and section-divider slides at the start of the deck.
    """
    # Break-into deck: slide 1 is the book-opening blank, slide 2 the TOC,
    # slide 3 a parity pad, slide 4 the first divider; a blank verso has no
    # shapes.
    for slide in list(prs.slides)[4:]:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if title in run.text:
                        return run
    raise AssertionError(f"Title run for {title!r} not found")


def test_build_pptx(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    assert pptx.exists()
    assert pptx.stat().st_size > 0

    prs = Presentation(str(pptx))
    # 1 opening blank + 1 TOC + 1 parity pad (first divider opens on an odd
    # page) + 2 × (divider + blank verso) + 4 recipes = 11 slides
    assert len(prs.slides) == 11

    # TOC slide should have internal links to non-None slides.
    toc_slide = prs.slides[1]
    toc_tf = toc_slide.shapes[0].text_frame
    linked = 0
    for paragraph in toc_tf.paragraphs:
        for run in paragraph.runs:
            hlink = run.hyperlink
            if hlink._hlinkClick is not None:
                linked += 1
                break
    assert linked >= 4


def test_build_pptx_toc_wraps_clear_of_the_number(tmp_path: Path) -> None:
    """Generated-mode TOC frames wrap long titles inside the text area, and
    the page-number tab stop sits inside that wrap width — a long title can
    never run through its page number."""
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    shape = prs.slides[1].shapes[0]
    assert shape.text_frame.word_wrap is True

    # Tab stops are measured from the text area (box minus default 0.1"
    # insets): each one must land inside the wrap width.
    text_area_w = shape.width - 2 * 91440
    found = 0
    for paragraph in shape.text_frame.paragraphs:
        pPr = paragraph._p.find(qn("a:pPr"))
        if pPr is None:
            continue
        for tab in pPr.findall(qn("a:tabLst") + "/" + qn("a:tab")):
            found += 1
            assert 0 < int(tab.get("pos")) <= text_area_w
    assert found > 0  # the TOC numbers every line


def test_build_pptx_source_title_formatting_wins(tmp_path: Path) -> None:
    """Source run formatting wins; config [styles.title] never touches recipe titles."""
    recettes = make_corpus(tmp_path)
    plats = recettes / "Plats principaux"
    _write_docx(
        plats / "a.docx",
        "Poulet rôti",
        ["Sel", "Poivre"],
        ["Cuire"],
        image=True,
        title_color="#123456",
        title_size_pt=26,
    )
    config = _make_config_with_styles(
        tmp_path,
        "simple",
        '[styles.title]\ncolor = "#654321"',
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    prs = Presentation(str(pptx))
    run = _find_title_run(prs, "Poulet rôti")
    assert run.font.color.rgb == RGBColor.from_string("123456")
    assert run.font.size.pt == 26


def test_build_pptx_config_bold_does_not_apply(tmp_path: Path) -> None:
    """Config bold tokens no longer apply to recipe titles."""
    make_corpus(tmp_path)
    config = _make_config_with_styles(
        tmp_path,
        "image-top",
        "[template_overrides.image-top.title]\nbold = true",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    prs = Presentation(str(pptx))
    run = _find_title_run(prs, "Poulet rôti")
    assert run.font.bold is not True


def test_build_pptx_uses_template_margins(tmp_path: Path) -> None:
    """A custom template's declared margins are reflected in PPTX shape positions."""
    from pptx.util import Inches

    make_corpus(tmp_path)
    templates_dir = tmp_path / "templates"
    custom_dir = templates_dir / "offset"
    custom_dir.mkdir(parents=True)
    (custom_dir / "template.json").write_text(
        '{"name": "offset", "description": "Margin test", "fields": ["title", "body"], '
        '"margins": {"top": 1.0, "bottom": 1.0, "left": 1.0, "right": 1.0}}',
        encoding="utf-8",
    )
    (custom_dir / "render_pptx.py").write_text(
        "from pptx.util import Inches\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "from docbuilder.templates.manifest import Margins\n"
        "def render_pptx(recipe: Recipe, ctx: BuildContext, presentation, margins: Margins | None = None) -> None:\n"
        "    slide = presentation.slides.add_slide(presentation.slide_layouts[6])\n"
        "    box = slide.shapes.add_textbox(Inches(margins.left), Inches(margins.top), Inches(5), Inches(1))\n"
        "    box.text_frame.text = recipe.title\n",
        encoding="utf-8",
    )
    (custom_dir / "render_html.py").write_text(
        "from pathlib import Path\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path) -> None:\n"
        "    out_dir.mkdir(parents=True, exist_ok=True)\n"
        '    (out_dir / f"{recipe.recipe_id}.html").write_text("ok", encoding="utf-8")\n',
        encoding="utf-8",
    )

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "offset"
user_dir = "{templates_dir}"
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    pptx = tmp_path / ".build/book" / "book.pptx"
    prs = Presentation(str(pptx))
    title_shape = None
    for slide in list(prs.slides)[4:]:
        for shape in slide.shapes:
            if shape.has_text_frame and "Poulet rôti" in shape.text_frame.text:
                title_shape = shape
                break
        if title_shape is not None:
            break
    assert title_shape is not None
    assert title_shape.left == Inches(1.0)
    assert title_shape.top == Inches(1.0)
