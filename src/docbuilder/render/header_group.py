"""Header-section grouping for the simple recipe template.

The pre-section header (top-left: title pieces, provenance lines, free-text
note) carries hand-typed spacing that varies wildly across the corpus
(0/5/6/24pt, sometimes none at all). To make it consistent, its blocks are
split into three sections — title pieces, provenance ("RECETTE ..."), and
the free-text note — and renderers put exactly one blank line of
``_HEADER_BLANK_PT`` height between adjacent sections. Spacing *inside* a
section keeps the source's own values.
"""

from docbuilder.ir.models import Block
from docbuilder.ir.section_role import fold_accent, is_source_attribution

# Height of the blank line inserted between header sections (12pt).
_HEADER_BLANK_PT = 12.0

# Provenance lines may be typed in the title style with variants the shared
# prefix list misses ("RECETTE D'ÉDOUARD") — any leading "RECETTE" word marks
# a provenance line for this template too.
_PROVENANCE_PREFIX = "recette"


def _is_provenance(text: str) -> bool:
    return is_source_attribution(text) or (
        fold_accent(text.strip()).startswith(_PROVENANCE_PREFIX) and len(text.strip()) < 40
    )


def header_sections(blocks: list[Block]) -> tuple[list[Block], list[Block], list[Block]]:
    """Split pre-section header blocks into (title, provenance, note) lists.

    Same split as ``header_groups``, but each section is always present
    (possibly empty) at its fixed position, so renderers can treat the
    note section on its own (e.g. the simple template's full-width-note
    special case).
    """
    titles: list[Block] = []
    provenance: list[Block] = []
    notes: list[Block] = []
    phase = "title"

    for block in blocks:
        text = block.text if block.kind != "image" else ""

        if phase == "title":
            if (
                block.kind == "text"
                and block.role == "title"
                and text.strip()
                and not _is_provenance(text)
            ):
                titles.append(block)
                continue
            phase = "provenance" if text.strip() and _is_provenance(text) else "note"

        if phase == "provenance":
            continuation = text.strip() and (
                (_is_provenance(text) if block.kind == "text" else False)
                or (block.kind == "text" and block.role == "title")
                or (text == text.upper() and len(text) <= 40)
            )
            if continuation:
                provenance.append(block)
                continue
            phase = "note"

        notes.append(block)

    return titles, provenance, notes


def header_groups(blocks: list[Block]) -> tuple[list[Block], ...]:
    """Split pre-section header blocks into title / provenance / note groups.

    Within-title, provenance lines (whatever their style) and
    name-typed-in-title-style continuations pass — e.g. "MONIQUE BRETON"
    after a "RECETTE DE MON AMIE" line, or an all-caps second line of the
    person's name ("BRIGITTE") — are kept attached to their section, so the
    visible sections match the source's. Empty sections are omitted.
    """
    return tuple(g for g in header_sections(blocks) if g)
