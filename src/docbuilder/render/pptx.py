"""Render the .pptx book."""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pptx import Presentation
from pptx.slide import Slide
from pptx.util import Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.embed_fonts import (
    EmbeddedFont,
    docx_embedded_fonts,
    embed_fonts_in_presentation,
)
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ingest.index_walker import read_index_flow
from docbuilder.ir.models import Recipe
from docbuilder.logging import get_logger
from docbuilder.render.front_matter import _usable_paths, render_front_matter_doc
from docbuilder.render.toc import (
    _TOC_BOX_LEFT_IN,
    _TOC_BOX_TOP_IN,
    _TOC_BOX_WIDTH_IN,
    _TOC_RECIPE_PT,
    _TOC_SECTION_PT,
    _TOC_TAB_POS_IN,
    _TOC_TITLE_PT,
    add_page_numbers,
    build_toc_tree,
    finish_toc_slide,
    plan_toc_pages,
)
from docbuilder.render.toc_index import (
    TWO_COLUMN_BOTTOM_CLEAR_IN,
    TWO_COLUMN_ENTRY_FONT_SHRINK_PT,
    TWO_COLUMN_HEADER_GAP_PT,
    TWO_COLUMN_SAFETY,
    break_before_set,
    line_height_pt,
    override_line_fonts,
    plan_index_pages,
    plan_two_column_pages,
    read_source_page_box,
    render_index_toc_pages,
    render_two_column_toc_pages,
    shrink_entry_fonts,
    split_header_lines,
    toc_wrap_width_in,
    two_column_box,
)
from docbuilder.templates.loader import Template

if TYPE_CHECKING:
    from pptx.presentation import Presentation as _Presentation

logger = get_logger()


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
            Inches(_TOC_BOX_LEFT_IN),
            Inches(_TOC_BOX_TOP_IN),
            Inches(_TOC_BOX_WIDTH_IN),
            Inches(page_height_in - 1.0),
        )
        tf = box.text_frame
        # Long entries wrap inside the box instead of running through the
        # page number at the right tab stop.
        tf.word_wrap = True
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

    The deck opens on a fully blank page: the physical cover is produced
    outside this tool and neither the cover nor the opening blank carries a
    number. Numbering starts at the first content slide — page 1, an odd
    right-hand page (odd page numbers sit on the right of the bound book,
    even on the left; the blank opener is page 0, even, on the left).

    Front-matter pages (dedication, preface) come next, each followed by a
    blank verso. Then the TOC pages: in index mode the TOC is the original
    INDEX .docx look with deck page numbers added (no links); in folder
    mode it is the generated chrome listing. After that, section dividers
    and recipe slides; every section opens on an odd (right-hand) page, so
    a blank page is padded in front of a divider when the slides so far
    would land it on an even (left-hand) page. Every divider is followed by
    a fully blank slide so its back side prints blank. End-matter pages
    (acknowledgements ...) are appended after the last section, each
    followed by a blank verso. Slides get a bottom-center page number
    (blanks stay unnumbered but keep their place in the count).
    """
    prs = Presentation()
    page_w_in = ctx.config.output.page_width_in
    page_h_in = ctx.config.output.page_height_in
    prs.slide_width = Inches(page_w_in)
    prs.slide_height = Inches(page_h_in)

    blank_slide_ids: set[int] = set()

    # Book-opening blank: fully blank, page 0 of the count. Neither this
    # page nor the printed cover (produced outside this tool) is numbered.
    # Even page numbers sit on left-hand pages, so the book opens on this
    # even blank and the first front-matter (or title) page is page 1 on an
    # odd right-hand page. It carries no footer.
    prs.slides.add_slide(prs.slide_layouts[6])
    blank_slide_ids.add(prs.slides[-1].slide_id)

    # Front matter: one page per configured .docx, then a blank verso so the
    # back side prints blank (the blank keeps its page number in the count).
    _add_matter_pages(
        prs,
        _usable_paths(ctx.config.source.front_matter),
        page_w_in,
        page_h_in,
        blank_slide_ids,
        enhance_cfg=ctx.config.enhance if ctx.config.enhance.enabled else None,
    )

    toc_entries = build_toc_tree(tree, recipes)
    index_mode = ctx.config.source.index is not None
    toc_lines: list[tuple[Any, Slide]] = []
    pending: Any = iter(())  # legacy mode pairs TOC paragraphs with slides

    if index_mode:
        _add_index_toc_pages(ctx, tree, prs, page_h_in, _recipe_slide_counts(ctx, recipes))
    else:
        paragraphs = _add_generated_toc_pages(ctx, toc_entries, recipes, prs, page_h_in)
        pending = iter(paragraphs)

    cover_template: Template = ctx.templates["cover"]

    for entry in toc_entries:
        # A section opens on an odd (right-hand) page. Printed page numbers
        # are the 0-based slide index (the opener blank is page 0), so pad
        # when the slides so far would land the divider on an even
        # (left-hand) page — the blank counts in the page count but carries
        # no footer.
        if len(prs.slides) % 2 == 0:
            prs.slides.add_slide(prs.slide_layouts[6])
            blank_slide_ids.add(prs.slides[-1].slide_id)
        # Add section divider slide, then a blank verso so its back side
        # prints blank (the blank slide keeps its page number in the count).
        cover_template.pptx_render(entry.section_name, ctx, prs, chapter_name=entry.chapter_name)
        divider_slide = prs.slides[-1]
        prs.slides.add_slide(prs.slide_layouts[6])
        blank_slide_ids.add(prs.slides[-1].slide_id)
        if entry.section_name and not index_mode:
            toc_lines.append((next(pending), divider_slide))

        for recipe_id in entry.recipe_ids:
            recipe = next(r for r in recipes if r.recipe_id == recipe_id)
            template = ctx.templates.get(recipe.template_name)
            if template is None:
                template = ctx.templates[ctx.config.templates.default]
            # A recipe may render across several slides (overflow split);
            # the TOC points at its first slide.
            first_slide_index = len(prs.slides)
            template.pptx_render(recipe, ctx, prs)
            first_slide = prs.slides[first_slide_index]
            if not index_mode:
                toc_lines.append((next(pending), first_slide))

    # End matter: same page + blank-verso treatment, after the last section.
    # It sits beyond every TOC reference, so the precomputed numbers hold.
    _add_matter_pages(
        prs,
        _usable_paths(ctx.config.source.end_matter, label="End-matter"),
        page_w_in,
        page_h_in,
        blank_slide_ids,
        enhance_cfg=ctx.config.enhance if ctx.config.enhance.enabled else None,
    )

    if not index_mode:
        # Page numbers in the TOC need the final slide order, so this runs
        # last. Index mode precomputed its numbers instead (no links).
        finish_toc_slide(prs, toc_lines, tab_pos_emu=Inches(_TOC_TAB_POS_IN))
    add_page_numbers(prs, skip_slide_ids=blank_slide_ids)
    prs.save(str(ctx.paths.staging / "book.pptx"))


def _add_matter_pages(
    prs: "_Presentation",
    doc_paths: list[Path],
    page_w_in: float,
    page_h_in: float,
    blank_slide_ids: set[int],
    enhance_cfg=None,
) -> None:
    """Append one rich-text slide per matter .docx, each with a blank verso.

    Used for front matter (before the TOC) and end matter (after the last
    section): every page's back side must print blank, and each blank keeps
    its place in the page count while staying unnumbered.

    Fonts the matter documents embed (faces the book's machines may not
    have installed — Playfair Display…) are re-embedded into the deck so
    PowerPoint flows these pages exactly like Word printed them.
    """
    embedded: list[EmbeddedFont] = []
    for doc_path in doc_paths:
        render_front_matter_doc(
            prs, doc_path, page_w_in, page_h_in, enhance_cfg=enhance_cfg
        )
        prs.slides.add_slide(prs.slide_layouts[6])
        blank_slide_ids.add(prs.slides[-1].slide_id)
        try:
            embedded.extend(docx_embedded_fonts(doc_path))
        except Exception:  # noqa: BLE001 — matter pages still render without embeds
            logger.warning(
                "Matter %s: could not decode embedded fonts; skipping", Path(doc_path).name
            )
    seen: set[tuple[str, str]] = set()
    unique: list[EmbeddedFont] = []
    for font in embedded:
        if (font.typeface, font.style) in seen:
            continue
        seen.add((font.typeface, font.style))
        unique.append(font)
    embed_fonts_in_presentation(prs, unique)


def _add_generated_toc_pages(
    ctx: BuildContext,
    toc_entries: list[Any],
    recipes: list[Recipe],
    prs: "_Presentation",
    page_h_in: float,
) -> list[Any]:
    """Folder-mode TOC: generate chrome lines and paginate them.

    Returns the flat paragraphs in deck order so callers can pair each with
    the slide it jumps to. Page 0 is titled "Table des matières";
    continuation pages get "(suite)".
    """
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
    pages = plan_toc_pages(lines, page_h_in, ctx.config.output.page_width_in)

    # TOC pages first: one slide per planned page.
    return _add_toc_pages(prs, pages, page_h_in)


def _recipe_slide_counts(ctx: BuildContext, recipes: list[Recipe]) -> dict[str, int]:
    """How many slides each recipe renders to, per its template.

    Templates that don't expose ``count_pptx_pages`` count as one slide.
    """
    counts: dict[str, int] = {}
    default_name = ctx.config.templates.default
    for recipe in recipes:
        template = ctx.templates.get(recipe.template_name)
        if template is None:
            template = ctx.templates[default_name]
        count = 1
        if template.page_counter is not None:
            try:
                count = max(1, int(template.page_counter(recipe, ctx)))
            except Exception:
                local_logger = logging.getLogger("docbuilder")
                local_logger.warning(
                    "page count failed for recipe %s; assuming 1 slide", recipe.recipe_id
                )
                count = 1
        counts[recipe.recipe_id] = count
    return counts


def _add_index_toc_pages(
    ctx: BuildContext,
    tree: BookTree,
    prs: "_Presentation",
    page_h_in: float,
    slide_counts: dict[str, int],
) -> None:
    """Index-mode TOC: re-render the INDEX .docx look with page numbers.

    The flow, its page packing and the deck positions are all deterministic,
    so numbers are computed up front — no hyperlinks are added.
    ``slide_counts`` maps recipe_id to its slide count so multi-slide
    recipes shift the numbers that follow them.

    Pages break like the document, not like the deck: the flow is planned
    against the index .docx's own page box (its page size minus its
    margins), one document page per slide. A slide only carries a taller
    column than the deck page allows when the column is clamped (warned).

    With ``[toc] two_column`` the flow re-packs instead into two full-height
    compact columns per slide (see docbuilder.render.toc_index) — same deck
    arithmetic, one slide per planned page pair either way.
    """
    assert ctx.config.source.index is not None
    lines, _ = read_index_flow(
        ctx.config.source.index,
        dict(ctx.config.color_remap),
        dict(ctx.config.font_remap),
    )
    # ``[toc]`` font-family overrides on the TOC's own chrome lines (document
    # title header, section headings). Applied before any planning so the
    # vertical model — line heights are measured from the runs' fonts — sees
    # the overridden faces; entries and blanks keep their source fonts.
    lines = override_line_fonts(
        lines,
        title_font=ctx.config.toc.title_font,
        section_font=ctx.config.toc.section_font,
        doc_title_font=ctx.config.toc.doc_title_font,
    )
    page_w_in, page_h_in, left, top, right, bottom = read_source_page_box(ctx.config.source.index)

    n_front = 1 + 2 * len(_usable_paths(ctx.config.source.front_matter))
    # The slide must hold the column at its top margin; clamps keep the
    # geometry sane for documents whose page box is bigger than the deck's
    # (Letter holds the A4 column with margin to spare).
    box_w_in = page_w_in - left - right
    box_h_in = page_h_in - top - bottom
    if top >= ctx.config.output.page_height_in or left >= ctx.config.output.page_width_in:
        logger.warning("INDEX page box does not fit the deck's page; clamping the TOC box")
        top = min(top, ctx.config.output.page_height_in)
        left = min(left, ctx.config.output.page_width_in)
    if top + box_h_in > ctx.config.output.page_height_in:
        box_h_in = ctx.config.output.page_height_in - top
        logger.warning(
            "INDEX column taller than the deck page (top %.2f + %.2f in); "
            "TOC pages clamp to fit and breaks may move",
            top,
            box_h_in,
        )
    if left + box_w_in > ctx.config.output.page_width_in:
        box_w_in = ctx.config.output.page_width_in - left
        logger.warning("INDEX column wider than the deck page; TOC pages clamp to fit")
    usable_pt = box_h_in * 72
    two_column = ctx.config.toc.two_column
    if two_column:
        # Compact: entry text runs a couple of points under the source's
        # size (planned and rendered from the shrunk flow), the title pours
        # full-width above the first slide's columns, each column keeps
        # safety headroom against a mis-estimated wrap, and every page's
        # columns stop short of the page-number callout at the bottom.
        header_lines, flow = split_header_lines(lines)
        flow = shrink_entry_fonts(flow, TWO_COLUMN_ENTRY_FONT_SHRINK_PT)
        header_pt = sum(line_height_pt(line) for line in header_lines)
        col_w_in, _ = two_column_box(box_w_in)
        column_usable = (usable_pt - TWO_COLUMN_BOTTOM_CLEAR_IN * 72) * TWO_COLUMN_SAFETY
        paired_pages = plan_two_column_pages(
            flow,
            column_usable,
            toc_wrap_width_in(col_w_in),
            first_column_usable_pt=column_usable - header_pt - TWO_COLUMN_HEADER_GAP_PT,
            break_before=break_before_set(ctx.config.toc.break_before),
        )
        page_count = len(paired_pages)
    else:
        flat_pages = plan_index_pages(lines, usable_pt, wrap_width_in=toc_wrap_width_in(box_w_in))
        page_count = len(flat_pages)

    # Recipe slide numbers: front pages + TOC pages, then per section the
    # parity pad (mirroring the padding rule in write_pptx_book — a divider
    # must open on an odd right-hand page: printed page number = 0-based
    # slide index, so the divider needs an odd slide index) + divider +
    # blank verso + one page per recipe slide.
    numbers: dict[tuple[int, int], int] = {}
    cursor = n_front + page_count
    for s_idx, section in enumerate(tree.sections):
        if cursor % 2 == 0:
            cursor += 1  # padding blank so the divider lands on an odd page
        cursor += 2  # divider + blank verso
        for e_idx, stub in enumerate(section.entry_stubs):
            if stub is None:
                continue
            n = slide_counts.get(stub.recipe_id, 1)
            cursor += n
            numbers[(s_idx, e_idx)] = cursor - n
    if two_column:
        render_two_column_toc_pages(
            prs,
            paired_pages,
            (left, top, box_w_in, box_h_in),
            numbers,
            header_lines=header_lines,
            header_height_pt=header_pt,
        )
    else:
        render_index_toc_pages(prs, flat_pages, (left, top, box_w_in, box_h_in), numbers)
