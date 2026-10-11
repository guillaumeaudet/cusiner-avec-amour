"""Simple HTML renderer matching the reference layout."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.ir.section_role import is_source_attribution
from docbuilder.render.faithful import (
    _html_block_image,
    html_blocks,
    html_title,
    page_relative_dir,
)
from docbuilder.templates.manifest import Margins


def render_html(
    recipe: Recipe, ctx: BuildContext, out_dir: Path, margins: Margins | None = None
) -> None:
    """Render a single recipe page in the default/simple reference layout.

    All text (title, subtitle, headings, lists, notes) is rendered with its
    source .docx formatting via the faithful helpers; the template only
    decides layout (header, columns, image placement).
    """
    margins = margins or Margins()
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_layout.html.j2")

    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    image_base = page_relative_dir(out_dir, ctx.paths.images)

    # Find the first image block to use as the hero image.
    hero_index: int | None = None
    hero_image = None
    for i, block in enumerate(recipe.blocks):
        if block.kind == "image" and block.image:
            hero_index = i
            hero_image = block.image
            break

    hero_html = ""
    if hero_image:
        hero_html = _html_block_image(
            hero_image, css_class="hero-image", image_base=image_base
        )

    # Locate the first ingredient/step/notes section so intro blocks stop there.
    first_section_index: int | None = None
    for i, block in enumerate(recipe.blocks):
        if block.role in {"ingredients", "steps", "notes"}:
            first_section_index = i
            break

    # Find the source subtitle (e.g. 'RECETTE DE CAROLE') before the first section.
    subtitle_index: int | None = None
    subtitle_block = None
    for i, block in enumerate(recipe.blocks):
        if block.role == "title":
            continue
        if first_section_index is not None and i >= first_section_index:
            break
        if block.kind != "image" and _is_source_subtitle_text(block.text):
            subtitle_index = i
            subtitle_block = block
            break

    # Intro blocks: everything before the first section, except title, hero, subtitle, and empty paragraphs.
    intro_blocks = [
        block
        for i, block in enumerate(recipe.blocks)
        if i != hero_index
        and block.role != "title"
        and block.kind != "image"
        and (first_section_index is None or i < first_section_index)
        and i != subtitle_index
        and not _is_empty_text_block(block)
    ]

    ingredients_blocks = [
        block for block in recipe.blocks_for("ingredients") if block.kind == "list"
    ]
    steps_blocks = [
        block for block in recipe.blocks_for("steps") if block.kind == "list"
    ]
    notes_blocks = [
        block
        for block in recipe.blocks_for("notes")
        if block.kind != "image" and not _is_empty_text_block(block)
    ]

    title_html = html_title(recipe)

    subtitle_html = (
        f'<p class="recipe-subtitle">{html_blocks([subtitle_block], image_base=image_base).strip()}</p>'
        if subtitle_block is not None
        else ""
    )

    ingredients_heading_html = _section_heading_html(recipe, "ingredients", "Ingrédients")
    steps_heading_html = _section_heading_html(recipe, "steps", "Préparation")

    content = f"""<div class="recipe-simple">
  <header class="recipe-header">
    <div class="recipe-title-block">
      {title_html}
      {subtitle_html}
    </div>
    {hero_html}
  </header>
  <section class="recipe-intro">
    {html_blocks(intro_blocks, image_base=image_base)}
  </section>
  {ingredients_heading_html}
  <div class="recipe-ingredients">
    {html_blocks(ingredients_blocks, image_base=image_base)}
  </div>
  {steps_heading_html}
  <div class="recipe-steps">
    {html_blocks(steps_blocks, image_base=image_base)}
  </div>
  {f'<section class="recipe-notes">{html_blocks(notes_blocks, image_base=image_base)}</section>' if notes_blocks else ""}
</div>"""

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


def _section_heading_html(recipe: Recipe, role: str, fallback_text: str) -> str:
    """Render the source heading block for a section, or a plain fallback.

    The source's own heading paragraph is rendered with its formatting. When
    the source has no heading for the section, a plain fallback label is
    rendered (no template typography).
    """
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


def _is_source_subtitle_text(text: str | None) -> bool:
    """Return True if ``text`` looks like a source subtitle.

    Delegates to the corpus-wide attribution predicate ("RECETTE DE ...",
    "RECETTE CRÉE(E) PAR ...", etc. — case- and accent-insensitive).
    """
    return is_source_attribution(text)


def _is_empty_text_block(block: Block) -> bool:
    """Return True for text blocks that contain no visible content."""
    if block.kind != "text":
        return False
    if block.text.strip():
        return False
    return not any(run.text.strip() for run in block.runs)
