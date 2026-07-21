"""Parse a .docx file into the DocBuilder Recipe IR."""

import logging
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir.images import extract_images
from docbuilder.ir.models import Block, Image, Recipe, TextRun
from docbuilder.ir.section_role import Role, infer_role

logger = logging.getLogger("docbuilder")


def _style_name(paragraph: Paragraph) -> str | None:
    try:
        return paragraph.style.name if paragraph.style else None
    except Exception:
        return None


def _outline_level(paragraph: Paragraph) -> int | None:
    """Read outline level from paragraph properties if present."""
    pPr = paragraph._element.pPr
    if pPr is None:
        return None
    outline = pPr.find(qn("w:outlineLvl"))
    if outline is None:
        return None
    val = outline.get(qn("w:val"))
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def _run_color(run: Any) -> str | None:
    """Return hex color (#RRGGBB) for a run, or None if not set."""
    try:
        color = run.font.color
    except Exception:
        return None
    if color is None or color.type is None:
        return None
    try:
        rgb = color.rgb
    except Exception:
        return None
    if rgb is None:
        return None
    return f"#{rgb}"


def _run_font_size_pt(run: Any) -> float | None:
    """Return explicit run font size in points, or None if not set."""
    try:
        size = run.font.size
    except Exception:
        return None
    if size is None:
        return None
    try:
        return float(size.pt)
    except Exception:
        return None


def _runs(paragraph: Paragraph) -> list[TextRun]:
    return [
        TextRun(
            text=run.text,
            bold=bool(run.bold),
            italic=bool(run.italic),
            underline=bool(run.underline),
            font_name=run.font.name,
            font_size_pt=_run_font_size_pt(run),
            color=_run_color(run),
        )
        for run in paragraph.runs
    ]


def _paragraph_spacing(paragraph: Paragraph) -> tuple[float | None, float | None]:
    """Return (space_before_pt, space_after_pt) from paragraph properties."""
    pPr = paragraph._element.pPr
    if pPr is None:
        return None, None
    before = pPr.find(qn("w:spacing"))
    if before is None:
        return None, None
    before_pt: float | None = None
    after_pt: float | None = None
    before_val = before.get(qn("w:before"))
    after_val = before.get(qn("w:after"))
    # Values are in twentieths of a point (twips).
    if before_val is not None:
        try:
            before_pt = int(before_val) / 20.0
        except ValueError:
            before_pt = None
    if after_val is not None:
        try:
            after_pt = int(after_val) / 20.0
        except ValueError:
            after_pt = None
    return before_pt, after_pt


def _list_kind(paragraph: Paragraph) -> tuple[bool, bool]:
    """Best-effort list detection: (is_list, is_ordered)."""
    pPr = paragraph._element.pPr
    name = _style_name(paragraph)
    style_lower = name.lower() if name else ""

    if pPr is not None and pPr.find(qn("w:numPr")) is not None:
        # Numbered lists usually use style names like "List Number".
        is_ordered = style_lower.startswith("list number")
        return True, is_ordered

    if style_lower.startswith("list number"):
        return True, True
    if style_lower.startswith("list bullet"):
        return True, False

    return False, False


def _blocks_from_tables(doc: Any) -> list[Block]:
    """Degrade every table cell to a plain text body block (D-14)."""
    blocks: list[Block] = []
    total_cells = 0
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                total_cells += 1
                text = cell.text
                blocks.append(
                    Block(
                        kind="text",
                        role="body",
                        text=text,
                        runs=[TextRun(text=text)],
                    )
                )
    if total_cells:
        logger.info("table degraded to text: %d tables, %d cells", len(doc.tables), total_cells)
    return blocks


def parse_recipe(stub: RecipeStub, images_dir: Path) -> Recipe:
    """Parse a single .docx into a ``Recipe``.

    Images are extracted into ``images_dir``. Blocks are produced for paragraphs,
    then images (in file-appearance order), then table cells degraded to text.
    """
    doc = Document(str(stub.source_path))
    blocks: list[Block] = []
    active_role: Role = "body"
    SECTION_ROLES: set[Role] = {"title", "heading_1", "heading_2", "ingredients", "steps", "notes"}

    for paragraph in doc.paragraphs:
        text = paragraph.text
        style_name = _style_name(paragraph)
        outline_level = _outline_level(paragraph)
        inferred = infer_role(text, style_name, outline_level)

        # Update the active section role when we hit a heading/section heading.
        if inferred in SECTION_ROLES:
            active_role = inferred

        runs = _runs(paragraph)
        space_before_pt, space_after_pt = _paragraph_spacing(paragraph)
        block = Block(
            kind="text",
            role=inferred,
            text=text,
            runs=runs,
            style_name=style_name,
            outline_level=outline_level,
            space_before_pt=space_before_pt,
            space_after_pt=space_after_pt,
        )

        is_list, is_ordered = _list_kind(paragraph)
        if is_list:
            block.kind = "list"
            block.is_ordered_list = is_ordered
            # List items inherit the current section role (e.g. ingredients/steps).
            if inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
                block.role = active_role
            # Steps are semantically ordered even if the source used a bullet
            # style or plain list formatting.
            if block.role == "steps":
                block.is_ordered_list = True
        elif inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
            # Plain paragraphs under a section heading also inherit the role.
            block.role = active_role

        blocks.append(block)

    # Title resolution: prefer first title or heading_1, fallback to first non-empty paragraph.
    title = ""
    title_index: int | None = None
    for i, block in enumerate(blocks):
        if block.role in {"title", "heading_1"}:
            title = block.text
            title_index = i
            break
    if not title:
        for i, block in enumerate(blocks):
            if block.text.strip():
                title = block.text.strip()
                title_index = i
                break

    # Promote the title block to the "title" role so templates can identify it.
    if title_index is not None:
        blocks[title_index].role = "title"

    # Extract images and append image blocks at the end.
    images: list[Image] = extract_images(doc, images_dir)
    for image in images:
        blocks.append(
            Block(
                kind="image",
                role="body",
                text="",
                image=image,
            )
        )

    # Degrade tables to text.
    blocks.extend(_blocks_from_tables(doc))

    return Recipe(
        recipe_id=stub.recipe_id,
        source_path=stub.source_path,
        title=title,
        section_name=stub.section_name,
        is_legacy=stub.is_legacy,
        blocks=blocks,
        images=images,
    )


def _ensure_style(document: Any, name: str) -> None:
    """Ensure the document has a style named ``name``; create it if missing."""
    try:
        document.styles[name]
    except KeyError:
        document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
