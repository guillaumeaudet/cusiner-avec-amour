"""Cover HTML renderer for section divider pages."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.render.faithful import page_relative_dir


def render_html(section_name: str, ctx: BuildContext, out_dir: Path) -> None:
    """Render a section divider page."""
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_section_divider.html.j2")
    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    html = template.render(section_name=section_name, base_path=base_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
