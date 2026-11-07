"""Render the HTML book preview."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.toc import build_toc_tree
from docbuilder.templates.loader import Template


# Static base stylesheet with page geometry, print media, nav, and layout rules.
# Recipe content typography comes from the source .docx (inline styles emitted
# by the faithful helpers), never from this stylesheet.
_BASE_CSS_PATH = Path("src/docbuilder/render/chrome/static/book.css")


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

    # Write the base layout stylesheet. Recipe content typography is carried
    # inline by the faithful helpers; always overwrite any stale book.css from
    # prior builds.
    base_css = _BASE_CSS_PATH.read_text(encoding="utf-8") if _BASE_CSS_PATH.exists() else ""
    (staging / "book.css").write_text(base_css, encoding="utf-8")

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
    (staging / "index.html").write_text(toc_template.render(sections=sections), encoding="utf-8")

    # Render section divider + recipe pages.
    cover_template: Template = ctx.templates["cover"]
    for entry in toc_entries:
        slug = _section_slug(entry.section_name)
        section_dir = pages_dir / slug
        section_dir.mkdir(parents=True, exist_ok=True)
        cover_template.html_render(
            entry.section_name, ctx, section_dir, chapter_name=entry.chapter_name
        )

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            template.html_render(recipe, ctx, section_dir)
