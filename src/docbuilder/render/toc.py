"""TOC construction and PPTX internal link wiring."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe

if TYPE_CHECKING:
    from pptx.presentation import Presentation
    from pptx.slide import Slide
    from pptx.text.text import _Run


@dataclass(frozen=True)
class TocEntry:
    section_name: str
    recipe_ids: list[str]
    is_legacy: bool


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
    from pptx.oxml.ns import qn
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT

    slide_part = run.part
    target_part = target_slide.part
    rId = slide_part.relate_to(target_part, RT.SLIDE)

    rPr = run._r.get_or_add_rPr()
    # Remove any existing hlinkClick.
    existing = rPr.hlinkClick
    if existing is not None:
        rPr._remove_hlinkClick(existing)  # type: ignore[call-arg]

    hlink = rPr.add_hlinkClick(rId)
    hlink.set(qn("a:action"), "ppaction://hlinksldjump")


def wire_internal_links(
    presentation: "Presentation", toc_slide: "Slide", target_map: dict[str, "Slide"]
) -> None:
    """Wire each TOC entry's run to its target slide.

    The map keys are the visible TOC text (section names and recipe titles).
    This MUST be called after all target slides have been added.
    """
    if not toc_slide.shapes:
        return
    shape = toc_slide.shapes[0]
    if not shape.has_text_frame:
        return
    text_frame = shape.text_frame  # type: ignore[attr-defined]
    for paragraph in text_frame.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        target = target_map.get(text)
        if target is None:
            continue
        for run in paragraph.runs:
            _wire_run_to_slide(run, target)
            break
