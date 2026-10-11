"""TOC construction, page-number chrome, and PPTX internal link wiring."""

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

TocLine = tuple[int, str]  # (level, text): level 0 = section, 1 = recipe


def _toc_title_height_pt() -> float:
    return _TOC_TITLE_PT * _TOC_LEADING + _TOC_TITLE_GAP_PT


def _toc_line_height_pt(level: int) -> float:
    if level == 0:
        return _TOC_SECTION_PT * _TOC_LEADING + _TOC_SECTION_GAP_PT
    return _TOC_RECIPE_PT * _TOC_LEADING + _TOC_RECIPE_GAP_PT


def plan_toc_pages(
    lines: list[TocLine], slide_height_in: float
) -> list[list[TocLine]]:
    """Pack flat TOC ``lines`` (level 0 = section, 1 = recipe) onto pages.

    A section block (the section line plus all of its recipe lines) is kept
    whole: when it does not fit the remaining space but fits a fresh page, a
    page break is inserted before it. Only a block taller than a full page is
    split across pages. Every page reserves room for a title (page 0 shows
    "Table des matières", continuations show "(suite)"). An empty ``lines``
    yields a single page carrying the title only.
    """
    usable_pt = (slide_height_in - _TOC_TOP_IN - _TOC_BOTTOM_IN) * 72
    title_pt = _toc_title_height_pt()
    pages: list[list[TocLine]] = []
    current: list[TocLine] = []
    used = title_pt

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
            block = _toc_line_height_pt(0)
            j = idx + 1
            while j < len(lines) and lines[j][0] == 1:
                block += _toc_line_height_pt(1)
                j += 1
            if (
                current
                and used + block > usable_pt
                and title_pt + block <= usable_pt
            ):
                flush()
        height = _toc_line_height_pt(level)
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
    """Number each TOC line with its target slide position and link it.

    The number is the 1-based index of the target slide in the deck, appended
    after a right-aligned dot-leader tab. The title run keeps the hyperlink.
    """
    from pptx.util import Pt

    for paragraph, target in toc_lines:
        slide_index = presentation.slides.index(target) + 1
        _add_right_leader_tab(paragraph, tab_pos_emu)
        number_run = paragraph.add_run()
        number_run.text = f"\t{slide_index}"
        number_run.font.size = Pt(10)
    wire_internal_links(toc_lines)


def add_page_numbers(
    presentation: "Presentation",
    skip_slide_ids: "Collection[int]" = (),
) -> None:
    """Stamp each slide with its 1-based page number, bottom-center.

    Slides whose id is in ``skip_slide_ids`` (the blank pages after section
    dividers) get no footer but still count in the numbering — like a printed
    book, where an unnumbered blank page keeps its place in the sequence.
    """
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    box_w, box_h = Inches(1.0), Inches(0.3)
    center_x = int((presentation.slide_width - box_w) / 2)
    for page_number, slide in enumerate(presentation.slides, start=1):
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
