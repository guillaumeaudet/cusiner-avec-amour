"""Two-column HTML renderer."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import (
    html_blocks,
    html_title,
    page_relative_dir,
)
from docbuilder.templates.manifest import Margins


def _section_heading_html(recipe: Recipe, role: str, fallback_text: str) -> str:
    """Render the source heading block for a section, or a plain fallback."""
    heading_block = next(
        (
            b
            for b in recipe.blocks_for(role)  # type: ignore[arg-type]
            if b.kind == "text" and b.text.strip()
        ),
        None,
    )
    if heading_block is not None:
        return html_blocks([heading_block]).strip()
    return f'<h2 class="recipe-section-heading">{html.escape(fallback_text)}</h2>'


def _section_items(recipe: Recipe, role: str) -> list:
    """Return the section's blocks except its heading text block."""
    heading_block = next(
        (
            b
            for b in recipe.blocks_for(role)  # type: ignore[arg-type]
            if b.kind == "text" and b.text.strip()
        ),
        None,
    )
    return [
        b
        for b in recipe.blocks_for(role)  # type: ignore[arg-type]
        if b is not heading_block
    ]


def render_html(
    recipe: Recipe, ctx: BuildContext, out_dir: Path, margins: Margins | None = None
) -> None:
    """Render a recipe page with ingredients and steps in two columns."""
    margins = margins or Margins()
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    image_base = page_relative_dir(out_dir, ctx.paths.images)

    ingredients_heading = _section_heading_html(recipe, "ingredients", "Ingrédients")
    steps_heading = _section_heading_html(recipe, "steps", "Préparation")
    ingredients = _section_items(recipe, "ingredients")
    steps = _section_items(recipe, "steps")
    other_blocks = [
        b
        for b in recipe.blocks
        if b.role not in {"ingredients", "steps", "title"} and b.kind != "image"
    ]

    left = html_blocks(ingredients, image_base=image_base)
    right = html_blocks(steps, image_base=image_base)
    extra = "\n".join(html_blocks([b], image_base=image_base) for b in other_blocks)

    content = f"""
{html_title(recipe)}
<div class="two-column">
  <div class="recipe-ingredients">
    {ingredients_heading}
    {left}
  </div>
  <div class="recipe-steps">
    {steps_heading}
    {right}
  </div>
</div>
{extra}
"""

    page_html = template.render(
        title=recipe.title,
        base_path=base_path,
        content=content,
        margin_top=margins.top,
        margin_bottom=margins.bottom,
        margin_left=margins.left,
        margin_right=margins.right,
        page_width=ctx.config.output.page_width_in,
        page_height=ctx.config.output.page_height_in,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(page_html, encoding="utf-8")
