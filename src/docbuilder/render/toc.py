"""TOC construction, page-number chrome, and PPTX internal link wiring."""

import math
from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING

from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe

if TYPE_CHECKING:
    from pptx.presentation import Presentation
    from pptx.slide import Slide
    from pptx.text.text import _Paragraph, _Run


@dataclass(frozen=True)
class TocEntry:
    section_name: str
    recipe_ids: list[str]
    is_legacy: bool
    # The group shown above the section name on its divider slide ("" when
    # the section answers to no chapter).
    chapter_name: str = ""


# TOC typography (chrome): one section line + N indented recipe lines per
# section, paginated by `plan_toc_pages`. Heights are single-spacing approxima-
# tions (PowerPoint renders ~1.2x the font size per line).
_TOC_TITLE_PT = 22.0
_TOC_SECTION_PT = 13.0
_TOC_RECIPE_PT = 11.5
_TOC_TITLE_GAP_PT = 10.0
_TOC_SECTION_GAP_PT = 6.0
_TOC_RECIPE_GAP_PT = 2.0
_TOC_LEADING = 1.2
# Content box: top margin above the title, bottom margin above the page-number
# footer (which starts at slide_height - 0.6").
_TOC_TOP_IN = 0.5
_TOC_BOTTOM_IN = 0.7
# Generated-TOC textbox geometry (the box is built in render/pptx.py
# `_add_toc_pages` — the planner must agree). The textbox keeps PowerPoint's
# default 0.1" internal insets: wrapping happens at the text area (box minus
# one inset per side) and a:tab positions are measured from its left edge.
_TOC_BOX_LEFT_IN = 0.5
_TOC_BOX_TOP_IN = 0.5
_TOC_BOX_WIDTH_IN = 5.0
_TEXT_INSET_IN = 0.1
_TAB_INSET_IN = 0.05  # page-number tab sits just inside the text area's edge
_TOC_TAB_POS_IN = _TOC_BOX_WIDTH_IN - 2 * _TEXT_INSET_IN - _TAB_INSET_IN
# A p.level=1 recipe paragraph picks up otherStyle's 0.5" level-2 indent,
# narrowing the width its text wraps at.
_TOC_RECIPE_MARL_IN = 0.5
# Width the appended page number can occupy (tab inset + up to 3 digits at
# 10pt): a final line ending inside this zone wraps the number to its own
# line instead of colliding with the text.
_NUMBER_ZONE_IN = 0.3
# Rendered-width calibration: average glyph ≈ 0.62em, space ≈ 0.3em — coarse
# by design. Mixed-case titles run narrower, so estimates err wide:
# over-reserving vertical space, never under-reserving it.
_AVG_CHAR_EM = 0.62
_SPACE_EM = 0.3

TocLine = tuple[int, str]  # (level, text): level 0 = section, 1 = recipe


def _toc_title_height_pt() -> float:
    return _TOC_TITLE_PT * _TOC_LEADING + _TOC_TITLE_GAP_PT


def _toc_line_height_pt(level: int) -> float:
    if level == 0:
        return _TOC_SECTION_PT * _TOC_LEADING + _TOC_SECTION_GAP_PT
    return _TOC_RECIPE_PT * _TOC_LEADING + _TOC_RECIPE_GAP_PT


def _toc_rendered_lines(level: int, text: str, slide_width_in: float) -> int:
    """Physical lines a TOC entry renders at the slide's width.

    The textbox wraps at its text area (box minus default insets); recipe
    lines wrap 0.5" earlier (the level-1 indent). A final line ending inside
    the number zone pushes the appended page number onto its own line —
    counted here so the vertical budget sees it.
    """
    wrap_in = slide_width_in - 2 * _TEXT_INSET_IN
    if level == 1:
        wrap_in -= _TOC_RECIPE_MARL_IN
    size_pt = _TOC_SECTION_PT if level == 0 else _TOC_RECIPE_PT
    units = text.count(" ") * _SPACE_EM + (len(text) - text.count(" ")) * _AVG_CHAR_EM
    width_in = units * size_pt / 72.0
    rendered = max(1, math.ceil(width_in / wrap_in - 1e-9))
    last = width_in - (rendered - 1) * wrap_in
    if last > wrap_in - _NUMBER_ZONE_IN:
        rendered += 1
    return rendered


def plan_toc_pages(
    lines: list[TocLine],
    slide_height_in: float,
    slide_width_in: float | None = None,
) -> list[list[TocLine]]:
    """Pack flat TOC ``lines`` (level 0 = section, 1 = recipe) onto pages.

    A section block (the section line plus all of its recipe lines) is kept
    whole: when it does not fit the remaining space but fits a fresh page, a
    page break is inserted before it. Only a block taller than a full page is
    split across pages. Every page reserves room for a title (page 0 shows
    "Table des matières", continuations show "(suite)"). An empty ``lines``
    yields a single page carrying the title only. ``slide_width_in`` makes
    long entries' wrapping count toward the height budget; without it every
    entry is budgeted as a single rendered line.
    """
    usable_pt = (slide_height_in - _TOC_TOP_IN - _TOC_BOTTOM_IN) * 72
    title_pt = _toc_title_height_pt()
    pages: list[list[TocLine]] = []
    current: list[TocLine] = []
    used = title_pt

    def line_height(level: int, text: str) -> float:
        height = _toc_line_height_pt(level)
        if slide_width_in is not None:
            height *= _toc_rendered_lines(level, text, slide_width_in)
        return height

    def flush() -> None:
        nonlocal current, used
        if current:
            pages.append(current)
            current = []
            used = title_pt

    idx = 0
    while idx < len(lines):
        level, text = lines[idx]
        if level == 0:
            block = line_height(0, text)
            j = idx + 1
            while j < len(lines) and lines[j][0] == 1:
                block += line_height(1, lines[j][1])
                j += 1
            if current and used + block > usable_pt and title_pt + block <= usable_pt:
                flush()
        height = line_height(level, text)
        if current and used + height > usable_pt:
            flush()
        current.append((level, text))
        used += height
        idx += 1
    flush()

    if not pages:
        pages.append([])
    return pages


def build_toc_tree(tree: BookTree, recipes: list[Recipe]) -> list[TocEntry]:
    """Build a flat TOC from the walked tree and parsed recipes.

    Entries preserve the section order from the walker. Each entry lists the
    recipe IDs that belong to that section.
    """
    recipe_by_id = {r.recipe_id: r for r in recipes}
    entries: list[TocEntry] = []
    for section in tree.sections:
        ids = [r.recipe_id for r in section.recipes if r.recipe_id in recipe_by_id]
        entries.append(
            TocEntry(
                section_name=section.name,
                recipe_ids=ids,
                is_legacy=section.is_legacy,
                chapter_name=section.chapter_name,
            )
        )
    return entries


def _wire_run_to_slide(run: "_Run", target_slide: "Slide") -> None:
    """Set an internal slide-jump hyperlink on a run via low-level OOXML."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn

    slide_part = run.part
    target_part = target_slide.part
    rId = slide_part.relate_to(target_part, RT.SLIDE)

    rPr = run._r.get_or_add_rPr()
    # Remove any existing hlinkClick.
    existing = rPr.hlinkClick
    if existing is not None:
        rPr.remove(existing)

    hlink = rPr.add_hlinkClick(rId)
    hlink.set(qn("a:action"), "ppaction://hlinksldjump")


def wire_internal_links(toc_lines: list[tuple["_Paragraph", "Slide"]]) -> None:
    """Wire each TOC paragraph's title run to its target slide.

    ``toc_lines`` maps a TOC paragraph to the slide it jumps to (section
    divider or recipe slide). This MUST be called after all target slides
    have been added.
    """
    for paragraph, target in toc_lines:
        if paragraph.runs:
            _wire_run_to_slide(paragraph.runs[0], target)


def _add_right_leader_tab(paragraph: "_Paragraph", pos_emu: int) -> None:
    """Add a right-aligned dot-leader tab stop at ``pos_emu`` to a paragraph."""
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls, qn

    pPr = paragraph._p.get_or_add_pPr()
    tab_lst = pPr.find(qn("a:tabLst"))
    if tab_lst is None:
        tab_lst = parse_xml(
            f'<a:tabLst {nsdecls("a")}><a:tab pos="{pos_emu}" algn="r" leader="dot"/></a:tabLst>'
        )
        # a:tabLst must precede a:defRPr / a:extLst in the a:pPr child order.
        anchor = pPr.find(qn("a:defRPr"))
        if anchor is not None:
            anchor.addprevious(tab_lst)
        else:
            pPr.append(tab_lst)


def finish_toc_slide(
    presentation: "Presentation",
    toc_lines: list[tuple["_Paragraph", "Slide"]],
    tab_pos_emu: int,
) -> None:
    """Number each TOC line with its target slide's page and link it.

    Printed page numbers are the 0-based deck index (the opener blank is
    page 0), so the number appended after a right-aligned dot-leader tab is
    the target slide's 0-based position. The title run keeps the hyperlink.
    """
    from pptx.util import Pt

    for paragraph, target in toc_lines:
        slide_index = presentation.slides.index(target)
        _add_right_leader_tab(paragraph, tab_pos_emu)
        number_run = paragraph.add_run()
        number_run.text = f"\t{slide_index}"
        number_run.font.size = Pt(10)
    wire_internal_links(toc_lines)


def add_page_numbers(
    presentation: "Presentation",
    skip_slide_ids: "Collection[int]" = (),
) -> None:
    """Stamp each slide with its page number, bottom-center.

    Numbering starts at the first content slide: the cover and the
    book-opening blank sit outside the count, so a slide's page is its
    0-based deck index — the first front-matter (or title) slide is page 1.
    Slides whose id is in ``skip_slide_ids`` (the blank pages after section
    dividers) get no footer but still count in the numbering — like a
    printed book, where an unnumbered blank page keeps its place in the
    sequence.
    """
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    box_w, box_h = Inches(1.0), Inches(0.3)
    center_x = int((presentation.slide_width - box_w) / 2)
    for page_number, slide in enumerate(presentation.slides, start=0):
        if slide.slide_id in skip_slide_ids:
            continue
        box = slide.shapes.add_textbox(
            Emu(center_x),
            Emu(presentation.slide_height - Inches(0.6)),
            box_w,
            box_h,
        )
        text_frame = box.text_frame
        text_frame.word_wrap = False
        text_frame.text = str(page_number)
        paragraph = text_frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.CENTER
        run = paragraph.runs[0]
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
