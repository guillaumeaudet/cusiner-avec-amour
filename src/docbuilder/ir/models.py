"""Typed intermediate representation (IR) for a parsed recipe."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["title", "heading_1", "heading_2", "ingredients", "steps", "notes", "body"]

Alignment = Literal["left", "center", "right", "justify"]


class TextRun(BaseModel):
    """A single run of text with inline formatting."""

    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    font_name: str | None = None
    font_size_pt: float | None = None
    color: str | None = None
    # Source ``w:vertAlign`` — how Word fakes "°" in temperatures ("350" +
    # a superscript "o" run). Renderers raise/lower the run to match.
    vert_align: Literal["superscript", "subscript"] | None = None


class Image(BaseModel):
    """An extracted image with its stored path and metadata.

    Word stores user edits (crop, rotation, flip, resize) non-destructively as
    OOXML metadata on the drawing, leaving the image bytes untouched. The crop
    fractions, rotation, and flips below are read verbatim from that metadata
    so renderers can reproduce the edited appearance without re-encoding the
    image. Crop values are fractions of the source edge removed on that side
    (sum of left+right ≤ 1.0; negative values mean the frame was extended
    beyond the source edge, as PowerPoint renders them); rotation is clockwise
    degrees.
    """

    local_path: Path
    sha256: str
    width_emu: int | None = None
    height_emu: int | None = None
    content_type: str | None = None
    alt_text: str = ""
    crop_left: float = Field(0.0, ge=-1.0, le=1.0)
    crop_right: float = Field(0.0, ge=-1.0, le=1.0)
    crop_top: float = Field(0.0, ge=-1.0, le=1.0)
    crop_bottom: float = Field(0.0, ge=-1.0, le=1.0)
    rotation_deg: float = Field(0.0, ge=-360.0, le=360.0)
    flip_h: bool = False
    flip_v: bool = False

    @property
    def is_cropped(self) -> bool:
        """True when any edge of the source has been cropped in the document."""
        return bool(self.crop_left or self.crop_right or self.crop_top or self.crop_bottom)


class Block(BaseModel):
    """A single block of recipe content."""

    kind: Literal["text", "image", "list"] = "text"
    role: Role = "body"
    text: str = ""
    runs: list[TextRun] = Field(default_factory=list)
    image: Image | None = None
    is_ordered_list: bool = False
    # Identity of the source numbering sequence this ordered item belongs
    # to: the ``w:abstractNumId`` its ``w:numId`` resolves to (or the
    # ``w:numId`` itself when that num carries a ``w:startOverride``).
    # Renderers restart the step counter exactly where the source defines
    # a new list; None (style-only or no direct numbering) behaves as one
    # running sequence.
    numbering_ref: str | None = None
    style_name: str | None = None
    outline_level: int | None = None
    alignment: Alignment | None = None
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    line_spacing: float | None = None
    line_spacing_exact_pt: float | None = None
    # The source paragraph starts a new page: either a w:pageBreakBefore
    # paragraph property, or it follows a paragraph carrying a hard
    # page-break run (Ctrl+Enter). The split planner turns the page here
    # when reproducing the source's own pagination.
    page_break_before: bool = False
    # Source layout metadata: which OOXML section laid this block out, and
    # in how many columns. Paragraph-derived blocks carry their section's
    # index (the inline sectPr boundary order) and that section's
    # ``w:cols`` count; images, degraded tables and synthetic blocks carry
    # the defaults. The simple layout uses them to re-pair ingredient
    # groups the source set side by side in one multi-column continuous
    # section ("PARTIE 1" | "PARTIE 2" in "Pain blanc maison") — groups in
    # DIFFERENT multi-column sections keep stacking, as the corpus's other
    # multi-list recipes do.
    source_section: int = -1
    source_columns: int = 1


class SourcePage(BaseModel, frozen=True):
    """Page geometry of the source .docx, from its body section layout.

    Marked "(N pages)" recipes were laid out by Word on this page; the
    split planner uses it to estimate where the original print turned the
    page (what fell on original page 1 vs page 2), instead of guessing
    from the slide box.
    """

    page_w_in: float
    page_h_in: float
    top_in: float
    bottom_in: float
    left_in: float
    right_in: float

    @property
    def usable_width_in(self) -> float:
        return max(1.0, self.page_w_in - self.left_in - self.right_in)

    @property
    def usable_height_in(self) -> float:
        return max(1.0, self.page_h_in - self.top_in - self.bottom_in)


class Recipe(BaseModel):
    """Fully parsed recipe ready for rendering."""

    recipe_id: str
    source_path: Path
    title: str
    section_name: str = ""
    is_legacy: bool = False
    # Page-count marker parsed from the source title or file name, e.g.
    # "(2 pages)". The marker is stripped from the displayed title; it
    # opts the recipe into multi-page splitting.
    page_hint: int | None = None
    # The source .docx's own page layout (page size + margins), when the
    # body sections expose one.
    source_page: SourcePage | None = None
    blocks: list[Block] = Field(default_factory=list)
    images: list[Image] = Field(default_factory=list)
    template_name: str = "simple"

    def blocks_for(self, role: Role) -> list[Block]:
        """Return blocks matching ``role`` (empty list if none)."""
        return [b for b in self.blocks if b.role == role]
