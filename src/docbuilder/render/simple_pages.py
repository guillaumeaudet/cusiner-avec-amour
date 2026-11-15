"""Page planning for ``simple``-layout recipes marked "(N pages)".

A recipe whose title carries an "(N pages)" marker is split across that
many slides: page 1 keeps the reference layout (header stack, hero image,
two-column ingredient groups, steps); continuation pages flow the remaining
blocks full width under a "Title (suite)" header — the same pattern the TOC
uses for its own continuation pages. The plan turns the page wherever the
source itself does: an explicit Word page break ("page break before" or a
hard break run) always ends the page where the original put it. Unmarked
recipes always keep the single-page shrink-to-fit layout, whatever their
estimated length.

The plan is deterministic (a pure function of the recipe blocks and the
page geometry) so it can drive three consumers that must agree on where
the breaks land: the PPTX slides, the HTML preview pages, and the
index-mode page-number precomputation.

Heights come from a characters-per-line / line-leading text-flow model (as
for TOC pagination), never from a real layout pass. ``TEXT_TO_FIT_SHAPE``
on every rendered text frame remains the safety net when an estimate is
slightly off.

Estimation calibration mirrors the simple template's own column geometry:
34 chars in a ~3.6in column (~9.44 chars/inch at 11pt); larger source font
sizes proportionally reduce the characters per line.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from docbuilder.ir.models import Block, Recipe, TextRun
from docbuilder.ir.section_role import (
    is_ingredient_group_heading,
    is_provenance_line,
)
from docbuilder.render.faithful import OrderedNumbering
from docbuilder.templates.manifest import Margins
from docbuilder.text_metrics import office_font_pitch_em, wrapped_line_count

_HEIGHT_BASE_PT = 11.0  # body text size the constants below are calibrated for

logger = logging.getLogger("docbuilder")
_CHARS_PER_INCH = 9.44
# Word's single-space leading ≈ 1.15–1.2× the font size (the source docs
# render at this); blocks with explicit spacing override it below.
_LINE_LEADING = 1.2

# Fixed vertical plan (inches, relative to the content box top) of the
# simple layout on page 1 — must match ``simple/render_pptx.py``.
_HEADER_ZONE_IN = 3.1  # title + provenance + hero image region
_ING_HEADING_ROW_IN = 0.45
_ING_GROUP_GAP_IN = 0.2
_ING_COL_PAD_IN = 0.15
_ING_COL_GAP_IN = 0.3
_STEPS_HEADING_ROW_IN = 0.35
_STEPS_HEAD_GAP_IN = 0.05
_STEPS_MAX_H_IN = 5.0  # renderer clamps its page-1 steps box to this height
# Continuation pages: "Title (suite)" header height, then the flow.
_SUITE_HEADER_IN = 0.55


def _is_empty_text_block(block: Block) -> bool:
    """Return True for text blocks that contain no visible content."""
    if block.kind != "text":
        return False
    if block.text.strip():
        return False
    return not any(run.text.strip() for run in block.runs)


def _font_size_pt(block: Block) -> float:
    sizes = [run.font_size_pt for run in block.runs if run.font_size_pt]
    return max(sizes) if sizes else _HEIGHT_BASE_PT


def _line_height_in(block: Block) -> float:
    """One rendered text line's height for ``block``.

    Honors the paragraph's own spacing when the source set it (an exact
    point size, or a multiple such as 1.5); otherwise Word-single ~1.2×.
    """
    size = _font_size_pt(block)
    if block.line_spacing_exact_pt:
        return block.line_spacing_exact_pt / 72.0
    multiple = block.line_spacing if block.line_spacing else _LINE_LEADING
    return size * multiple / 72.0


def block_height_in(block: Block, width_in: float) -> float:
    """Estimated rendered height (inches) of one block at ``width_in``."""
    if block.kind == "image" or _is_empty_text_block(block):
        return 0.0
    chars_per_line = width_in * _CHARS_PER_INCH * (_HEIGHT_BASE_PT / _font_size_pt(block))
    lines = max(1, math.ceil(len(block.text.strip()) / max(chars_per_line, 1.0)))
    height = lines * _line_height_in(block)
    height += ((block.space_before_pt or 0.0) + (block.space_after_pt or 0.0)) / 72.0
    return height


def flow_height_in(blocks: list[Block], width_in: float) -> float:
    """Estimated total height (inches) of a block flow at ``width_in``."""
    return sum(block_height_in(block, width_in) for block in blocks)


# Textbox default internal side insets (lIns/rIns): text wraps at the box
# narrowed by one inset per side — the same text-area rule the TOC textbox
# documents (render/toc.py).
_TEXT_INSET_IN = 0.1


def _measured_block_height_in(block: Block, width_in: float) -> float | None:
    """Measured rendered height (inches) of one block at ``width_in``.

    ``None`` when the block's pour cannot be measured and the caller must
    fall back to :func:`block_height_in`: no explicit run size (the
    paragraph-mark size is not visible here) or an unmeasurable face.
    """
    if block.kind == "image" or _is_empty_text_block(block):
        return 0.0
    sizes = [run.font_size_pt for run in block.runs if run.font_size_pt]
    if not sizes:
        return None
    size = max(sizes)
    font_name = next((run.font_name for run in block.runs if run.font_name), None)
    lines = wrapped_line_count(
        font_name, block.text.strip(), size, max(width_in - 2 * _TEXT_INSET_IN, 0.5)
    )
    if lines is None:
        return None
    if block.line_spacing_exact_pt:
        line_height_in = block.line_spacing_exact_pt / 72.0
    else:
        multiple = block.line_spacing if block.line_spacing else 1.0
        line_height_in = size * office_font_pitch_em(font_name) * multiple / 72.0
    height = lines * line_height_in
    height += ((block.space_before_pt or 0.0) + (block.space_after_pt or 0.0)) / 72.0
    return height


def measured_flow_height_in(blocks: list[Block], width_in: float) -> float:
    """Measured total height (inches) of a block flow at ``width_in``.

    The same line-flow model as :func:`flow_height_in`, but with the wrap
    counted over the dominant run face's real glyph advances and the line
    height from the face's Office line pitch — the numbers the PowerPoint
    pour actually lays out on, where the characters-per-line planner
    estimate errs conservative (it assumes ~66 characters per 7in line
    where 12pt bold Arial fits ~80), so an anchor placed on the estimate
    floats up to a line's height short of an inch below the real text.

    Used where a shape must sit at the flow's true bottom (the notes
    anchor under the steps pour); the page planner keeps the conservative
    estimate so its break decisions stay on the safe side of
    ``TEXT_TO_FIT_SHAPE``. Blocks whose face cannot be measured fall back
    per block to the planner estimate, so the function always answers.
    """
    total = 0.0
    for block in blocks:
        height = _measured_block_height_in(block, width_in)
        if height is None:
            height = block_height_in(block, width_in)
        total += height
    return total


def _group_height_in(heading: Block | None, items: list[Block], content_w: float) -> float:
    """Estimated height of one ingredient group on page 1.

    Mirrors the renderer: heading row, then the taller of two bullet
    columns, then a gap before the next group.
    """
    if items:
        col_width = (content_w - _ING_COL_GAP_IN) / 2
        mid = (len(items) + 1) // 2
        columns_h = (
            max(
                flow_height_in(items[:mid], col_width),
                flow_height_in(items[mid:], col_width),
            )
            + _ING_COL_PAD_IN
        )
    else:
        columns_h = 0.0
    return _ING_HEADING_ROW_IN + columns_h + _ING_GROUP_GAP_IN


def _column_set_group(heading: Block | None, items: list[Block]) -> tuple[int, int] | None:
    """``(source section index, column count)`` for a column-set group.

    A group is "column-set" when the source laid its heading AND every
    item out in the same multi-column OOXML section (``source_columns``
    ≥ 2): that is Word's continuous two-column ingredient section — the
    half page each group occupies there is exactly the side-by-side
    column the source shows. ``None`` for every other group (single
    column, or blocks straddling sections).
    """
    if heading is None or heading.source_columns < 2:
        return None
    section = heading.source_section
    for block in items:
        if _is_empty_text_block(block):
            continue
        if block.source_section != section or block.source_columns < 2:
            return None
    return (section, heading.source_columns)


def ingredient_pair_rows(
    groups: list[tuple[Block | None, list[Block]]],
) -> tuple[tuple[int, int], ...]:
    """Which consecutive ingredient groups the source set side by side.

    Two ADJACENT column-set groups sharing one source section pair up —
    the same two-column continuous section spanned both lists, so the
    source printed them as left and right half-page columns. Groups in
    DIFFERENT multi-column sections (the corpus's other multi-list
    recipes: "Ingrédients Gâteau" / "Ingrédients Glace") keep stacking.
    Pairs are disjoint and ordered; a column-set group with no column-set
    neighbour renders full width, exactly as it does today.
    """
    flags = [_column_set_group(heading, items) for heading, items in groups]
    pairs: list[tuple[int, int]] = []
    i = 0
    while i + 1 < len(flags):
        left, right = flags[i], flags[i + 1]
        if left is not None and right is not None and left[0] == right[0]:
            pairs.append((i, i + 1))
            i += 2
        else:
            i += 1
    return tuple(pairs)


def _pair_row_height_in(
    left: tuple[Block | None, list[Block]],
    right: tuple[Block | None, list[Block]],
    content_w: float,
) -> float:
    """Estimated height of one side-by-side ingredient pair row.

    Each group renders as a half-width column: its heading on top, its
    items below in a single column (the source's two-column section gave
    each list a half page, not a re-flowed bullet split). The row is as
    tall as the taller column.
    """
    col_width = (content_w - _ING_COL_GAP_IN) / 2
    heights = []
    for heading, items in (left, right):
        blocks = ([heading] if heading is not None else []) + [
            b for b in items if not _is_empty_text_block(b)
        ]
        heights.append(flow_height_in(blocks, col_width) + _ING_COL_PAD_IN)
    return max(heights) + _ING_GROUP_GAP_IN


def _is_group_heading(block: Block) -> bool:
    """True when ``block`` starts a new ingredient group."""
    return is_ingredient_group_heading(block.text, block.style_name)


def _group_ingredient_blocks(
    blocks: list[Block],
) -> list[tuple[Block | None, list[Block]]]:
    """Split a slice of ingredient blocks into (heading, items) groups.

    A text block that itself reads as a section heading ("Ingrédients …",
    "Préparation …") or a "PARTIE n" sub-list title starts a new group;
    items appearing before any heading belong to the first group with
    ``heading=None``. Continuation fragments Word stores as plain
    paragraphs after a list item (e.g. "…finement" then "ciselés") are
    fused back into that item so they stay in the same column and
    paragraph as the source — a fragment is never a "PARTIE n" title,
    which starts its own group instead.
    """
    groups: list[tuple[Block | None, list[Block]]] = []
    heading: Block | None = None
    items: list[Block] = []
    for block in blocks:
        if _is_empty_text_block(block):
            continue
        if block.kind == "text" and _is_group_heading(block):
            if heading is not None or items:
                groups.append((heading, items))
            heading, items = block, []
            continue
        if block.kind == "list":
            items.append(block)
        elif items and items[-1].kind == "list":
            # Continuation fragment: fuse into the preceding list item.
            prev = items[-1]
            runs: list[TextRun] = list(prev.runs)
            if (
                runs
                and block.runs
                and not runs[-1].text.endswith((" ", "\u00a0"))
                and not block.runs[0].text.startswith((" ", "\u00a0"))
            ):
                runs[-1] = runs[-1].model_copy(update={"text": runs[-1].text + " "})
            runs.extend(block.runs)
            items[-1] = prev.model_copy(
                update={
                    "text": (prev.text + " " + block.text).strip(),
                    "runs": runs,
                }
            )
        else:
            items.append(block)
    if heading is not None or items:
        groups.append((heading, items))
    return groups


def ingredient_groups_for_recipe(
    recipe: Recipe,
) -> list[tuple[Block | None, list[Block]]]:
    """Split ``ingredients`` blocks into (heading, items) groups.

    See :func:`_group_ingredient_blocks` for the group semantics.
    """
    return _group_ingredient_blocks(recipe.blocks_for("ingredients"))


@dataclass(frozen=True)
class SubRecipeUnit:
    """One sub-recipe cycle inside a multi-recipe source document.

    "Sauce pour fondue" is one recipe holding three sub-recipes ("Sauce du
    Diable", "Sauce moutarde", "Sauce douce"), each with its own
    Ingrédients/Préparation cycle. A unit carries the sub-recipe's title
    block (``None`` for content sitting before the first title), its
    ingredient groups and its steps flow, in source order.
    """

    title: Block | None
    groups: list[tuple[Block | None, list[Block]]]
    steps: list[Block]

    @property
    def blocks(self) -> list[Block]:
        """The unit's blocks in source order (continuation-page flow)."""
        out: list[Block] = [self.title] if self.title is not None else []
        for heading, items in self.groups:
            out.extend(
                ([heading] if heading is not None else [])
                + [b for b in items if not _is_empty_text_block(b)]
            )
        out.extend(b for b in self.steps if not _is_empty_text_block(b))
        return out

    def height_in(self, content_w: float) -> float:
        """Estimated rendered height of the whole unit at ``content_w``.

        Mirrors the continuation render: the title as a full-width flow
        block, each ingredient group at its page-1 two-column height, the
        steps flow full width.
        """
        height = 0.0
        if self.title is not None:
            # The continuation renderer shows the title as a fixed
            # full-width row (page-1 look), not the raw block estimate.
            height += _ING_HEADING_ROW_IN + 0.05
        for heading, items in self.groups:
            height += _source_group_height_in(heading, items, content_w) + _ING_GROUP_GAP_IN
        steps = [b for b in self.steps if not _is_empty_text_block(b)]
        if steps:
            height += flow_height_in(steps, content_w) + _STEPS_HEAD_GAP_IN
        return height


def _next_content_index(blocks: list[Block], start: int) -> int | None:
    """Index of the next content block at/after ``start`` (no empties/images)."""
    for i in range(start, len(blocks)):
        block = blocks[i]
        if block.kind == "image":
            continue
        if block.kind == "text" and not block.text.strip():
            continue
        return i
    return None


def _is_subrecipe_title(blocks: list[Block], index: int) -> bool:
    """True when ``blocks[index]`` starts a new sub-recipe unit.

    A sub-recipe title is a source Title-styled line ("Sauce du Diable",
    "Sauce moutarde", "Sauce douce") that is neither the recipe's own
    title nor a provenance line: it carries header content before it
    (the recipe title / provenance / note) and is followed by an
    Ingrédients/Préparation section — the sub-recipe's own cycle.
    """
    block = blocks[index]
    if block.kind != "text" or block.role != "title" or not block.text.strip():
        return False
    if is_provenance_line(block.text):
        return False
    following = _next_content_index(blocks, index + 1)
    if following is None or blocks[following].role not in ("ingredients", "steps"):
        return False
    # Header content (provenance, note) must come before it, so the
    # recipe's own leading title never matches.
    return any(
        blocks[i].kind != "image"
        and not _is_empty_text_block(blocks[i])
        and blocks[i].role != "title"
        for i in range(index)
    )


def subrecipe_segmentation(
    recipe: Recipe,
) -> tuple[list[Block], Block | None, list[SubRecipeUnit], list[Block]]:
    """Split a multi-recipe source into (header, hero, units, notes).

    Mirrors :func:`_segment_recipe` for the header, hero image and notes;
    the section content becomes one :class:`SubRecipeUnit` per sub-recipe
    title, with the blocks before the first title forming a leading
    title-less unit when the source opens with a plain section.
    """
    blocks = recipe.blocks
    unit_starts = [i for i in range(len(blocks)) if _is_subrecipe_title(blocks, i)]

    first_section = next(
        (i for i, b in enumerate(blocks) if b.role in {"ingredients", "steps", "notes"}), None
    )
    if unit_starts:
        header_end = unit_starts[0]
    elif first_section is not None:
        header_end = first_section
    else:
        header_end = len(blocks)
    header_blocks = [
        b
        for i, b in enumerate(blocks)
        if b.kind != "image" and i < header_end and not _is_empty_text_block(b)
    ]
    image_block = next((b for b in blocks if b.kind == "image"), None)

    units: list[SubRecipeUnit] = []
    notes_blocks: list[Block] = []
    if not unit_starts:
        # No sub-recipe titles: one title-less unit holds all the section
        # content (the caller treats it as the plain segmentation).
        units.append(
            SubRecipeUnit(
                title=None,
                groups=_group_ingredient_blocks(
                    [b for b in blocks[header_end:] if b.role == "ingredients"]
                ),
                steps=[b for b in blocks[header_end:] if b.role == "steps"],
            )
        )
        notes_blocks = [b for b in blocks[header_end:] if b.role == "notes"]
        return header_blocks, image_block, units, notes_blocks

    if first_section is not None and first_section < unit_starts[0]:
        # Content before the first sub-recipe title (a plain leading
        # section) is the first, title-less unit.
        units.append(
            SubRecipeUnit(
                title=None,
                groups=_group_ingredient_blocks(
                    [b for b in blocks[first_section : unit_starts[0]] if b.role == "ingredients"]
                ),
                steps=[b for b in blocks[first_section : unit_starts[0]] if b.role == "steps"],
            )
        )
        notes_blocks = [b for b in blocks[first_section : unit_starts[0]] if b.role == "notes"]

    for u_idx, start in enumerate(unit_starts):
        end = unit_starts[u_idx + 1] if u_idx + 1 < len(unit_starts) else len(blocks)
        slice_blocks = blocks[start + 1 : end]
        title = blocks[start]
        units.append(
            SubRecipeUnit(
                title=title,
                groups=_group_ingredient_blocks(
                    [b for b in slice_blocks if b.role == "ingredients"]
                ),
                steps=[b for b in slice_blocks if b.role in ("steps", "notes")],
            )
        )
    return header_blocks, image_block, units, notes_blocks


@dataclass(frozen=True)
class FirstPagePlan:
    """Blocks rendered on page 1 with the full reference layout.

    ``steps_blocks`` carries the steps-role blocks assigned to page 1: the
    source steps heading (when the steps section starts here) plus the flow
    prefix that fits — the same structure the renderer extracts from
    ``Recipe.blocks`` for a single-page recipe. Empty when the steps
    section begins on a continuation page.
    """

    header_blocks: list[Block]
    image_block: Block | None
    ingredient_groups: list[tuple[Block | None, list[Block]]]
    steps_blocks: list[Block]
    notes_blocks: list[Block]
    # Ingredient groups the source types after the steps section (parser
    # re-routed trailing sections, "Version Oncle Jacques"): page 1 renders
    # them below the steps, in source position. Split plans carry them on
    # the last continuation page instead.
    trailing_ingredient_groups: list[tuple[Block | None, list[Block]]] = field(default_factory=list)
    # ``(left_index, right_index)`` pairs into ``ingredient_groups`` the
    # source set side by side: both groups' heading AND items share one
    # multi-column OOXML section ("PARTIE 1" | "PARTIE 2" in "Pain blanc
    # maison"). Each pair renders as two half-width titled lists; every
    # other group keeps the stacked full-width layout.
    side_by_side_pairs: tuple[tuple[int, int], ...] = ()
    # ``(group_index, title_block)`` anchors for sub-recipe titles
    # ("Sauce du Diable" in "Sauce pour fondue"): each title renders as a
    # full-width heading above the unit's first ingredient group. A unit
    # with no groups on page 1 renders its title inside its steps flow
    # instead (the planner folds it there).
    unit_titles: tuple[tuple[int, Block], ...] = ()


@dataclass(frozen=True)
class ContinuationPagePlan:
    """A full-width "(suite)" flow page."""

    blocks: list[Block]
    # Number of ordered-list steps rendered on earlier pages of the same
    # recipe, and the ``numbering_ref`` of the source list running across
    # the break. Numbered steps continue (not restart) on this page only
    # while its flow runs that same list (``OrderedNumbering``); a
    # continuation page opening a different source sub-list restarts at 1.
    ordered_start: int = 0
    ordered_start_ref: str | None = None
    # 1-based continuation index (2..N overall page: first continuation is
    # page 2 of the recipe).
    page_index: int = 1


@dataclass(frozen=True)
class SimplePagePlan:
    first: FirstPagePlan
    continuations: list[ContinuationPagePlan]

    @property
    def page_count(self) -> int:
        return 1 + len(self.continuations)


def _split_trailing_groups(
    recipe: Recipe,
    groups: list[tuple[Block | None, list[Block]]],
    steps_heading: Block | None,
) -> tuple[list[tuple[Block | None, list[Block]]], list[tuple[Block | None, list[Block]]]]:
    """Split ingredient groups into pre-steps and trailing groups.

    A group whose first block sits after the steps heading in source order
    is a trailing section the parser re-routed into the ingredients bucket
    ("Version Oncle Jacques" in "Galettes Sarrasin"): the renderers keep it
    AFTER the steps section, where the source types it, instead of letting
    the fixed page-1 order (all groups, then steps) pull it ahead of
    "Préparation".
    """
    if steps_heading is None:
        return groups, []
    position = {id(b): i for i, b in enumerate(recipe.blocks)}
    heading_pos = position[id(steps_heading)]
    pre: list[tuple[Block | None, list[Block]]] = []
    trailing: list[tuple[Block | None, list[Block]]] = []
    for group in groups:
        heading, items = group
        first = heading if heading is not None else (items[0] if items else None)
        if first is not None and position[id(first)] > heading_pos:
            trailing.append(group)
        else:
            pre.append(group)
    return pre, trailing


def _segment_recipe(
    recipe: Recipe,
) -> tuple[
    list[Block],
    Block | None,
    list[tuple[Block | None, list[Block]]],
    list[Block],
    list[Block],
    list[tuple[Block | None, list[Block]]],
]:
    """Split the recipe into (header, hero image, groups, steps, notes, trailing).

    Mirrors how the reference layout segments ``Recipe.blocks``: header =
    pre-section text blocks (empty text and images excluded), hero = first
    image block, groups = ingredient blocks fused into (heading, items),
    steps = non-empty steps-role blocks in source order (the heading, when
    present, is simply their first text block), notes = non-empty
    non-image notes-role blocks, trailing = ingredient groups the source
    types after the steps section.
    """
    blocks = recipe.blocks
    section_start = next(
        (i for i, b in enumerate(blocks) if b.role in {"ingredients", "steps", "notes"}),
        None,
    )
    header_blocks = [
        b
        for i, b in enumerate(blocks)
        if b.kind != "image"
        and (section_start is None or i < section_start)
        and not _is_empty_text_block(b)
    ]
    image_block = next((b for b in blocks if b.kind == "image"), None)

    groups = ingredient_groups_for_recipe(recipe)
    steps_blocks = [b for b in recipe.blocks_for("steps") if not _is_empty_text_block(b)]
    notes_blocks = [
        b for b in recipe.blocks_for("notes") if b.kind != "image" and not _is_empty_text_block(b)
    ]
    steps_heading = next((b for b in steps_blocks if b.kind == "text"), None)
    groups, trailing_groups = _split_trailing_groups(recipe, groups, steps_heading)
    return header_blocks, image_block, groups, steps_blocks, notes_blocks, trailing_groups


def _single_page_plan(
    header_blocks: list[Block],
    image_block: Block | None,
    groups: list[tuple[Block | None, list[Block]]],
    steps_blocks: list[Block],
    notes_blocks: list[Block],
    pairs: tuple[tuple[int, int], ...] = (),
    trailing_groups: list[tuple[Block | None, list[Block]]] | None = None,
) -> SimplePagePlan:
    """One full page carrying everything (today's shrink-to-fit geometry)."""
    return SimplePagePlan(
        first=FirstPagePlan(
            header_blocks=header_blocks,
            image_block=image_block,
            ingredient_groups=groups,
            steps_blocks=list(steps_blocks),
            notes_blocks=list(notes_blocks),
            side_by_side_pairs=pairs,
            trailing_ingredient_groups=list(trailing_groups or []),
        ),
        continuations=[],
    )


def _assemble(
    header_blocks: list[Block],
    image_block: Block | None,
    page1_groups: list[tuple[Block | None, list[Block]]],
    page1_steps: list[Block],
    chunks: list[list[Block]],
    notes_blocks: list[Block],
    pairs: tuple[tuple[int, int], ...] = (),
    trailing_groups: list[tuple[Block | None, list[Block]]] | None = None,
) -> SimplePagePlan:
    """Build the final plan: page 1 plus one continuation per chunk.

    Notes always ride on the last continuation page's flow (they are the
    tail of a recipe); trailing ingredient groups ride just before them
    (the source types them after the steps). When nothing splits (no
    chunks), both stay on page 1 in source position. Ordered-step numbering
    continues across pages with the count and ref of the list running
    across each break — a page that opens a new source sub-list makes its
    steps restart at 1.
    """
    trailing_blocks = [
        block
        for heading, items in (trailing_groups or [])
        for block in ([heading] if heading is not None else []) + list(items)
    ]
    numbering = OrderedNumbering()
    for block in page1_steps:
        numbering.next(block)
    ordered, ordered_ref = numbering.carried_start()
    plans: list[ContinuationPagePlan] = []
    for i, chunk in enumerate(chunks):
        blocks = list(chunk)
        if i == len(chunks) - 1:
            blocks = blocks + trailing_blocks + list(notes_blocks)
        plans.append(
            ContinuationPagePlan(
                blocks=blocks,
                ordered_start=ordered,
                ordered_start_ref=ordered_ref,
                page_index=i + 1,
            )
        )
        chunk_numbering = OrderedNumbering(ordered, ordered_ref)
        for block in chunk:
            chunk_numbering.next(block)
        ordered, ordered_ref = chunk_numbering.carried_start()
    first = FirstPagePlan(
        header_blocks=header_blocks,
        image_block=image_block,
        ingredient_groups=page1_groups,
        steps_blocks=page1_steps,
        # Nothing split (no chunks): trailing groups and notes stay on
        # page 1 in source position.
        notes_blocks=list(notes_blocks) if not chunks else [],
        trailing_ingredient_groups=list(trailing_groups or []) if not chunks else [],
        # Only pairs whose BOTH groups rode on page 1: the renderer indexes
        # ``side_by_side_pairs`` into ``ingredient_groups``, and a pair that
        # moved whole to a continuation page renders there stacked.
        side_by_side_pairs=tuple(
            (left, right) for left, right in pairs if right < len(page1_groups)
        ),
    )
    return SimplePagePlan(first=first, continuations=plans)


def _subrecipe_plan(
    header_blocks: list[Block],
    image_block: Block | None,
    units: list[SubRecipeUnit],
    unit_cut: int,
    notes_blocks: list[Block],
    content_w: float,
    content_h: float,
) -> SimplePagePlan:
    """Plan a pinned sub-recipe split (config ``[templates.subrecipe_split]``).

    The printed original puts the first ``unit_cut`` sub-recipe units on
    page 1 ("Sauce pour fondue": header + Sauce du Diable complete) and
    the rest whole on the continuation page(s) in source order (Sauce
    moutarde, Sauce douce). Each unit renders with the reference layout
    pieces the page-1 renderer already knows: its title as a full-width
    heading above its first ingredient group (``unit_titles`` anchors),
    its groups, and its steps after them.
    """
    page1_units = units[:unit_cut]
    cont_units = units[unit_cut:]

    page1_groups: list[tuple[Block | None, list[Block]]] = []
    unit_titles: list[tuple[int, Block]] = []
    page1_steps: list[Block] = []
    for unit in page1_units:
        if unit.title is not None and unit.groups:
            # The title renders above the unit's first group on page 1.
            unit_titles.append((len(page1_groups), unit.title))
        elif unit.title is not None:
            # No group to anchor the title to: it flows with the steps.
            page1_steps.append(unit.title)
        page1_groups.extend(unit.groups)
        page1_steps.extend(b for b in unit.steps if not _is_empty_text_block(b))

    pairs = ingredient_pair_rows(page1_groups)

    # Continuation chunks: whole units, in source order, packed only when
    # a unit fits the page left by the previous one (units never split).
    capacity = max(0.0, content_h - _SUITE_HEADER_IN)
    chunks: list[list[Block]] = []
    current: list[Block] = []
    current_height = 0.0
    for unit in cont_units:
        h = unit.height_in(content_w)
        if current and current_height + h > capacity:
            chunks.append(current)
            current, current_height = [], 0.0
        current.extend(unit.blocks)
        current_height += h
    if current:
        chunks.append(current)

    numbering = OrderedNumbering()
    for block in page1_steps:
        numbering.next(block)
    ordered, ordered_ref = numbering.carried_start()
    plans: list[ContinuationPagePlan] = []
    for i, chunk in enumerate(chunks):
        blocks = list(chunk)
        if i == len(chunks) - 1:
            blocks = blocks + list(notes_blocks)
        plans.append(
            ContinuationPagePlan(
                blocks=blocks,
                ordered_start=ordered,
                ordered_start_ref=ordered_ref,
                page_index=i + 1,
            )
        )
        chunk_numbering = OrderedNumbering(ordered, ordered_ref)
        for block in chunk:
            chunk_numbering.next(block)
        ordered, ordered_ref = chunk_numbering.carried_start()

    first = FirstPagePlan(
        header_blocks=header_blocks,
        image_block=image_block,
        ingredient_groups=page1_groups,
        steps_blocks=page1_steps,
        notes_blocks=[] if chunks else list(notes_blocks),
        side_by_side_pairs=pairs,
        unit_titles=tuple(unit_titles),
    )
    return SimplePagePlan(first=first, continuations=plans)


def _natural_chunks(
    groups: list[tuple[Block | None, list[Block]]],
    steps_heading: Block | None,
    steps_flow: list[Block],
    notes_blocks: list[Block],
    content_w: float,
    content_h: float,
    pairs: tuple[tuple[int, int], ...] = (),
) -> tuple[list[tuple[Block | None, list[Block]]], list[Block], list[list[Block]]]:
    """Pack groups and steps onto page 1, overflowing onto fresh pages.

    Returns ``(page1_groups, page1_steps_flow, continuation_chunks)``.
    Ingredient groups never split across a page break; steps split at
    block boundaries. A side-by-side pair is one row: both groups move to
    page 1 together or not at all. Notes come home with the caller (last
    page).
    """
    # Ingredient groups on page 1.
    page1_groups: list[tuple[Block | None, list[Block]]] = []
    y = _HEADER_ZONE_IN
    g_idx = 0
    paired_first = {pair[0] for pair in pairs}
    while g_idx < len(groups):
        if g_idx in paired_first:
            left, right = groups[g_idx], groups[g_idx + 1]
            h = _pair_row_height_in(left, right, content_w)
            if y + h > content_h or _group_breaks(*left) or _group_breaks(*right):
                break
            page1_groups.extend((left, right))
            y += h
            g_idx += 2
            continue
        heading, items = groups[g_idx]
        h = _group_height_in(heading, items, content_w)
        if y + h > content_h or _group_breaks(heading, items):
            break
        page1_groups.append((heading, items))
        y += h
        g_idx += 1
    remaining_groups = groups[len(page1_groups) :]

    # Page-1 steps flow. Steps belong on page 1 only when every ingredient
    # group fits there too (otherwise they start on a fresh page below the
    # spilled-over groups, which would double-occupy the slack), and when
    # the source did not open the steps section with an explicit break.
    page1_flow: list[Block] = []
    if (
        steps_flow
        and not remaining_groups
        and not (steps_heading is not None and _has_break(steps_heading))
    ):
        if page1_groups:
            steps_top = y + _STEPS_HEAD_GAP_IN
        else:
            steps_top = _HEADER_ZONE_IN
        room1 = content_h - steps_top - _STEPS_HEADING_ROW_IN
        room1 = max(0.0, min(room1, _STEPS_MAX_H_IN))
        used = 0.0
        for block in steps_flow:
            if _has_break(block):
                break  # The source turns the page before this block.
            h = block_height_in(block, content_w)
            if used + h <= room1:
                page1_flow.append(block)
                used += h
            else:
                break
    leftover_flow = steps_flow[len(page1_flow) :]

    # Continuation pages: trailing ingredient groups first (they precede
    # the steps in content order), then the leftover steps flow — each on
    # whole fresh pages of full-width flow. An explicit page break ends
    # the page and starts a fresh chunk.
    chunks: list[list[Block]] = []
    cont_capacity = content_h - _SUITE_HEADER_IN
    for heading, items in remaining_groups:
        group_chunk: list[Block] = ([heading] if heading is not None else []) + list(items)
        h = flow_height_in(group_chunk, content_w)
        if (
            chunks
            and chunks[-1]
            and not _group_breaks(heading, items)
            and sum(block_height_in(b, content_w) for b in chunks[-1]) + h <= cont_capacity
        ):
            chunks[-1].extend(group_chunk)
        else:
            chunks.append(group_chunk)

    while leftover_flow:
        chunk: list[Block] = []
        used = 0.0
        while leftover_flow:
            block = leftover_flow[0]
            if chunk and _has_break(block):
                break  # The source turns the page before this block.
            h = block_height_in(block, content_w)
            if used + h <= cont_capacity:
                chunk.append(leftover_flow.pop(0))
                used += h
            else:
                break
        if not chunk:  # single block taller than a page: let it overflow
            chunk.append(leftover_flow.pop(0))
        chunks.append(chunk)

    _pull_orphan_leadins(page1_flow, chunks)

    page1_steps: list[Block] = []
    if steps_flow and page1_flow:
        page1_steps = ([steps_heading] if steps_heading is not None else []) + page1_flow
    elif steps_heading is not None:
        # Steps begin on a continuation page: the heading travels with them
        # (page 1 shows no steps section at all).
        if chunks:
            chunks[0].insert(0, steps_heading)
        else:
            # Nothing fits on a continuation page: keep the heading on
            # page 1 as the single-page geometry would.
            page1_steps = [steps_heading]

    return page1_groups, page1_steps, chunks


def _hero_height_in(image_block: Block | None) -> float:
    """Vertical space the hero image anchors on the source page flow.

    Mirrors the renderer's hero cap (3.5in × 3.0in, never upscaled) so the
    header-zone estimate of the original page turn agrees with what the
    slide renders.
    """
    if image_block is None or image_block.image is None:
        return 0.0
    image = image_block.image
    if not image.width_emu or not image.height_emu:
        return 0.0
    w = image.width_emu / 914400.0
    h = image.height_emu / 914400.0
    scale = min(3.5 / w, 3.0 / h, 1.0)
    return h * scale


def _source_group_height_in(heading: Block | None, items: list[Block], est_w: float) -> float:
    """Height of one ingredient group in the original source flow.

    The original print set ingredient lists in a two-column Word section
    (the family recipes do), so the source carries the group at the
    balanced two-column height the slide renders.
    """
    return _group_height_in(heading, items, est_w)


def _has_break(block: Block) -> bool:
    """True when the source starts this block on a fresh page."""
    return bool(block.page_break_before)


def _group_breaks(heading: Block | None, items: list[Block]) -> bool:
    """True when the source starts this ingredient group on a fresh page.

    The break lives on the group's first visible block: its heading when
    present, else its first item.
    """
    first = heading if heading is not None else (items[0] if items else None)
    return first is not None and _has_break(first)


def _source_page_turns(
    header_blocks: list[Block],
    image_block: Block | None,
    groups: list[tuple[Block | None, list[Block]]],
    steps_heading: Block | None,
    steps_flow: list[Block],
    est_w: float,
    est_h: float,
    slide_w: float,
    slide_h: float,
    pairs: tuple[tuple[int, int], ...] = (),
) -> tuple[list[tuple[Block | None, list[Block]]], list[Block], list[list[Block]]]:
    """Reproduce the source document's own pagination for a marked recipe.

    The original print flowed its sections on the source page (title +
    provenance + intro one column, ingredient lists in the source's
    two-column section, steps full width) and broke where the flow reached
    the page's usable height — and wherever the author inserted an explicit
    Word page break, which turns the page exactly where Word put it. Page 1
    keeps whatever the original print carried — starting with whole
    ingredient groups (a group that began page 2 in the source moves there
    whole, heading included); the steps section starts on page 1 only when
    no group was moved, since a moved section drags everything after it
    along in the original.

    Continuation slides still pack to their own body box, so a very tall
    fresh page may itself flow onto another "(suite)" slide.
    """
    # Header zone: the pre-section text stack, and the hero image beside
    # it (whichever anchors the deeper of the two).
    y = max(flow_height_in(header_blocks, est_w), _hero_height_in(image_block))

    # The source's own signal that the steps section starts a fresh page:
    # every ingredient blocks before it sat on page 1 in the original.
    steps_section_breaks = (steps_heading is not None and _has_break(steps_heading)) or bool(
        steps_flow and _has_break(steps_flow[0])
    )

    page1_groups: list[tuple[Block | None, list[Block]]] = []
    g_idx = 0
    paired_first = {pair[0] for pair in pairs}
    while g_idx < len(groups):
        if g_idx in paired_first:
            row = [groups[g_idx], groups[g_idx + 1]]
            h = _pair_row_height_in(row[0], row[1], est_w)
        else:
            row = [groups[g_idx]]
            h = _source_group_height_in(*row[0], est_w)
        if _group_breaks(*row[0]) or _group_breaks(*row[-1]):
            break  # The source starts this content on a new page.
        overflow = y + h > est_h
        if overflow:
            if g_idx + len(row) - 1 == len(groups) - 1 and steps_section_breaks:
                # Last content row, and the source turns the page right
                # before the steps: Word proved it sat on page 1 (the
                # height estimate just overshoots Word's layout), so it
                # stays there whole.
                page1_groups.extend(row)
                y += h
            break
        page1_groups.extend(row)
        y += h
        g_idx += len(row)
    moved_groups = groups[len(page1_groups) :]

    page1_flow: list[Block] = []
    if (
        not moved_groups
        and steps_flow
        and not (steps_heading is not None and _has_break(steps_heading))
    ):
        # Page-1 steps: bounded by the original page's remaining space,
        # and by what the slide can show below its fixed header zone. No
        # 5in cap here — split plans render the steps box as tall as the
        # slide allows (faithful to the original flow).
        budget1 = min(est_h - y, slide_h - _HEADER_ZONE_IN)
        budget1 = max(0.0, budget1 - _STEPS_HEADING_ROW_IN - _STEPS_HEAD_GAP_IN)
        used = 0.0
        for block in steps_flow:
            if _has_break(block):
                break  # The source turns the page before this block.
            h = block_height_in(block, est_w)
            if used + h <= budget1:
                page1_flow.append(block)
                used += h
            else:
                break
    leftover_flow = steps_flow[len(page1_flow) :]

    # Continuation content in original order: moved groups, then steps,
    # cut into pages of at most ``capacity`` (whole groups never split
    # across an original page turn; an explicit page break ends the page).
    capacity = min(est_h, slide_h - _SUITE_HEADER_IN)
    segments: list[tuple[bool, list[Block]]] = []
    for heading, items in moved_groups:
        segments.append((True, ([heading] if heading is not None else []) + list(items)))
    for block in leftover_flow:
        segments.append((False, [block]))

    chunks: list[list[Block]] = []
    current: list[Block] = []
    current_height = 0.0
    for _atomic, blocks in segments:
        if _atomic:
            # A moved group renders on the continuation page with the
            # page-1 two-column look (heading full width, items split
            # across two columns) — measured at that balanced height, not
            # as a full-width flow.
            heading = next((b for b in blocks if b.kind == "text"), None)
            h = _source_group_height_in(heading, [b for b in blocks if b.kind == "list"], est_w)
        else:
            h = flow_height_in(blocks, est_w)
        starts_break = _has_break(blocks[0])
        if current and (current_height + h > capacity or starts_break):
            chunks.append(current)
            current, current_height = [], 0.0
        current.extend(blocks)
        current_height += h
    if current:
        chunks.append(current)

    _pull_orphan_leadins(page1_flow, chunks)

    page1_steps: list[Block] = []
    if steps_flow and page1_flow:
        page1_steps = ([steps_heading] if steps_heading is not None else []) + page1_flow
    elif steps_heading is not None and leftover_flow:
        # Steps begin on a continuation page: the heading travels with
        # them — inserted right before the first step-flow block on the
        # continuation pages (including sub-headings pulled over the
        # break), i.e. after any moved ingredient groups.
        flow_ids = {id(b) for b in steps_flow}
        for chunk in chunks:
            for i, block in enumerate(chunk):
                if id(block) in flow_ids:
                    chunk.insert(i, steps_heading)
                    break
            else:
                continue
            break
    elif steps_heading is not None:
        # Heading-only steps section (no splittable steps): it follows the
        # moved content, or stays on page 1 as the single-page layout.
        if chunks:
            chunks[-1].append(steps_heading)
        else:
            page1_steps = [steps_heading]

    return page1_groups, page1_steps, chunks


def _pull_orphan_leadins(page1_flow: list[Block], chunks: list[list[Block]]) -> None:
    """Move trailing sub-headings across a page break to their content.

    A print never leaves sub-headings ("En accompagnement") orphaned at
    the bottom of a page: when a page ends on plain text block(s) and the
    next page leads into list items — right after its own heading
    ("Salade de vermicelles") or directly — all the trailing text blocks
    (the section heading and its sub-headings) travel with the items.
    """
    pages = [page1_flow, *chunks] if page1_flow else chunks
    for previous, following in zip(pages, pages[1:]):
        if not previous or not following or not any(b.kind == "list" for b in following):
            continue
        # Trailing text blocks move as one unit: the section heading stays
        # with its sub-heading ("Préparation" + "Noix caramélisées").
        tail_start = len(previous)
        while tail_start > 0 and previous[tail_start - 1].kind == "text":
            tail_start -= 1
        if tail_start < len(previous):
            moved = previous[tail_start:]
            del previous[tail_start:]
            following[:0] = moved


def _forced_chunks(
    hint: int,
    groups: list[tuple[Block | None, list[Block]]],
    steps_heading: Block | None,
    steps_flow: list[Block],
) -> tuple[list[tuple[Block | None, list[Block]]], list[Block], list[list[Block]]] | None:
    """Force at least ``hint`` pages when the estimator disagrees.

    Uses that same page-1 geometry but packs from realistic content flow:
    the steps flow is distributed evenly over the hint's pages (page 1
    keeps the heading); with no splittable steps, trailing ingredient
    groups move to fresh pages instead. Returns None when the recipe's
    content cannot honor the hint (too few blocks to fill the pages).
    Explicit page breaks are not honored here: this is a packing fallback
    for when the estimate undercounts, not a reproduction of the print.
    """
    if steps_flow and len(steps_flow) >= hint:
        size = math.ceil(len(steps_flow) / hint)
        step_chunks = [steps_flow[i * size : (i + 1) * size] for i in range(hint)]
        step_chunks = [c for c in step_chunks if c]
        if len(step_chunks) < 2:
            return None
        page1_steps: list[Block] = (
            [steps_heading] if steps_heading is not None else []
        ) + step_chunks[0]
        return groups, page1_steps, step_chunks[1:]

    if len(groups) >= hint and not steps_flow:
        size = math.ceil(len(groups) / hint)
        group_chunks = [groups[i * size : (i + 1) * size] for i in range(hint)]
        group_chunks = [c for c in group_chunks if c]
        if len(group_chunks) < 2:
            return None
        chunks: list[list[Block]] = []
        for chunk_groups in group_chunks[1:]:
            flow: list[Block] = []
            for heading, items in chunk_groups:
                flow += ([heading] if heading is not None else []) + list(items)
            chunks.append(flow)
        return group_chunks[0], [], chunks

    return None


def plan_simple_pages(
    recipe: Recipe,
    *,
    margins: Margins,
    page_size: tuple[float, float],
    split: str = "auto",
    split_overrides: dict[str, int] | None = None,
    subrecipe_split: dict[str, int] | None = None,
) -> SimplePagePlan:
    """Plan the slides/pages for ``recipe`` under the simple layout.

    Recipes stay on a single full page (the historic shrink-to-fit
    behavior) unless their title carries an "(N pages)" marker — the
    parsed ``recipe.page_hint``. A marked recipe splits at steps blocks /
    whole ingredient groups onto at least N pages; when the height
    estimate already packs the recipe onto more pages than the marker
    asks for, the estimate wins — except when the source itself turned
    the page (section/page break): the turn proves where the original's
    later pages start, so the post-turn flow packs to exactly
    ``hint`` - 1 pages, overshoot margins included.

    ``split_overrides`` (build config ``[templates.split_overrides]``)
    pins the split where the printed original put it when the synced
    .docx no longer carries that layout: recipe_id → number of
    preparation steps the original's page 1 carries. ``split="off"``
    ignores the marker and the overrides entirely.

    ``subrecipe_split`` (build config ``[templates.subrecipe_split]``)
    handles sources holding several sub-recipes ("Sauce pour fondue"):
    recipe_id → number of sub-recipe units the original's page 1 carries;
    the rest moves whole to the continuation page(s). It takes
    precedence over ``split_overrides`` for the same recipe.
    """
    (_, _, content_w, content_h) = margins.content_box(page_size[0], page_size[1])
    header_blocks, image_block, groups, steps_blocks, notes_blocks, trailing_groups = (
        _segment_recipe(recipe)
    )
    steps_heading = next((b for b in steps_blocks if b.kind == "text"), None)
    steps_flow = [b for b in steps_blocks if b is not steps_heading]
    # Side-by-side pairing indexes into the page-1 group list: pair rows
    # only among the pre-steps groups (trailing groups render after the
    # steps, stacked).
    pairs = ingredient_pair_rows(groups)

    if split != "auto":
        return _single_page_plan(
            header_blocks,
            image_block,
            groups,
            steps_blocks,
            notes_blocks,
            pairs,
            trailing_groups,
        )

    override = (split_overrides or {}).get(recipe.recipe_id)
    hint = recipe.page_hint

    # Config-pinned sub-recipe split: the printed original's page 1 ends
    # after the pinned number of sub-recipe units (each an own
    # Ingrédients/Préparation cycle). Page 1 keeps the reference layout
    # (header, hero image, and the first units whole); the remaining
    # units move whole to the continuation page(s) in source order.
    unit_cut = (subrecipe_split or {}).get(recipe.recipe_id)
    if unit_cut is not None and hint is not None and hint > 1:
        sr_header, sr_image, sr_units, sr_notes = subrecipe_segmentation(recipe)
        if len(sr_units) <= 1:
            logger.warning(
                "[subrecipe_split] recipe=%s pinned to %d unit(s) but the source "
                "carries no sub-recipe titles; natural planning applies",
                recipe.recipe_id,
                unit_cut,
            )
        else:
            if unit_cut >= len(sr_units):
                logger.warning(
                    "[subrecipe_split] recipe=%s pinned to %d unit(s) but the source "
                    "carries only %d; everything plans onto page 1",
                    recipe.recipe_id,
                    unit_cut,
                    len(sr_units),
                )
            return _subrecipe_plan(
                sr_header, sr_image, sr_units, unit_cut, sr_notes, content_w, content_h
            )

    # Config-pinned page turn: the printed original's page 1 ends after
    # the override's Nth preparation step. Page 1 keeps the reference
    # layout (header, hero image, every ingredient group, the steps
    # heading and those N steps); the remaining steps flow whole onto the
    # completion page(s) with numbering continuing.
    if override is not None and hint is not None and hint > 1:
        ordered = [b for b in steps_blocks if b.kind == "list" and b.is_ordered_list]
        if override <= len(ordered):
            cut_point = ordered[override - 1]
            prefix = steps_blocks[: steps_blocks.index(cut_point) + 1]
            suffix = steps_blocks[len(prefix) :]
            chunks = [list(suffix)] if suffix else []
            return _assemble(
                header_blocks,
                image_block,
                groups,
                prefix,
                chunks,
                notes_blocks,
                pairs,
                trailing_groups,
            )
        logger.warning(
            "[split_override] recipe=%s wants %d steps on page 1 but only %d are ordered",
            recipe.recipe_id,
            override,
            len(ordered),
        )

    # Only an explicit "(N pages)" marker triggers a split; everything else
    # keeps the single-page shrink-to-fit layout, however long it is.
    hint = recipe.page_hint
    if hint is None or hint <= 1:
        return _single_page_plan(
            header_blocks,
            image_block,
            groups,
            steps_blocks,
            notes_blocks,
            pairs,
            trailing_groups,
        )

    source = recipe.source_page
    if source is not None:
        # The recipe was laid out by Word on this page: estimate page turns
        # at the source's own flow geometry (what fell on original page 1
        # vs page 2), not the slide box.
        page1_groups, page1_steps, chunks = _source_page_turns(
            header_blocks,
            image_block,
            groups,
            steps_heading,
            steps_flow,
            est_w=source.usable_width_in,
            est_h=source.usable_height_in,
            slide_w=content_w,
            slide_h=content_h,
            pairs=pairs,
        )
    else:
        page1_groups, page1_steps, chunks = _natural_chunks(
            groups, steps_heading, steps_flow, notes_blocks, content_w, content_h, pairs
        )

    if 1 + len(chunks) < hint:
        forced = _forced_chunks(hint, groups, steps_heading, steps_flow)
        if forced is not None:
            page1_groups, page1_steps, chunks = forced

    # Mirror-image of the fallback above against the source's own page
    # turn: when the turn itself drew the plan's boundary (page 1 carries
    # no break-flagged block and the chunks open on the flagged block),
    # the original's later pages contain exactly that post-turn flow.
    # If the estimate spreads it across more "(suite)" pages than the
    # "(N pages)" marker allows — the flow model overshoots Word's real
    # layout by a few lines — the printed page count wins and the
    # post-turn flow is packed onto exactly ``hint`` - 1 pages. Flagged
    # blocks anywhere else in the flow keep the natural chunking (they
    # are further source page turns the marker would contradict).
    if chunks and 1 + len(chunks) > (recipe.page_hint or 0) > 1:
        # Page-1 content (groups and steps, in plan order) at the boundary
        # of the plan.
        page1_blocks = [
            block
            for heading, items in page1_groups
            for block in ([heading] if heading is not None else []) + list(items)
        ] + list(page1_steps)
        post_turn = [block for chunk in chunks for block in chunk]
        boundary_clear = not any(_has_break(block) for block in page1_blocks)
        single_turn = (
            len(post_turn) > 0
            and _has_break(post_turn[0])
            and not any(_has_break(block) for block in post_turn[1:])
        )
        if boundary_clear and single_turn:
            size = math.ceil(len(post_turn) / (hint - 1))
            chunks = [post_turn[i : i + size] for i in range(0, len(post_turn), size)]
            # The steps heading already rides inside the flow chunks (the
            # wholesale move inserts it), so page 1 keeps no steps section.

    if not chunks:
        return _single_page_plan(
            header_blocks,
            image_block,
            groups,
            steps_blocks,
            notes_blocks,
            pairs,
            trailing_groups,
        )

    return _assemble(
        header_blocks,
        image_block,
        page1_groups,
        page1_steps,
        chunks,
        notes_blocks,
        pairs,
        trailing_groups,
    )
