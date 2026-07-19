"""Image-left HTML renderer."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path) -> None:
    """Render a recipe page with image floated left."""
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    parts: list[str] = [f"<h1>{recipe.title}</h1>"]
    first_image = next((b.image for b in recipe.blocks if b.kind == "image"), None)
    if first_image:
        rel = f"../images/{first_image.local_path.name}"
        parts.append(f'<img class="left" src="{rel}" alt="">')

    for block in recipe.blocks:
        if block.kind == "image":
            continue
        parts.append(f"<p>{block.text}</p>")

    html = template.render(
        title=recipe.title,
        content='<div class="image-left">\n' + "\n".join(parts) + "\n</div>",
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(html, encoding="utf-8")
