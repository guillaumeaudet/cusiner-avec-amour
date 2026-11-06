"""Config-driven font substitution on the recipe IR.

``[font_remap]`` find/replaces run font names (e.g. Georgia → Arial) on
every recipe block at parse time — BEFORE any layout estimation — so the
flow budgets, the HTML preview and the PPTX all measure and draw the same
face. Swapping the font only at render time would leave the layout
estimator measuring the old (wider) face and pages would over-reserve.

Runs with no explicit font pass through untouched (they inherit the deck
default); font names match case-insensitively. Front matter/end matter
pages are deliberately NOT remapped: they keep their source formatting.
"""

from docbuilder.ir.models import Block


def normalize_font_key(name: str) -> str:
    """Normalize a font name for remap lookup (case/whitespace tolerant)."""
    return name.strip().lower()


def remap_block_fonts(blocks: list[Block], font_remap: dict[str, str]) -> list[Block]:
    """Find/replace run font names on ``blocks`` per ``font_remap`` (old → new).

    Fonts not present in the table pass through unchanged, as do blocks
    without runs. Returns new Block/TextRun copies; inputs are never
    mutated.
    """
    if not font_remap:
        return blocks
    table = {normalize_font_key(old): new for old, new in font_remap.items()}
    remapped: list[Block] = []
    for block in blocks:
        if not block.runs or not any(run.font_name for run in block.runs):
            remapped.append(block)
            continue
        runs = [
            (
                run.model_copy(update={"font_name": table[normalize_font_key(run.font_name)]})
                if run.font_name and normalize_font_key(run.font_name) in table
                else run
            )
            for run in block.runs
        ]
        remapped.append(block.model_copy(update={"runs": runs}))
    return remapped
