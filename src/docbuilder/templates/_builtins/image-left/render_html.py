"""Image-left HTML renderer."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Recipe
from docbuilder.render.faithful import html_blocks, page_relative_dir
from docbuilder.templates.manifest import Margins


def render_html(
    recipe: Recipe, ctx: BuildContext, out_dir: Path, margins: Margins | None = None
) -> None:
    """Render a recipe page with image floated left."""
    margins = margins or Margins()
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    image_base = page_relative_dir(out_dir, ctx.paths.images)

    parts: list[str] = [f'<h1 class="recipe-title">{html.escape(recipe.title)}</h1>']
    first_image_index = next(
        (i for i, b in enumerate(recipe.blocks) if b.kind == "image"), None
    )
    if first_image_index is not None:
        first_image = recipe.blocks[first_image_index].image
        if first_image:
            rel = f"{image_base}{first_image.local_path.name}"
            alt = first_image.alt_text or ""
            parts.append(
                f'<div class="recipe-image"><img class="left" src="{rel}" alt="{alt}"></div>'
            )

    body_blocks = [
        b
        for i, b in enumerate(recipe.blocks)
        if i != first_image_index and b.role != "title"
    ]
    parts.append(f'<div class="recipe-body">{html_blocks(body_blocks, image_base=image_base, force_style=True)}</div>')

    page_html = template.render(
        title=recipe.title,
        base_path=base_path,
        content='<div class="recipe-image-left">\n' + "\n".join(parts) + "\n</div>",
        margin_top=margins.top,
        margin_bottom=margins.bottom,
        margin_left=margins.left,
        margin_right=margins.right,
        page_width=ctx.config.output.page_width_in,
        page_height=ctx.config.output.page_height_in,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(page_html, encoding="utf-8")
