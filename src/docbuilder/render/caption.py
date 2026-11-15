"""Image-caption extraction for the header note zone.

The ``simple-caption`` template renders the header note's LAST non-empty
paragraph as a caption directly under the hero image (right column) —
for sources that type a photo credit or "who is this?" line under their
picture ("Marguerite avec ses sœurs et belle-sœurs."). The remaining note
paragraphs keep rendering where the plain ``simple`` layout puts them.

Extraction happens at render time on the first-page plan (the IR is
untouched), so only recipes assigned a caption template change
appearance.
"""

from docbuilder.ir.models import Block
from docbuilder.render.simple_pages import FirstPagePlan


def header_caption(first: FirstPagePlan) -> list[Block] | None:
    """Return the caption blocks for a first-page plan, or ``None``.

    The caption is the last non-empty text block of the plan's header zone.
    ``None`` when the plan carries no hero image (the caption would have
    nothing to sit under) or the header holds no text block to caption.
    """
    if first.image_block is None or first.image_block.image is None:
        return None
    caption = next(
        (
            block
            for block in reversed(first.header_blocks)
            if block.kind == "text" and block.text.strip()
        ),
        None,
    )
    return [caption] if caption is not None else None
