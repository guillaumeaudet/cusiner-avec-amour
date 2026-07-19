"""Integration test: user template override surfaces in HTML and PPTX."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def test_template_override(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config_path = make_config_file(tmp_path)

    # Override the default template via a user template.
    templates_dir = tmp_path / "templates" / "myoverride"
    templates_dir.mkdir(parents=True)
    (templates_dir / "template.json").write_text(
        '{"name": "myoverride", "description": "Test override", "fields": ["title", "body"]}',
        encoding="utf-8",
    )
    (templates_dir / "render_html.py").write_text(
        "from pathlib import Path\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path) -> None:\n"
        "    out_dir.mkdir(parents=True, exist_ok=True)\n"
        '    (out_dir / f"{recipe.recipe_id}.html").write_text("MY-OVERRIDE-MARKER", encoding="utf-8")\n',
        encoding="utf-8",
    )
    (templates_dir / "render_pptx.py").write_text(
        "from pptx.util import Inches\n"
        "from docbuilder.context import BuildContext\n"
        "from docbuilder.ir.models import Recipe\n"
        "def render_pptx(recipe: Recipe, ctx: BuildContext, presentation) -> None:\n"
        "    slide = presentation.slides.add_slide(presentation.slide_layouts[6])\n"
        "    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(1))\n"
        '    box.text_frame.text = "MY-OVERRIDE-MARKER: " + recipe.title\n',
        encoding="utf-8",
    )

    # Update config to point at user template dir and use myoverride as default.
    config_text = config_path.read_text(encoding="utf-8")
    config_text = config_text.replace(
        'default = "image-top"',
        'default = "myoverride"\nuser_dir = "' + str(templates_dir.parent) + '"',
    )
    config_path.write_text(config_text, encoding="utf-8")

    result = CliRunner().invoke(app, ["build", "--config", str(config_path)])
    assert result.exit_code == 0, result.output

    build_dir = tmp_path / ".build/book"
    html = (build_dir / "pages" / "plats-principaux" / "a.html").read_text(encoding="utf-8")
    assert "MY-OVERRIDE-MARKER" in html

    prs = Presentation(str(build_dir / "book.pptx"))
    titles = " ".join(
        s.shapes[0].text_frame.text for s in prs.slides if s.shapes and s.shapes[0].has_text_frame
    )
    assert "MY-OVERRIDE-MARKER" in titles
