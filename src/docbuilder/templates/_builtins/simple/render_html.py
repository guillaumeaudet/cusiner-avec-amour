"""Simple HTML renderer."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path) -> None:
    """Render a single recipe page with title + body blocks."""
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    body_parts: list[str] = []
    for block in recipe.blocks:
        if block.kind == "image":
            rel = f"../images/{block.image.local_path.name}" if block.image else ""
            body_parts.append(f'<img src="{rel}" alt="">')
        else:
            body_parts.append(f"<p>{block.text}</p>")

    html = template.render(
        title=recipe.title,
        content=f"<h1>{recipe.title}</h1>\n<section class=\"recipe\">\n"
        + "\n".join(body_parts)
        + "\n</section>",
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(html, encoding="utf-8")
