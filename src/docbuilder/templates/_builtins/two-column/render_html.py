"""Two-column HTML renderer."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe


def render_html(recipe: Recipe, ctx: BuildContext, out_dir: Path) -> None:
    """Render a recipe page with ingredients and steps in two columns."""
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    ingredients = recipe.blocks_for("ingredients")
    steps = recipe.blocks_for("steps")
    body = [
        b.text
        for b in recipe.blocks
        if b.role not in {"ingredients", "steps"} and b.kind != "image"
    ]

    left = "\n".join(f"<p>{b.text}</p>" for b in ingredients)
    right = "\n".join(f"<p>{b.text}</p>" for b in steps)
    extra = "\n".join(f"<p>{t}</p>" for t in body)

    content = f"""
<h1>{recipe.title}</h1>
<div class="two-column">
  <div class="col">
    <h2>Ingrédients</h2>
    {left}
  </div>
  <div class="col">
    <h2>Préparation</h2>
    {right}
  </div>
</div>
{extra}
"""

    html = template.render(title=recipe.title, content=content)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(html, encoding="utf-8")
