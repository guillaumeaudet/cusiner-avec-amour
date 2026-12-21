"""Simple HTML renderer matching the reference layout."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.render.continuation import html_continuation_page
from docbuilder.render.faithful import (
    _html_block_image,
    _html_block_open,
    _html_run,
    html_blocks,
    page_relative_dir,
)
from docbuilder.render.header_group import _HEADER_BLANK_PT, header_groups
from docbuilder.render.simple_pages import _is_empty_text_block, plan_simple_pages
from docbuilder.templates.manifest import Margins


def _bounded_group(group: list[Block], *, top: bool, bottom: bool) -> list[Block]:
    """Copy a group's boundary blocks with fixed 12pt/0pt spacing overrides.

    The first block's ``margin-top`` is forced to the blank-line height
    (when a previous section exists) and the last block's ``margin-bottom``
    to 0 so the gap between sections is exactly one 12pt blank line.
    """
    if not group:
        return []
    out = list(group)
    top_updates = {"space_before_pt": _HEADER_BLANK_PT}
    if top:
        if bottom and len(out) == 1:
            top_updates["space_after_pt"] = 0.0
        out[0] = out[0].model_copy(update=top_updates)
    if bottom and len(out) > 1:
        out[-1] = out[-1].model_copy(update={"space_after_pt": 0.0})
    return out


def _title_group_html(title_group: list[Block], recipe: Recipe) -> str:
    """Render every title piece as its own ``<h1>``, bottom-margin zeroed.

    Split titles keep one piece per <h1> (matching the slide's paragraphs);
    the zeroed margin-bottom lets the next header section's margin-top rule
    the gap (one 12pt blank line). Falls back to recipe.title when the
    source has no title blocks.
    """
    if not title_group:
        return f'<h1 class="recipe-title">{html.escape(recipe.title)}</h1>'
    parts = []
    for i, block in enumerate(title_group):
        bounded = block.model_copy(update={"space_after_pt": 0.0})
        open_tag, close_tag = _html_block_open(bounded)
        open_tag = (
            open_tag.replace("<h1", '<h1 class="recipe-title"', 1)
            if block.role == "title"
            else open_tag
        )
        inner = "".join(_html_run(run) for run in block.runs)
        if not inner and block.text:
            inner = html.escape(block.text)
        parts.append(f"{open_tag}{inner}{close_tag}")
    return "\n".join(parts)


def render_html(
    recipe: Recipe,
    ctx: BuildContext,
    out_dir: Path,
    margins: Margins | None = None,
    image_caption: list[Block] | None = None,
) -> None:
    """Render a recipe's preview pages in the default/simple reference layout.

    Page 1 uses the reference layout; when the recipe splits across pages
    (``docbuilder.render.simple_pages``), each continuation page is written
    to ``{recipe_id}-page{N}.html`` as a full-width "(suite)" flow. All text
    is rendered with its source .docx formatting via the faithful helpers;
    the template only decides layout (header, columns, image placement).

    ``image_caption`` (caption templates) renders the given header-note
    block as a caption under the hero image instead of inside the note
    flow.
    """
    margins = margins or Margins()
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )

    page_size = (ctx.config.output.page_width_in, ctx.config.output.page_height_in)
    plan = plan_simple_pages(
        recipe,
        margins=margins,
        page_size=page_size,
        split=ctx.config.templates.split,
        split_overrides=dict(ctx.config.templates.split_overrides),
        subrecipe_split=dict(ctx.config.templates.subrecipe_split),
    )

    for continuation in plan.continuations:
        html_continuation_page(recipe, continuation, out_dir, ctx, env, margins)

    _render_first_page(recipe, ctx, out_dir, env, margins, plan.first, image_caption=image_caption)


def _render_first_page(
    recipe: Recipe,
    ctx: BuildContext,
    out_dir: Path,
    env: Environment,
    margins: Margins,
    first,
    image_caption: list[Block] | None = None,
) -> None:
    """Write the recipe's main preview page (page 1 of the plan).

    ``image_caption`` (caption templates) wraps the hero image and the
    given header-note block in one right-column figure; the block is
    dropped from the note group so it renders only under the image.
    """
    template = env.get_template("_layout.html.j2")

    base_path = page_relative_dir(out_dir, ctx.paths.staging)
    image_base = page_relative_dir(out_dir, ctx.paths.images)

    # Hero image (planner keeps the first image block on page 1).
    hero_image = first.image_block.image if first.image_block is not None else None
    hero_html = ""
    if hero_image:
        if image_caption:
            hero_html = (
                '<figure class="recipe-figure">'
                + _html_block_image(hero_image, css_class="hero-image", image_base=image_base)
                + "<figcaption>"
                + html_blocks(list(image_caption), image_base=image_base)
                + "</figcaption></figure>"
            )
        else:
            hero_html = _html_block_image(hero_image, css_class="hero-image", image_base=image_base)

    # Header-section groups (title / provenance / note) from the pre-section
    # blocks, excluding the hero image and empty paragraphs. The provenance
    # group's run colors go through the build's color remap.
    groups = header_groups(list(first.header_blocks), dict(ctx.config.color_remap))
    title_group, provenance_group, note_group = (list(groups) + [[], [], []])[:3]
    if image_caption:
        caption_keys = {block.text.strip() for block in image_caption}
        note_group = [block for block in note_group if block.text.strip() not in caption_keys]

    # Steps flow: every non-empty block except the section heading (which
    # renders above via `_steps_heading_html`) — sub-headings inside the
    # steps section ("En accompagnement") are source content, not noise.
    steps_heading_block = next(
        (b for b in first.steps_blocks if b.kind == "text" and b.text.strip()),
        None,
    )
    steps_blocks = [
        b
        for b in first.steps_blocks
        if b is not steps_heading_block and not _is_empty_text_block(b)
    ]
    notes_blocks = first.notes_blocks

    title_html = _title_group_html(title_group, recipe)
    if provenance_group:
        subtitle_html = html_blocks(
            _bounded_group(provenance_group, top=bool(title_group), bottom=True),
            image_base=image_base,
        )
        subtitle_html = f'<div class="recipe-subtitle">{subtitle_html}</div>'
    else:
        subtitle_html = ""

    intro_html = ""
    if note_group:
        intro_html = html_blocks(
            _bounded_group(note_group, top=bool(title_group or provenance_group), bottom=False),
            image_base=image_base,
        )

    ingredients_html = _ingredients_html(
        first.ingredient_groups, image_base, first.side_by_side_pairs, first.unit_titles
    )
    steps_heading_html = _steps_heading_html(first.steps_blocks, "Préparation")
    # An empty steps section renders nothing (a header-only page 1 shows no
    # orphaned "Préparation" heading); a heading-only steps section keeps
    # its heading with an empty list box, as before.
    steps_section_html = (
        f'{steps_heading_html}\n  <div class="recipe-steps">\n    '
        f"{html_blocks(steps_blocks, image_base=image_base)}\n  </div>"
        if first.steps_blocks
        else ""
    )
    # Trailing ingredient groups (parser re-routed sections the source
    # types after the steps — "Version Oncle Jacques") render below the
    # steps section, in source position.
    trailing_html = (
        _ingredients_html(first.trailing_ingredient_groups, image_base)
        if first.trailing_ingredient_groups
        else ""
    )

    # The note (anecdote) flows in the header's left column under the
    # title/provenance — the same single header stack the slide renders
    # beside the hero image. Per-recipe "note_full_width" keeps the
    # full-width band below the header instead, matching the slide's
    # note-band special case.
    note_full_width = ctx.config.templates.note_full_width.get(recipe.recipe_id, False)
    if intro_html and not note_full_width:
        intro_column = f'\n      <div class="recipe-intro">\n        {intro_html}\n      </div>'
        intro_section = ""
    else:
        intro_column = ""
        intro_section = (
            f'  <section class="recipe-intro">\n    {intro_html}\n  </section>\n'
            if intro_html
            else ""
        )
    content = f"""<div class="recipe-simple">
  <header class="recipe-header">
    <div class="recipe-title-block">
      {title_html}
      {subtitle_html}{intro_column}
    </div>
    {hero_html}
  </header>
{intro_section}  {ingredients_html}
  {steps_section_html}
  {trailing_html}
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


def _ingredients_html(
    ingredient_groups: list[tuple[Block | None, list[Block]]],
    image_base: str = "",
    pairs: tuple[tuple[int, int], ...] = (),
    unit_titles: tuple[tuple[int, Block], ...] = (),
) -> str:
    """Render every ingredient group as its heading plus its own list box.

    Mirrors the slide renderer's per-group geometry: each group keeps its
    source heading paragraph (or a plain "Ingrédients" fallback for the
    first headingless group) above its items in one
    ``.recipe-ingredients`` box, the next group following below — several
    source ingredient lists ("Ingrédients Gâteau" / "Ingrédients Glace")
    never merge into one anonymous list whose sub-headings vanish.

    ``pairs`` carries the groups the source set side by side in one
    multi-column section ("PARTIE 1" | "PARTIE 2"): each pair renders as
    a ``.recipe-ingredient-pair`` flex row of two half-width
    ``.recipe-ingredient-group`` columns — heading on top, items in a
    single column (not the full-width re-flowed bullet split).

    ``unit_titles`` anchors sub-recipe titles ("Sauce du Diable" in
    "Sauce pour fondue"): each renders as a full-width source-formatted
    heading above its unit's first ingredient group.
    """
    fallback_heading = f'<h2 class="recipe-section-heading">{html.escape("Ingrédients")}</h2>'
    pair_by_left = {left: right for left, right in pairs}
    title_by_group = {g: t for g, t in unit_titles}

    def _group_html(heading: Block | None, items: list[Block], g_idx: int) -> str:
        if heading is not None:
            heading_html = html_blocks([heading]).strip()
        elif not items:
            return ""
        else:
            heading_html = fallback_heading if g_idx == 0 else ""
        list_blocks = [block for block in items if block.kind == "list" or block.text.strip()]
        if list_blocks:
            return (
                f'{heading_html}\n  <div class="recipe-ingredients recipe-ingredients-column">\n    '
                f"{html_blocks(list_blocks, image_base=image_base)}\n  </div>"
            )
        return heading_html

    sections: list[str] = []
    g_idx = 0
    while g_idx < len(ingredient_groups):
        anchor = title_by_group.get(g_idx)
        if anchor is not None:
            sections.append(html_blocks([anchor], image_base=image_base).strip())
        if g_idx in pair_by_left:
            heading, items = ingredient_groups[g_idx]
            r_heading, r_items = ingredient_groups[pair_by_left[g_idx]]
            left = _group_html(heading, items, g_idx)
            right = _group_html(r_heading, r_items, pair_by_left[g_idx])
            sections.append(
                f'<div class="recipe-ingredient-pair">\n    <div class="recipe-ingredient-group">\n    '
                f'{left}\n    </div>\n    <div class="recipe-ingredient-group">\n    {right}\n    </div>\n  </div>'
            )
            g_idx += 2
            continue
        heading, items = ingredient_groups[g_idx]
        if heading is not None:
            heading_html = html_blocks([heading]).strip()
        else:
            # A headingless group with no content renders nothing, like
            # the slide layout skips it.
            if not items:
                g_idx += 1
                continue
            heading_html = fallback_heading if g_idx == 0 else ""
        list_blocks = [block for block in items if block.kind == "list"]
        if list_blocks:
            sections.append(
                f'{heading_html}\n  <div class="recipe-ingredients">\n    '
                f"{html_blocks(list_blocks, image_base=image_base)}\n  </div>"
            )
        elif heading_html:
            # A heading-only group keeps its heading (a source section with
            # no items); a headingless empty group renders nothing, like the
            # slide layout skips it.
            sections.append(heading_html)
        g_idx += 1
    return "\n  ".join(sections)


def _steps_heading_html(steps_blocks: list[Block], fallback_text: str) -> str:
    """Render the source heading block for the steps section, or a fallback."""
    heading_block = next(
        (b for b in steps_blocks if b.kind == "text" and b.text.strip()),
        None,
    )
    if heading_block is not None:
        return html_blocks([heading_block]).strip()
    return f'<h2 class="recipe-section-heading">{html.escape(fallback_text)}</h2>'
