"""Header-section grouping for the simple recipe template.

The pre-section header (top-left: title pieces, provenance lines, free-text
note) carries hand-typed spacing that varies wildly across the corpus
(0/5/6/24pt, sometimes none at all). To make it consistent, its blocks are
split into three sections — title pieces, provenance ("RECETTE ..."), and
the free-text note — and renderers put exactly one blank line of
``_HEADER_BLANK_PT`` height between adjacent sections. Spacing *inside* a
section keeps the source's own values.

When a ``color_remap`` table is passed in, run colors of the *provenance*
blocks are find/replaced at render time (title and note runs keep the
source's own colors).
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


def _color_key(color: str) -> str:
    """Normalize a hex color to ``#rrggbb`` for remap lookup (tolerant)."""
    hex_part = color.strip().lstrip("#").lower()
    if len(hex_part) == 3:
        hex_part = "".join(c * 2 for c in hex_part)
    return f"#{hex_part}"


def _remap_run_colors(blocks: list[Block], remap: dict[str, str]) -> list[Block]:
    """Find/replace run colors on ``blocks`` per ``remap`` (old → new).

    Colors not present in the table pass through unchanged, as do blocks
    without colored runs. Returns new Block/TextRun copies; inputs are never
    mutated.
    """
    if not remap:
        return blocks
    remapped: list[Block] = []
    for block in blocks:
        if not block.runs or not any(run.color for run in block.runs):
            remapped.append(block)
            continue
        runs = [
            (
                run.model_copy(update={"color": remap[_color_key(run.color)]})
                if run.color and _color_key(run.color) in remap
                else run
            )
            for run in block.runs
        ]
        remapped.append(block.model_copy(update={"runs": runs}))
    return remapped


def header_sections(
    blocks: list[Block], color_remap: dict[str, str] | None = None
) -> tuple[list[Block], list[Block], list[Block]]:
    """Split pre-section header blocks into (title, provenance, note) lists.

    Same split as ``header_groups``, but each section is always present
    (possibly empty) at its fixed position, so renderers can treat the
    note section on its own (e.g. the simple template's full-width-note
    special case). When ``color_remap`` is given, the provenance blocks'
    run colors are find/replaced through it (see module docstring).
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

    provenance = _remap_run_colors(provenance, color_remap or {})
    return titles, provenance, notes


def header_groups(
    blocks: list[Block], color_remap: dict[str, str] | None = None
) -> tuple[list[Block], ...]:
    """Split pre-section header blocks into title / provenance / note groups.

    Within-title, provenance lines (whatever their style) and
    name-typed-in-title-style continuations pass — e.g. "MONIQUE BRETON"
    after a "RECETTE DE MON AMIE" line, or an all-caps second line of the
    person's name ("BRIGITTE") — are kept attached to their section, so the
    visible sections match the source's. Empty sections are omitted.
    ``color_remap`` behaves as in :func:`header_sections`.
    """
    return tuple(g for g in header_sections(blocks, color_remap) if g)
