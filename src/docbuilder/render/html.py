"""Render the HTML book preview."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.config import StyleRole
from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.toc import build_toc_tree
from docbuilder.templates.loader import Template


# Structural tokens whose typography is driven by docbuilder.toml. The generated
# CSS uses global token values only; per-template overrides are applied in the
# PPTX path (Plan 02-03) and are intentionally not emitted for the HTML preview.
_TOKEN_ROLES: list[StyleRole] = [
    "title",
    "section_heading",
    "body",
    "ingredients",
    "steps",
    "notes",
]

# Base font size used to convert point sizes from config into CSS rem units.
_CSS_BASE_PT = 12.0

# Static base stylesheet with page geometry, print media, nav, and layout rules.
_BASE_CSS_PATH = Path("src/docbuilder/render/chrome/static/book.css")


def _section_slug(name: str) -> str:
    """Convert a section name to a URL-safe slug."""
    folded = fold_accent(name)
    return "-".join(folded.lower().split())


def _css_rule(class_names: list[str], token) -> str:
    """Build a CSS rule for one or more class names from a resolved token."""
    selector = ", ".join(class_names)
    lines = [f"{selector} {{"]
    if token.font_family:
        escaped = html.escape(token.font_family)
        lines.append(f'  font-family: "{escaped}", serif;')
    if token.size_pt is not None:
        rem = token.size_pt / _CSS_BASE_PT
        lines.append(f"  font-size: {rem:.3f}rem;")
    if token.color:
        lines.append(f"  color: {token.color};")
    if token.bold is not None:
        lines.append(f"  font-weight: {'bold' if token.bold else 'normal'};")
    if token.italic is not None:
        lines.append(f"  font-style: {'italic' if token.italic else 'normal'};")
    lines.append("}")
    return "\n".join(lines)


def generate_book_css(style_set) -> str:
    """Return a CSS string with token typography rules for the HTML preview.

    Per-template overrides are intentionally omitted here. The HTML preview
    reflects the global ``[styles.<token>]`` configuration; templates that need
    per-template typography will receive it via ``StyleSet.resolve`` in the
    PPTX renderer (Plan 02-03).
    """
    rules: list[str] = [
        "/* Generated token typography — global styles only. */",
        "/* Per-template overrides are applied in the PPTX render path. */",
    ]
    for role in _TOKEN_ROLES:
        token = style_set.resolve(role)
        recipe_class = f"recipe-{role.replace('_', '-')}"
        style_class = f"style-{role.replace('_', '-')}"
        rules.append(_css_rule([f".{recipe_class}", f".{style_class}"], token))
    return "\n\n".join(rules)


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

    # Generate the CSS file from the configured StyleSet, layered over the base
    # layout stylesheet. Always overwrite any stale book.css from prior builds.
    generated_css = generate_book_css(ctx.style_set)
    base_css = _BASE_CSS_PATH.read_text(encoding="utf-8") if _BASE_CSS_PATH.exists() else ""
    (staging / "book.css").write_text(
        f"{generated_css}\n\n{base_css}",
        encoding="utf-8",
    )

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
        cover_template.html_render(entry.section_name, ctx, section_dir)

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            template.html_render(recipe, ctx, section_dir)
