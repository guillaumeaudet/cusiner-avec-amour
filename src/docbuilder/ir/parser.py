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


def _runs(paragraph: Paragraph) -> list[TextRun]:
    return [
        TextRun(
            text=run.text,
            bold=bool(run.bold),
            italic=bool(run.italic),
            underline=bool(run.underline),
        )
        for run in paragraph.runs
    ]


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
        block = Block(
            kind="text",
            role=inferred,
            text=text,
            runs=runs,
        )

        is_list, is_ordered = _list_kind(paragraph)
        if is_list:
            block.kind = "list"
            block.is_ordered_list = is_ordered
            # List items inherit the current section role (e.g. ingredients/steps).
            if inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
                block.role = active_role
        elif inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
            # Plain paragraphs under a section heading also inherit the role.
            block.role = active_role

        blocks.append(block)

    # Title resolution: prefer first title or heading_1, fallback to first non-empty paragraph.
    title = ""
    for block in blocks:
        if block.role in {"title", "heading_1"}:
            title = block.text
            break
    if not title:
        for block in blocks:
            if block.text.strip():
                title = block.text.strip()
                break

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
