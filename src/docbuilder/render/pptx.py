"""Render the .pptx book."""

from pptx import Presentation
from pptx.slide import Slide
from pptx.util import Inches

from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.render.toc import build_toc_tree, wire_internal_links
from docbuilder.templates.loader import Template


def write_pptx_book(ctx: BuildContext, tree: BookTree, recipes: list[Recipe]) -> None:
    """Write the .pptx book into the staging directory.

    TOC slide is added first, then section dividers, then recipe slides. Internal
    hyperlinks are wired after all slides exist.
    """
    prs = Presentation()
    prs.slide_width = Inches(ctx.config.output.page_width_in)
    prs.slide_height = Inches(ctx.config.output.page_height_in)

    # TOC slide first.
    toc_slide = prs.slides.add_slide(prs.slide_layouts[6])
    toc_box = toc_slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(8))
    toc_tf = toc_box.text_frame
    toc_tf.text = "Table des matières"

    toc_entries = build_toc_tree(tree, recipes)
    # Maps visible TOC text to the target slide.
    target_map: dict[str, Slide] = {}

    cover_template: Template = ctx.templates["cover"]

    for entry in toc_entries:
        # Add section divider slide.
        cover_template.pptx_render(entry.section_name, ctx, prs)
        if entry.section_name:
            target_map[entry.section_name] = prs.slides[-1]
            p = toc_tf.add_paragraph()
            p.text = entry.section_name
            p.level = 0

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            template.pptx_render(recipe, ctx, prs)
            target_map[recipe.title] = prs.slides[-1]
            p = toc_tf.add_paragraph()
            p.text = recipe.title
            p.level = 1

    wire_internal_links(prs, toc_slide, target_map)
    prs.save(str(ctx.paths.staging / "book.pptx"))
