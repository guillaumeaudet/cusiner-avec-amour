"""Faithful render helpers that preserve source .docx formatting in HTML/PPTX.

The helpers here are the shared substrate used by template renderers. They treat
``Recipe.blocks`` as the canonical representation of the source document and emit
output that keeps fonts, sizes, colors, bold/italic/underline, headings, lists,
inline images, and paragraph spacing wherever the target format allows.

Templates remain responsible for layout (chrome, column/hero arrangements, slide
geometry), but they should call these helpers instead of hand-rolling plain text.
"""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import TYPE_CHECKING

from docx.oxml.ns import qn
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Pt

from docbuilder.ir.models import Block, Image, Recipe, TextRun

if TYPE_CHECKING:
    from pptx.text.text import _Paragraph, _TextFrame


def page_relative_dir(from_dir: Path, target_dir: Path) -> str:
    """Return a POSIX relative URL prefix from ``from_dir`` to ``target_dir``.

    ``from_dir`` is the directory that will contain the referencing page.
    The result ends with ``/`` so it can be prepended directly to a filename.
    """
    return os.path.relpath(target_dir, start=from_dir).replace("\\", "/") + "/"


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------


def _html_run(run: TextRun, force_style: bool = False) -> str:
    text = html.escape(run.text)
    if not text:
        return ""
    style_parts: list[str] = []
    if not force_style:
        if run.font_name:
            style_parts.append(f"font-family: {html.escape(run.font_name)}")
        if run.font_size_pt:
            style_parts.append(f"font-size: {run.font_size_pt:.1f}pt")
        if run.color:
            style_parts.append(f"color: {html.escape(run.color)}")
    if run.bold:
        text = f"<strong>{text}</strong>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.underline:
        text = f"<u>{text}</u>"
    if style_parts:
        text = f'<span style="{"; ".join(style_parts)}">{text}</span>'
    return text


def _html_block_image(image: Image, css_class: str = "", image_base: str = "../images/") -> str:
    rel = f"{image_base}{image.local_path.name}"
    cls = f' class="{html.escape(css_class)}"' if css_class else ""
    alt = html.escape(image.alt_text)
    img = f'<img{cls} src="{rel}" alt="{alt}">'
    if not image.is_cropped or not image.width_emu or not image.height_emu:
        return img
    # CSS cannot paint area beyond the source edge, so negative crops ("uncrop"
    # in Word) are clamped here; the PPTX passes them through verbatim.
    crop_l, crop_t = max(image.crop_left, 0.0), max(image.crop_top, 0.0)
    crop_r, crop_b = max(image.crop_right, 0.0), max(image.crop_bottom, 0.0)
    # Reproduce the Word crop non-destructively: the wrapper has the visible
    # (cropped-result) aspect from wp:extent, and the full uncropped source is
    # sized by the crop fractions and offset so the kept window fills it.
    vis_w, vis_h = 1 - crop_l - crop_r, 1 - crop_t - crop_b
    if vis_w <= 0 or vis_h <= 0:  # degenerate crop; show as-is
        return img
    style = f"position:relative;overflow:hidden;aspect-ratio:{image.width_emu}/{image.height_emu};"
    flip = ""
    if image.flip_h or image.flip_v:
        sx, sy = ("-" if image.flip_h else "", "-" if image.flip_v else "")
        flip = f"transform:scale({sx or '1'},{sy or '1'});"
    return (
        f'<div class="cropped-image" style="{style}">'
        f'<img{cls} src="{rel}" alt="{alt}" '
        f'style="position:absolute;width:{100 / vis_w:.4f}%;height:{100 / vis_h:.4f}%;'
        f'left:{-(crop_l / vis_w) * 100:.4f}%;top:{-(crop_t / vis_h) * 100:.4f}%;{flip}">'
        f"</div>"
    )


def _html_block_open(block: Block) -> tuple[str, str]:
    """Return (opening tag, closing tag) for a text/list block based on role."""
    role = block.role
    style_parts: list[str] = []
    if block.space_before_pt is not None:
        style_parts.append(f"margin-top: {block.space_before_pt:.1f}pt")
    if block.space_after_pt is not None:
        style_parts.append(f"margin-bottom: {block.space_after_pt:.1f}pt")
    if block.line_spacing is not None:
        style_parts.append(f"line-height: {block.line_spacing:g}")
    elif block.line_spacing_exact_pt is not None:
        style_parts.append(f"line-height: {block.line_spacing_exact_pt:.1f}pt")
    if block.alignment is not None:
        style_parts.append(f"text-align: {block.alignment}")
    style = f' style="{"; ".join(style_parts)}"' if style_parts else ""

    if role == "title":
        return f"<h1{style}>", "</h1>"
    if role == "heading_1":
        return f"<h2{style}>", "</h2>"
    if role == "heading_2":
        return f"<h3{style}>", "</h3>"
    if block.kind == "list":
        return f"<li{style}>", "</li>"
    return f"<p{style}>", "</p>"


def html_block(
    block: Block,
    *,
    image_class: str = "",
    image_base: str = "../images/",
    force_style: bool = False,
) -> str:
    """Render a single block as HTML, preserving inline formatting."""
    if block.kind == "image":
        if block.image is None:
            return ""
        return _html_block_image(block.image, image_class, image_base=image_base)

    open_tag, close_tag = _html_block_open(block)
    inner = "".join(_html_run(run, force_style=force_style) for run in block.runs)
    if not inner and block.text:
        # Fallback for blocks that have text but no runs (e.g. table cells).
        inner = html.escape(block.text)
    return f"{open_tag}{inner}{close_tag}"


def html_title(recipe: Recipe, css_class: str = "recipe-title") -> str:
    """Render the recipe title as an ``<h1>`` with source formatting preserved.

    Falls back to a plain escaped ``<h1>`` when the recipe has no title block.
    """
    block = next(
        (b for b in recipe.blocks if b.role == "title" and b.kind == "text" and b.text.strip()),
        None,
    )
    if block is None:
        return f'<h1 class="{html.escape(css_class)}">{html.escape(recipe.title)}</h1>'
    open_tag, close_tag = _html_block_open(block)
    open_tag = open_tag.replace("<h1", f'<h1 class="{html.escape(css_class)}"', 1)
    inner = "".join(_html_run(run) for run in block.runs)
    if not inner and block.text:
        inner = html.escape(block.text)
    return f"{open_tag}{inner}{close_tag}"


def html_blocks(
    blocks: list[Block],
    *,
    image_class: str = "",
    image_base: str = "../images/",
    force_style: bool = False,
    ordered_start: int = 0,
) -> str:
    """Render ``blocks`` as faithful HTML.

    List items are grouped into ``<ul>`` / ``<ol>`` automatically.
    Ordered numbering mirrors ``pptx_add_blocks``: ``ordered_start`` is
    the number of ordered items rendered before this flow (continuation
    pages of a split recipe); numbering continues across text blocks and
    images that interrupt the list, and restarts after a bullet group.
    """
    parts: list[str] = []
    current_list_tag: str | None = None
    # Ordered items rendered in this flow so far, and whether a bullet
    # group intervened (that restarts the numbering, as in the PPTX).
    ordered_consumed = 0
    bullets_intervened = False

    for block in blocks:
        if block.kind == "image":
            # Close any open list before emitting an image.
            if current_list_tag:
                parts.append(f"</{current_list_tag}>")
                current_list_tag = None
            parts.append(
                _html_block_image(block.image, image_class, image_base=image_base)
                if block.image
                else ""
            )
            continue

        if block.kind == "list":
            desired_tag = "ol" if block.is_ordered_list else "ul"
            if current_list_tag != desired_tag:
                if current_list_tag:
                    parts.append(f"</{current_list_tag}>")
                effective = ordered_start + ordered_consumed
                if desired_tag == "ol":
                    if bullets_intervened:
                        effective = 0  # a bullet group restarts the numbering
                    bullets_intervened = False
                    if effective:
                        parts.append(f'<ol start="{effective + 1}">')
                    else:
                        parts.append("<ol>")
                    current_list_tag = "ol"
                    bullets_intervened = False
                else:
                    parts.append("<ul>")
                    current_list_tag = "ul"
                    bullets_intervened = True
            if block.is_ordered_list:
                ordered_consumed += 1
            parts.append(html_block(block, image_base=image_base, force_style=force_style))
        else:
            if current_list_tag:
                parts.append(f"</{current_list_tag}>")
                current_list_tag = None
            parts.append(html_block(block, image_base=image_base, force_style=force_style))

    if current_list_tag:
        parts.append(f"</{current_list_tag}>")

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# PPTX
# ---------------------------------------------------------------------------


def _pptx_run(paragraph: _Paragraph, run: TextRun) -> None:
    """Add a run to a python-pptx paragraph, preserving formatting."""
    p_run = paragraph.add_run()
    p_run.text = run.text
    if run.font_name:
        p_run.font.name = run.font_name
    if run.font_size_pt:
        p_run.font.size = Pt(run.font_size_pt)
    if run.color:
        try:
            p_run.font.color.rgb = RGBColor.from_string(run.color.lstrip("#"))
        except Exception:
            pass
    p_run.font.bold = run.bold
    p_run.font.italic = run.italic
    p_run.font.underline = run.underline


def _pptx_block_alignment(block: Block) -> int:
    """Map the source paragraph alignment to a PP_ALIGN value."""
    alignment = block.alignment
    if alignment == "center":
        return PP_ALIGN.CENTER
    if alignment == "right":
        return PP_ALIGN.RIGHT
    if alignment == "justify":
        return PP_ALIGN.JUSTIFY
    return PP_ALIGN.LEFT


def _pptx_block_spacing(paragraph: _Paragraph, block: Block) -> None:
    """Apply source paragraph spacing and line spacing when present."""
    if block.space_before_pt is not None:
        try:
            paragraph.space_before = Pt(block.space_before_pt)
        except Exception:
            pass
    if block.space_after_pt is not None:
        try:
            paragraph.space_after = Pt(block.space_after_pt)
        except Exception:
            pass
    if block.line_spacing is not None:
        try:
            paragraph.line_spacing = block.line_spacing
        except Exception:
            pass
    elif block.line_spacing_exact_pt is not None:
        try:
            paragraph.line_spacing = Pt(block.line_spacing_exact_pt)
        except Exception:
            pass


def _copy_run_format(src: TextRun, dst) -> None:
    """Apply inline formatting from ``src`` to a python-pptx run ``dst``."""
    if src.font_name:
        dst.font.name = src.font_name
    if src.font_size_pt:
        dst.font.size = Pt(src.font_size_pt)
    if src.color:
        try:
            dst.font.color.rgb = RGBColor.from_string(src.color.lstrip("#"))
        except Exception:
            pass
    dst.font.bold = src.bold
    dst.font.italic = src.italic
    dst.font.underline = src.underline


def pptx_add_block(text_frame: _TextFrame, block: Block, bullet_prefix: str | None = None) -> None:
    """Add a paragraph to ``text_frame`` that faithfully renders ``block``."""
    paragraph = (
        text_frame.paragraphs[0]
        if text_frame.paragraphs and text_frame.text == ""
        else text_frame.add_paragraph()
    )
    paragraph.alignment = _pptx_block_alignment(block)
    _pptx_block_spacing(paragraph, block)

    if block.kind == "image":
        # Images are added by the caller as shapes; render alt text as placeholder.
        paragraph.text = block.image.alt_text if block.image else ""
        return

    if bullet_prefix:
        prefix_run = paragraph.add_run()
        prefix_run.text = bullet_prefix
        if block.runs:
            _copy_run_format(block.runs[0], prefix_run)

    if block.runs:
        for run in block.runs:
            _pptx_run(paragraph, run)
    elif block.text:
        p_run = paragraph.add_run()
        p_run.text = block.text

    # Apply default bullet/numbering indentation for list blocks.
    if block.kind == "list":
        paragraph.level = 0


def pptx_add_blocks(text_frame: _TextFrame, blocks: list[Block], ordered_start: int = 0) -> None:
    """Add all blocks to a text frame, preserving formatting.

    List items receive a bullet or number prefix because python-pptx does not
    expose bullet-style controls in its public API. ``ordered_start`` is the
    number of ordered items rendered before this flow (continuation pages of
    a split recipe), so numbered steps continue across pages.
    """
    ordered_counter = ordered_start
    prev_ordered: bool | None = None
    for block in blocks:
        bullet_prefix: str | None = None
        if block.kind == "list":
            current_ordered = block.is_ordered_list
            # Reset the numbering only on a bullet↔number transition
            # between items of this flow — not at the first list item,
            # where ``ordered_start`` must survive page splits.
            if prev_ordered is not None and current_ordered != prev_ordered:
                ordered_counter = 0
                prev_ordered = current_ordered
            ordered_counter += 1
            bullet_prefix = f"{ordered_counter}. " if current_ordered else "• "
        else:
            prev_ordered = None
        pptx_add_block(text_frame, block, bullet_prefix=bullet_prefix)


def pptx_add_image(
    slide,
    image: Image,
    left: float,
    top: float,
    width: float | None = None,
    height: float | None = None,
) -> object:
    """Add a picture to a slide, preserving source dimensions if available."""
    if width is None and image.width_emu:
        width = Emu(image.width_emu)
    if height is None and image.height_emu:
        height = Emu(image.height_emu)
    picture = slide.shapes.add_picture(
        str(image.local_path),
        left,
        top,
        width=width,
        height=height,
    )
    _apply_picture_edits(picture, image)
    return picture


def _apply_picture_edits(picture: object, image: Image) -> None:
    """Reproduce Word's non-destructive image edits on the placed picture.

    The frame holds the document size (extent); crop, rotation, and flips are
    re-applied as picture properties, exactly mirroring how Word displays the
    cropped-then-scaled result.
    """
    if image.is_cropped:
        picture.crop_left = image.crop_left
        picture.crop_right = image.crop_right
        picture.crop_top = image.crop_top
        picture.crop_bottom = image.crop_bottom
    if image.rotation_deg:
        picture.rotation = image.rotation_deg
    if image.flip_h or image.flip_v:
        xfrm = picture._element.spPr.find(qn("a:xfrm"))
        if xfrm is not None:
            if image.flip_h:
                xfrm.set("flipH", "1")
            if image.flip_v:
                xfrm.set("flipV", "1")
