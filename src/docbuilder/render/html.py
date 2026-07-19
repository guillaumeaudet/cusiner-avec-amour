"""Render the HTML book preview."""

import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.toc import TocEntry, build_toc_tree
from docbuilder.templates.loader import Template


def _section_slug(name: str) -> str:
    """Convert a section name to a URL-safe slug."""
    folded = fold_accent(name)
    return "-".join(folded.lower().split())


def write_html_book(ctx: BuildContext, tree: BookTree, recipes: list[Recipe]) -> None:
    """Write the full HTML book preview into the staging directory."""
    staging = ctx.paths.staging
    images_dir = staging / "images"
    pages_dir = staging / "pages"
    images_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )

    # Copy the CSS file.
    css_src = Path("src/docbuilder/render/chrome/static/book.css")
    if css_src.exists():
        shutil.copy(css_src, staging / "book.css")

    # Build TOC from tree and recipes.
    toc_entries = build_toc_tree(tree, recipes)
    sections = [
        {
            "name": entry.section_name,
            "slug": _section_slug(entry.section_name),
            "recipes": [
                {"id": rid, "title": next(r.title for r in recipes if r.recipe_id == rid)}
                for rid in entry.recipe_ids
            ],
        }
        for entry in toc_entries
    ]

    # Render index.html.
    toc_template = env.get_template("_toc.html.j2")
    (staging / "index.html").write_text(
        toc_template.render(sections=sections), encoding="utf-8"
    )

    # Render section divider + recipe pages.
    cover_template: Template = ctx.templates["cover"]
    for entry in toc_entries:
        slug = _section_slug(entry.section_name)
        section_dir = pages_dir / slug
        section_dir.mkdir(parents=True, exist_ok=True)
        cover_template.html_render(entry.section_name, ctx, section_dir)

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            template.html_render(recipe, ctx, section_dir)
