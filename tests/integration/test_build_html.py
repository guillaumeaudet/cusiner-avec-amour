"""Integration test: HTML build output."""

import re
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import PNG_BYTES, _write_docx, make_config_file, make_corpus


def test_build_html(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    index = build_dir / "index.html"
    assert index.exists()
    text = index.read_text(encoding="utf-8")
    assert "Poulet rôti" in text
    assert "a.html" in text
    assert "b.html" in text
    assert "Mousse" in text
    assert "c.html" in text
    assert (build_dir / "book.css").exists()
    css_text = (build_dir / "book.css").read_text(encoding="utf-8")
    # book.css is base layout only: page geometry, print rules, nav. No
    # per-role typography token rules.
    assert "@media print" in css_text
    assert ".recipe-title {" not in css_text
    assert ".style-title" not in css_text
    assert "Georgia" not in css_text
    page = build_dir / "pages" / "plats-principaux" / "a.html"
    assert page.exists()
    page_text = page.read_text(encoding="utf-8")
    assert "Poulet rôti" in page_text
    assert "Sel" in page_text or "Poivre" in page_text or "Cuire" in page_text
    # Pages are two levels deep; static assets and images must be referenced
    # with ../../ so they resolve when the HTML is opened via file://.
    assert 'href="../../book.css"' in page_text
    assert 'href="../../index.html"' in page_text
    assert 'src="../../images/' in page_text


def test_recipe_page_carries_inline_source_styles(tmp_path: Path) -> None:
    """Recipe pages carry inline source styles; config tokens never override them."""
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(
        section / "sample.docx", "Tarte", ["Pâte"], ["Cuire"], image=False, title_color="#123456"
    )

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[styles.title]
color = "#654321"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    # book.css is base layout only: no config colors make it in.
    css = (tmp_path / ".build/book/book.css").read_text(encoding="utf-8")
    assert "#123456" not in css
    assert "#654321" not in css
    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-title"' in text
    # The title run carries its source color inline, not the config color.
    assert "color: #123456" in text
    assert "#654321" not in text


def test_simple_template_layout(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(
        section / "sample.docx",
        "Tarte",
        ["Pâte", "Pommes"],
        ["Cuire"],
        image=True,
        subtitle="RECETTE DE CAROLE",
    )

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-simple"' in text
    assert 'class="recipe-title"' in text
    assert "Tarte" in text
    assert 'class="recipe-subtitle"' in text
    assert "RECETTE DE CAROLE" in text
    assert "RECETTE DE FLORENCE" not in text
    assert 'class="hero-image"' in text
    assert 'src="../../images/' in text
    # Source heading paragraphs render as faithful inline-styled <p> blocks.
    assert "<p style=" in text
    assert ">Ingrédients</span></p>" in text
    assert ">Préparation</span></p>" in text
    assert 'class="recipe-ingredients"' in text
    assert 'class="recipe-steps"' in text
    # The source subtitle should be rendered only once (as the subtitle), not in the intro.
    assert text.count("RECETTE DE CAROLE") == 1


def _write_cropped_hero_docx(path: Path, title: str) -> None:
    """Write a recipe whose hero picture carries a Word ``a:srcRect`` crop.

    The crop metadata (10% off each horizontal side) makes the faithful
    helpers wrap the hero in a ``.cropped-image`` div instead of emitting a
    bare ``<img>``.
    """
    doc = Document()
    doc.add_paragraph(title)
    png_path = path.parent / "shared_image.png"
    png_path.write_bytes(PNG_BYTES)
    doc.add_picture(str(png_path), width=Inches(3.0))
    for blip_fill in doc.element.body.iter(qn("pic:blipFill")):
        src_rect = OxmlElement("a:srcRect")
        src_rect.set("l", "10000")
        src_rect.set("r", "10000")
        stretch = blip_fill.find(qn("a:stretch"))
        if stretch is not None:
            stretch.addprevious(src_rect)
        else:
            blip_fill.append(src_rect)
    doc.save(str(path))


def test_cropped_hero_renders_in_flex_header(tmp_path: Path) -> None:
    """A Word-cropped hero image stays visible in the simple flex header.

    The faithful helpers wrap a cropped hero in a ``.cropped-image`` div
    (the visible frame, clipping an oversized img sized by inline
    crop-window percentages). In the flex header that wrapper is the flex
    item: book.css must size it (flex basis) and must not clamp the inner
    img's percentages — without it the wrapper collapses to 0x0 and
    overflow:hidden erases the hero entirely ("Salade à la dinde ou au
    poulet" rendered with no image).
    """
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_cropped_hero_docx(section / "sample.docx", "Salade à la dinde")

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    header = text.split('<header class="recipe-header">')[1].split("</header>")[0]
    # The hero renders inside the crop wrapper with its inline crop window.
    assert 'class="cropped-image"' in header
    assert "aspect-ratio:" in header
    assert re.search(
        r'<img class="hero-image" src="\.\./\.\./images/[^"]+" alt="" '
        r'style="position:absolute;width:\d',
        header,
    )

    # The stylesheet wires the wrapper: flex-item sizing in the header and
    # no max-* clamping of the crop window (both the simple header variant
    # and the caption figure variant).
    css = (tmp_path / ".build/book/book.css").read_text(encoding="utf-8")
    assert ".recipe-header .cropped-image" in css
    assert ".recipe-header .cropped-image img.hero-image" in css
    assert ".recipe-figure .cropped-image img.hero-image" in css

    # Fit, never fill: no layout rule may crop photo content. The bare
    # hero keeps the fit-in-both caps (45% width, 3.0in height) with its
    # own ratio, and the Word-crop wrapper — a definite-width box whose
    # height derives from the inline aspect-ratio — never gets a
    # max-height clamp (it would break the ratio and stretch the inner
    # percentage-sized img).
    assert "object-fit" not in css
    hero_block = css.split(".recipe-header img.hero-image {", 1)[1].split("}", 1)[0]
    assert "flex: 0 1 auto" in hero_block
    assert "max-width: 45%" in hero_block
    assert "max-height: 3.0in" in hero_block
    wrapper_block = css.split(".recipe-header .cropped-image {", 1)[1].split("}", 1)[0]
    assert "max-height" not in wrapper_block


def test_simple_template_layout_no_subtitle(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(section / "sample.docx", "Tarte", ["Pâte", "Pommes"], ["Cuire"], image=False)

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert 'class="recipe-simple"' in text
    assert 'class="recipe-title"' in text
    assert "Tarte" in text
    assert 'class="recipe-subtitle"' not in text
    assert "RECETTE DE FLORENCE" not in text
    assert "<p style=" in text
    assert ">Ingrédients</span></p>" in text
    assert ">Préparation</span></p>" in text


def test_simple_template_fallback_section_headings(tmp_path: Path) -> None:
    """Sections with no content on the page render no orphan headings.

    A source with no recognized ingredient/steps sections (everything sits
    in the header column, as the slide layout renders it) shows no empty
    "Ingrédients"/"Préparation" heading pair — the preview must not shape
    a layout the book never had.
    """
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    doc = Document()
    doc.add_paragraph("Velouté")
    doc.add_paragraph("Carottes")
    doc.add_paragraph("Cuire 20 minutes.")
    doc.save(str(section / "noheadings.docx"))

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/noheadings.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    # Everything sits in the header stack (title blocks + source text); the
    # empty ingredients/steps sections render no orphan fallback headings.
    assert "Carottes" in text
    assert "Cuire 20 minutes." in text
    assert "<h2 class=" not in text
    assert '<div class="recipe-ingredients">' not in text
    assert '<div class="recipe-steps">' not in text


def test_html_page_uses_template_margins(tmp_path: Path) -> None:
    """The generated page CSS uses the per-template margin values."""
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(
        section / "sample.docx",
        "Tarte",
        ["Pâte", "Pommes"],
        ["Cuire"],
        image=True,
        subtitle="RECETTE DE CAROLE",
    )

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"
page_width_in = 8.5
page_height_in = 11

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    text = page.read_text(encoding="utf-8")
    # The simple built-in template declares 0.75" margins on all sides.
    assert "padding: 0.75in 0.75in 0.75in 0.75in" in text
    assert "@page" in text
    assert "margin: 0.75in 0.75in 0.75in 0.75in" in text


def test_html_page_per_template_margins_override(tmp_path: Path) -> None:
    """A user template can declare asymmetric margins and the page uses them."""
    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    _write_docx(
        section / "sample.docx",
        "Tarte",
        ["Pâte", "Pommes"],
        ["Cuire"],
        image=False,
    )

    templates_dir = tmp_path / "templates"
    custom_dir = templates_dir / "wide"
    custom_dir.mkdir(parents=True)
    (custom_dir / "template.json").write_text(
        '{"name": "wide", "description": "Wide margins", "fields": ["title", "body"], '
        '"margins": {"top": 1.5, "bottom": 1.5, "left": 1.0, "right": 2.0}}',
        encoding="utf-8",
    )
    (custom_dir / "render_html.py").write_text(
        "from pathlib import Path\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "from docbuilder.templates.manifest import Margins\n"
        "def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path, margins: Margins | None = None) -> None:\n"
        "    out_dir.mkdir(parents=True, exist_ok=True)\n"
        '    (out_dir / f"{recipe.recipe_id}.html").write_text(f"MARGINS:{margins.top},{margins.bottom},{margins.left},{margins.right}", encoding="utf-8")\n',
        encoding="utf-8",
    )
    (custom_dir / "render_pptx.py").write_text(
        "from pptx.util import Inches\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "from docbuilder.templates.manifest import Margins\n"
        "def render_pptx(recipe: Recipe, ctx: BuildContext, presentation, margins: Margins | None = None) -> None:\n"
        "    slide = presentation.slides.add_slide(presentation.slide_layouts[6])\n"
        "    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(1))\n"
        '    box.text_frame.text = f"MARGINS:{margins.top},{margins.bottom},{margins.left},{margins.right}"\n',
        encoding="utf-8",
    )

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "wide"
user_dir = "{templates_dir}"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/sample.html"
    text = page.read_text(encoding="utf-8")
    assert "MARGINS:1.5,1.5,1.0,2.0" in text


def test_ingredient_groups_keep_their_own_heading_and_list(tmp_path: Path) -> None:
    """Several ingredient groups never merge into one anonymous list.

    A "Ingrédients Gâteau" / "Ingrédients Glace" recipe renders each
    group's heading above its own list box in the preview — the glaze
    heading must not vanish and its items must not join the cake list
    (mirroring the slide layout and the source document).
    """
    from docx.shared import Pt as DocxPt

    recettes = tmp_path / "Recettes"
    section = recettes / "Entrées"
    section.mkdir(parents=True)
    doc = Document()
    title = doc.add_paragraph("Gâteau aux carottes et ananas")
    title.runs[0].font.size = DocxPt(32)
    heading = doc.add_paragraph("Ingrédients Gâteau")
    heading.runs[0].font.size = DocxPt(16)
    doc.add_paragraph("2 tasses de farine", style="List Bullet")
    heading = doc.add_paragraph("Ingrédients Glace")
    heading.runs[0].font.size = DocxPt(16)
    doc.add_paragraph("¼ tasse de beurre mou", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Glacer le gâteau refroidi.", style="List Number")
    doc.save(str(section / "multi_groups.docx"))

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"

[toc]
order = ["Entrées"]
""",
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    page = tmp_path / ".build/book/pages/entrees/multi_groups.html"
    assert page.exists()
    text = page.read_text(encoding="utf-8")
    assert text.count('<div class="recipe-ingredients">') == 2
    assert "Ingrédients Gâteau" in text
    assert "Ingrédients Glace" in text
    cake_block = text.split('class="recipe-ingredients"')[1]
    glaze_block = text.split('class="recipe-ingredients"')[2]
    assert "farine" in cake_block and "beurre" not in cake_block
    assert "beurre" in glaze_block and "farine" not in glaze_block


def test_build_html_cover_home_page(tmp_path: Path) -> None:
    """With [html] cover_image set, index.html is the cover home page.

    The cover is copied into staging preserving its source extension, the
    TOC list relocates to toc.html, and the home page carries no recipe
    links.
    """
    make_corpus(tmp_path)
    cover = tmp_path / "Bookcover.png"
    cover.write_bytes(PNG_BYTES)
    config = make_config_file(tmp_path)
    config.write_text(
        config.read_text(encoding="utf-8") + f'\n[html]\ncover_image = "{cover.as_posix()}"\n',
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    # The cover is staged next to the recipe images, extension preserved.
    assert (build_dir / "images" / "cover.png").is_file()
    index = (build_dir / "index.html").read_text(encoding="utf-8")
    assert 'src="images/cover.png"' in index
    # The home page is the cover only: no TOC list on it.
    assert "Poulet rôti" not in index

    # The TOC list moved to toc.html with its section/recipe links intact.
    toc = (build_dir / "toc.html").read_text(encoding="utf-8")
    assert "Poulet rôti" in toc
    assert "pages/plats-principaux/a.html" in toc
    assert "Mousse" in toc
    assert "pages/desserts/c.html" in toc


def test_build_html_cover_home_page_jpg_extension(tmp_path: Path) -> None:
    """A .jpg cover keeps its extension (the key accepts PNG/JPG)."""
    make_corpus(tmp_path)
    cover = tmp_path / "Bookcover.jpg"
    cover.write_bytes(PNG_BYTES)
    config = make_config_file(tmp_path)
    config.write_text(
        config.read_text(encoding="utf-8") + f'\n[html]\ncover_image = "{cover.as_posix()}"\n',
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    assert (build_dir / "images" / "cover.jpg").is_file()
    index = (build_dir / "index.html").read_text(encoding="utf-8")
    assert 'src="images/cover.jpg"' in index


def test_build_html_without_cover_keeps_toc_index(tmp_path: Path) -> None:
    """Unset cover_image: current behavior exactly (index = TOC list)."""
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    assert (build_dir / "index.html").is_file()
    assert not (build_dir / "toc.html").exists()
    index = (build_dir / "index.html").read_text(encoding="utf-8")
    assert "Poulet rôti" in index
    assert 'src="images/cover' not in index
