"""Header-section grouping for the simple recipe template.

The pre-section header (top-left: title pieces, provenance lines, free-text
note) carries hand-typed spacing that varies wildly across the corpus
(0/5/6/24pt, sometimes none at all). To make it consistent, its blocks are
split into three sections — title pieces, provenance ("RECETTE ..."), and
the free-text note — and renderers put exactly one blank line of
``_HEADER_BLANK_PT`` height between adjacent sections. Spacing *inside* a
section is normalized: paragraph gaps are zeroed and line spacing forced
to single, and soft-break-only lines trimmed off the section edges, so every
recipe renders the header with identical spacing — the
only vertical gap is the ``_HEADER_BLANK_PT`` blank line between sections.

When a ``color_remap`` table is passed in, run colors of the *provenance*
blocks are find/replaced at render time (title and note runs keep the
source's own colors).
"""

from docbuilder.ir.models import Block, TextRun
from docbuilder.ir.section_role import is_provenance_line

# Height of the blank line inserted between header sections (12pt).
_HEADER_BLANK_PT = 12.0

# A provenance *continuation* line must stay a plausible attribution: a
# short "RECETTE ..." line (or an all-caps name line) right after one.
# Anecdotes that open as prose ("Recette de Ricardo reconnue comme
# familière…") count as the recipe's free-text note instead, so they keep
# the note section's 12pt section gap and their source colors.
_CONTINUATION_MAX_CHARS = 40

# Provenance lines may be typed in the title style with variants the shared
# prefix list misses — see ``section_role.is_provenance_line``.


def _is_provenance(text: str) -> bool:
    return is_provenance_line(text)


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


def _split_run_lines(runs: list[TextRun]) -> list[list[TextRun]]:
    """Split runs at soft line breaks into per-line run lists.

    Some recipes type the whole header (title pieces, provenance line,
    note) into ONE Title-styled paragraph, with ``<w:br/>`` soft breaks
    between lines — python-docx exposes those as ``\\n`` inside run text.
    Each output list holds the runs of one visual line; a lone ``\\n`` run
    yields an empty line list. Runs spanning a break are copied so the
    line's text keeps the run's own formatting.
    """
    lines: list[list[TextRun]] = [[]]
    for run in runs:
        for index, part in enumerate(run.text.split("\n")):
            if index:
                lines.append([])
            if part:
                lines[-1].append(run.model_copy(update={"text": part}))
    return lines


def _split_inline_provenance(blocks: list[Block]) -> list[Block]:
    """Split header blocks whose provenance line shares a title paragraph.

    A one-paragraph, soft-break header hides its "RECETTE ..." line inside
    a title block, so the block-level provenance detection never sees it
    and the ``color_remap`` find/replace misses the run. Only blocks with
    at least one non-empty non-first provenance line are split — every
    other header keeps its original single-block shape.
    """
    out: list[Block] = []
    for block in blocks:
        if block.kind != "text" or not any("\n" in run.text for run in block.runs):
            out.append(block)
            continue
        lines = _split_run_lines(block.runs)
        non_empty = [
            index for index, line in enumerate(lines) if any(run.text.strip() for run in line)
        ]
        later_provenance = any(
            _is_provenance("".join(run.text for run in lines[index])) for index in non_empty[1:]
        )
        if len(non_empty) < 2 or not later_provenance:
            out.append(block)
            continue
        for runs in lines:
            if not any(run.text.strip() for run in runs):
                continue
            out.append(
                block.model_copy(update={"runs": runs, "text": "".join(run.text for run in runs)})
            )
    return out


def _trim_edge_run_texts(runs: list[TextRun], *, trailing: bool) -> list[TextRun] | None:
    """Strip whitespace off one edge of ``runs``, dropping invisible run copies.

    Walks from the trailing (or leading) edge: trailing/leading whitespace
    renders nothing, so stripping it (and popping the runs it empties)
    removes the blank visible line a soft break adds there. Returns ``None``
    when no run keeps visible content.
    """
    out = list(runs)
    while out:
        index = -1 if trailing else 0
        text = out[index].text
        stripped = text.rstrip() if trailing else text.lstrip()
        if stripped != text:
            out[index] = out[index].model_copy(update={"text": stripped})
        if not out[index].text.strip():
            out.pop(index)
            continue
        return out
    return None


def _trim_edge_runs(block: Block, *, trailing: bool) -> Block | None:
    """Trim one whitespace edge off ``block``; ``None`` when it holds no visible
    content.

    Blocks without runs (text-only fallbacks) pass through unchanged.
    """
    if not block.runs:
        return block
    runs = _trim_edge_run_texts(block.runs, trailing=trailing)
    if runs is None:
        return None
    return block.model_copy(update={"runs": runs, "text": "".join(r.text for r in runs)})


def _trim_edge_blank_lines(blocks: list[Block]) -> list[Block]:
    """Drop soft-break-only lines at a section's outer edges.

    Some headers type a ``<w:br/>`` soft break after the last title piece or
    before the first provenance line — python-docx surfaces it as ``\\n``
    inside run text, and the run then renders one blank visible line above
    or below its block, adding an extra gap to the otherwise uniform
    ``_HEADER_BLANK_PT`` section rhythm. Only the section's last block
    (trailing) and first block (leading) are trimmed — and if they trim away
    entirely, dropped; blank lines *between* blocks and soft breaks inside a
    block carry content structure and stay. Inputs are never mutated.
    """
    out = list(blocks)
    while out:
        last = _trim_edge_runs(out[-1], trailing=True)
        if last is None:
            out.pop()
            continue
        out[-1] = last
        break
    while out:
        first = _trim_edge_runs(out[0], trailing=False)
        if first is None:
            out.pop(0)
            continue
        out[0] = first
        break
    return out


def _normalize_header_block(block: Block) -> Block:
    """Strip hand-typed spacing so header spacing is uniform across recipes.

    Source .docx spacing (0/5/6/24pt gaps, 1.5× or exact line spacing) used
    to flow through verbatim, making the header's height and rhythm vary
    from recipe to recipe. All header blocks — title, provenance and note —
    render with zero paragraph spacing and single line spacing; renderers
    re-apply the ``_HEADER_BLANK_PT`` gap at section boundaries.
    """
    return block.model_copy(
        update={
            "space_before_pt": 0.0,
            "space_after_pt": 0.0,
            "line_spacing": 1.0,
            "line_spacing_exact_pt": None,
        }
    )


def _normalize_header_blocks(blocks: list[Block]) -> list[Block]:
    return [_normalize_header_block(block) for block in blocks]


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

    blocks = _split_inline_provenance(blocks)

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
            continuation = (
                text.strip()
                and len(text.strip()) <= _CONTINUATION_MAX_CHARS
                and (
                    (_is_provenance(text) if block.kind == "text" else False)
                    or (
                        block.kind == "text"
                        and block.role == "title"
                        and text == text.upper()
                        and len(text) <= 40
                    )
                    or (text == text.upper() and len(text) <= 40)
                )
            )
            if continuation:
                provenance.append(block)
                continue
            phase = "note"

        notes.append(block)

    provenance = _remap_run_colors(provenance, color_remap or {})
    return (
        _normalize_header_blocks(_trim_edge_blank_lines(titles)),
        _normalize_header_blocks(_trim_edge_blank_lines(provenance)),
        _normalize_header_blocks(_trim_edge_blank_lines(notes)),
    )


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
