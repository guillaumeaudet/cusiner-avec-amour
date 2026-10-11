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


class Image(BaseModel):
    """An extracted image with its stored path and metadata."""

    local_path: Path
    sha256: str
    width_emu: int | None = None
    height_emu: int | None = None
    content_type: str | None = None
    alt_text: str = ""


class Block(BaseModel):
    """A single block of recipe content."""

    kind: Literal["text", "image", "list"] = "text"
    role: Role = "body"
    text: str = ""
    runs: list[TextRun] = Field(default_factory=list)
    image: Image | None = None
    is_ordered_list: bool = False
    style_name: str | None = None
    outline_level: int | None = None
    alignment: Alignment | None = None
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    line_spacing: float | None = None
    line_spacing_exact_pt: float | None = None


class Recipe(BaseModel):
    """Fully parsed recipe ready for rendering."""

    recipe_id: str
    source_path: Path
    title: str
    section_name: str = ""
    is_legacy: bool = False
    blocks: list[Block] = Field(default_factory=list)
    images: list[Image] = Field(default_factory=list)
    template_name: str = "simple"

    def blocks_for(self, role: Role) -> list[Block]:
        """Return blocks matching ``role`` (empty list if none)."""
        return [b for b in self.blocks if b.role == role]
