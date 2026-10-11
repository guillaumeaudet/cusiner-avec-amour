"""Render the .pptx book."""

from typing import TYPE_CHECKING, Any

from pptx import Presentation
from pptx.slide import Slide
from pptx.util import Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.render.front_matter import _usable_paths, render_front_matter_doc
from docbuilder.render.toc import (
    _TOC_RECIPE_PT,
    _TOC_SECTION_PT,
    _TOC_TITLE_PT,
    add_page_numbers,
    build_toc_tree,
    finish_toc_slide,
    plan_toc_pages,
)
from docbuilder.templates.loader import Template

if TYPE_CHECKING:
    from pptx.presentation import Presentation as _Presentation


def _add_toc_pages(
    prs: "_Presentation",
    pages: list[list[tuple[int, str]]],
    page_height_in: float,
) -> list[Any]:
    """Create one TOC slide per planned page and return its paragraphs.

    Paragraphs come back flat in deck order so callers can pair them with the
    slides they jump to. Page 0 is titled "Table des matières"; continuation
    pages get "(suite)".
    """
    from pptx.text.text import _Paragraph

    paragraphs: list[_Paragraph] = []
    for page_idx, page_lines in enumerate(pages):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(
            Inches(0.5),
            Inches(0.5),
            Inches(5),
            Inches(page_height_in - 1.0),
        )
        tf = box.text_frame
        title = "Table des matières" if page_idx == 0 else "Table des matières (suite)"
        tf.text = title
        title_run = tf.paragraphs[0].runs[0]
        title_run.font.size = Pt(_TOC_TITLE_PT)
        title_run.font.bold = True
        for level, text in page_lines:
            p = tf.add_paragraph()
            p.text = text
            p.level = 0 if level == 0 else 1
            run = p.runs[0]
            run.font.size = Pt(_TOC_SECTION_PT if level == 0 else _TOC_RECIPE_PT)
            run.font.bold = level == 0
            paragraphs.append(p)
    return paragraphs


def write_pptx_book(ctx: BuildContext, tree: BookTree, recipes: list[Recipe]) -> None:
    """Write the .pptx book into the staging directory.

    Front-matter pages (title page, dedication, preface) come first, each
    followed by a blank verso, then the TOC pages, then section dividers and
    recipe slides. Every divider is also followed by a fully blank slide so
    its back side prints blank. Slides get a bottom-center page number
    (blanks stay unnumbered but keep their place in the count, like a printed
    book), and TOC lines print the page they target with a dot leader.
    """
    prs = Presentation()
    page_w_in = ctx.config.output.page_width_in
    page_h_in = ctx.config.output.page_height_in
    prs.slide_width = Inches(page_w_in)
    prs.slide_height = Inches(page_h_in)

    blank_slide_ids: set[int] = set()

    # Front matter: one page per configured .docx, then a blank verso so the
    # back side prints blank (the blank keeps its page number in the count).
    for doc_path in _usable_paths(ctx.config.source.front_matter):
        render_front_matter_doc(prs, doc_path, page_w_in, page_h_in)
        prs.slides.add_slide(prs.slide_layouts[6])
        blank_slide_ids.add(prs.slides[-1].slide_id)

    toc_entries = build_toc_tree(tree, recipes)
    recipe_by_id = {r.recipe_id: r for r in recipes}

    # Flat TOC lines in deck order: section headers with their recipes.
    lines: list[tuple[int, str]] = []
    for entry in toc_entries:
        if entry.section_name:
            lines.append((0, entry.section_name))
        for recipe_id in entry.recipe_ids:
            recipe = recipe_by_id[recipe_id]
            # A recipe with an empty source title still needs a TOC line.
            lines.append((1, recipe.title.strip() or recipe.recipe_id))
    pages = plan_toc_pages(lines, page_h_in)

    # TOC pages first: one slide per planned page.
    paragraphs = _add_toc_pages(prs, pages, page_h_in)

    # (TOC paragraph, slide it jumps to), in visible order: content slides are
    # created in the same order the paragraphs were planned, so pairing is a
    # sequential walk.
    toc_lines: list[tuple[Any, Slide]] = []
    pending = iter(paragraphs)
    cover_template: Template = ctx.templates["cover"]

    for entry in toc_entries:
        # Add section divider slide, then a blank verso so its back side
        # prints blank (the blank slide keeps its page number in the count).
        cover_template.pptx_render(entry.section_name, ctx, prs)
        divider_slide = prs.slides[-1]
        prs.slides.add_slide(prs.slide_layouts[6])
        blank_slide_ids.add(prs.slides[-1].slide_id)
        if entry.section_name:
            toc_lines.append((next(pending), divider_slide))

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            template.pptx_render(recipe, ctx, prs)
            toc_lines.append((next(pending), prs.slides[-1]))

    # Page numbers in the TOC need the final slide order, so this runs last.
    finish_toc_slide(prs, toc_lines, tab_pos_emu=Inches(4.95))
    add_page_numbers(prs, skip_slide_ids=blank_slide_ids)
    prs.save(str(ctx.paths.staging / "book.pptx"))
