"""Render book-matter .docx files (title page, preface, acknowledgements...).

Matter documents are not recipes: they are whole-document book chrome, used
for both front matter (before the TOC) and end matter (after the last
section). Each file is poured into a single slide as taken from the source:
paragraph order, empty paragraphs (which carry the vertical layout), run
formatting (font, size, bold, italic, colour) and paragraph alignment are
all preserved 1:1.

The slide reproduces the source document's own page geometry: the text
flows into the source's page box (its page size minus its margins, clamped
to the deck page), so line wrapping and whitespace land where Word put
them. Faces the document embeds (Word writes them into the file when the
family is not installed) are re-embedded into the deck, and their real
metrics drive everything: line heights are pinned to EXACT point values
(size x hhea pitch x the paragraph's line rule) so every layout engine
flows the pour identically, and line counts come from the engine's own
per-character wrap of the embedded face.

Floating (anchored) drawings — photos and decorative frames positioned
behind or in front of the text — are placed at their source positions:
x from ``wp:positionH`` (column/margin/page-relative offset) and y from
``wp:positionV`` stacked on the anchor paragraph's flow position — which
is now exact by construction, since the pour renders every line at the
same pinned heights the anchor computation uses. Word's non-destructive
image edits (crop, rotation, flips) are re-applied on the placed picture.

Tables and inline images are not supported and produce a WARNING when
found.
"""

from __future__ import annotations

import io
import hashlib
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from docx import Document
from docx.enum.dml import MSO_COLOR_TYPE
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Pt
from pptx.slide import Slide

from docbuilder.docx_util import paragraph_mark_size_pt, section_page_box
from docbuilder.embed_fonts import docx_embedded_fonts, embedded_advance_em, embedded_pitch_em
from docbuilder.ir.images import _alt_text, _crop_fractions, _first_extent, _rotation_flip
from docbuilder.ir.models import Image
from docbuilder.logging import get_logger
from docbuilder.render.faithful import _apply_picture_edits
from docbuilder.text_metrics import (
    average_advance_em,
    office_font_pitch_em,
    wrapped_line_count_from_data,
)

if TYPE_CHECKING:
    from pptx.presentation import Presentation


_EMU_PER_IN = 914400.0

# Advance-width fallback for fonts neither measurable on disk nor present
# among the document's embedded faces: 9.44 chars/inch at 11pt (the
# render.simple_pages calibration), i.e. an average 0.693 em set width.
_FALLBACK_ADVANCE_EM = 0.6935

# Fallback page box when a matter .docx carries no section (python-docx
# documents always have one; this mirrors the renderer's historic layout).
_FALLBACK_MARGIN_IN = 0.25

_BLIP_PATH = f".//{qn('a:blip')}"
# Word wrap modes that would demand text flowing around the image: without
# text-level wrap support the composition cannot be reproduced.
_WRAP_MODES = {
    qn("wp:wrapSquare"): "square",
    qn("wp:wrapTight"): "tight",
    qn("wp:wrapTopAndBottom"): "top-and-bottom",
}

_ALIGN_BY_NAME = {
    WD_PARAGRAPH_ALIGNMENT.LEFT: None,
    WD_PARAGRAPH_ALIGNMENT.CENTER: "CENTER",
    WD_PARAGRAPH_ALIGNMENT.RIGHT: "RIGHT",
    WD_PARAGRAPH_ALIGNMENT.JUSTIFY: "JUSTIFY",
}

logger = get_logger()


def _usable_paths(paths: list[Path], label: str = "Front-matter") -> list[Path]:
    """Filter matter paths, warning when a file is missing."""
    usable: list[Path] = []
    for path in paths:
        if path.is_file():
            usable.append(path)
        else:
            logger.warning("%s file not found (skipped): %s", label, path)
    return usable


@dataclass
class _FloatingImage:
    """One anchored ``w:drawing`` extracted from a matter document."""

    blob: bytes
    image: Image  # metadata model: crop/rotation/flip application
    behind: bool  # ``behindDoc`` — inserted early so it sits under the text
    pos_x: tuple[str, float] | None  # (relativeFrom, offset inches)
    pos_y: tuple[str, float] | None


def _content_box(
    doc: Any,
    page_w_in: float,
    page_h_in: float,
    doc_name: str,
) -> tuple[float, float, float, float]:
    """The source document's content box, clamped to the deck page.

    Returns ``(left_in, top_in, width_in, height_in)``. A4 sources (taller
    than the Letter deck) clamp their content height to the space below the
    top margin; margins at or beyond the deck edge clamp to the edge.
    """
    if not doc.sections:
        logger.warning(
            "Matter %s has no page section; falling back to a full-bleed layout",
            doc_name,
        )
        return (
            _FALLBACK_MARGIN_IN,
            _FALLBACK_MARGIN_IN,
            page_w_in - 2 * _FALLBACK_MARGIN_IN,
            page_h_in - 2 * _FALLBACK_MARGIN_IN,
        )
    src_w, src_h, left, top, right, bottom = section_page_box(doc.sections[0])

    box_w = src_w - left - right
    box_h = src_h - top - bottom

    clamped = False
    if left >= page_w_in:
        left = page_w_in
        clamped = True
    if top >= page_h_in:
        top = page_h_in
        clamped = True
    if top + box_h > page_h_in:
        box_h = page_h_in - top
        clamped = True
    if left + box_w > page_w_in:
        box_w = page_w_in - left
        clamped = True
    if box_w <= 0 or box_h <= 0:
        clamped = True
        box_w = max(box_w, page_w_in * 0.9)
        box_h = max(box_h, page_h_in * 0.9)
    if clamped:
        logger.warning(
            "Matter page box does not fit the deck page; clamped to "
            "(left %.2f, top %.2f, %.2f x %.2f in)",
            left,
            top,
            box_w,
            box_h,
        )
    return left, top, box_w, box_h


def _parse_position(anchor: Any, tag: str) -> tuple[str, float] | None:
    """One ``wp:positionH``/``wp:positionV`` as ``(relativeFrom, inches)``.

    Returns None when the anchor uses ``wp:align`` (align-to-edge rather
    than a numeric offset) or carries an unusable offset; the caller warns.
    """
    el = anchor.find(qn(tag))
    if el is None:
        return None
    relative = el.get("relativeFrom") or "column"
    offset = el.find(qn("wp:posOffset"))
    if offset is None or not offset.text:
        return None
    try:
        return relative, int(offset.text) / _EMU_PER_IN
    except ValueError:
        return None


def _collect_floating_images(
    doc: Any, doc_name: str, enhance_cfg=None
) -> list[tuple[int, _FloatingImage]]:
    """Extract every anchored ``w:drawing`` as ``(anchor_paragraph_index, …)``.

    Blobs are taken verbatim (dedup happens inside python-pptx when the same
    image part is embedded twice on a slide). Inline drawings are skipped
    here — they are covered by the unsupported-shapes warning.
    """
    floatings: list[tuple[int, _FloatingImage]] = []
    for idx, para in enumerate(doc.paragraphs):
        for drawing in para._p.iter(qn("w:drawing")):
            anchor = drawing.find(qn("wp:anchor"))
            if anchor is None:
                continue  # inline drawing: covered by the inline warning

            blip = anchor.find(_BLIP_PATH)
            r_id = blip.get(qn("r:embed")) if blip is not None else None
            try:
                part = doc.part.related_parts[r_id]
            except KeyError:
                logger.warning(
                    "Floating image in %s: missing image part (rId %s); skipped",
                    doc_name,
                    r_id,
                )
                continue

            for wrap_el in anchor:
                mode = _WRAP_MODES.get(wrap_el.tag)
                if mode:
                    logger.warning(
                        "Floating image in %s uses %s text wrap, which the "
                        "slide does not reproduce (text flows over/under it)",
                        doc_name,
                        mode,
                    )
                    break

            pos_x = _parse_position(anchor, "wp:positionH")
            pos_y = _parse_position(anchor, "wp:positionV")
            if pos_x is None or pos_y is None:
                logger.warning(
                    "Floating image in %s has no numeric position (%s-aligned); skipped",
                    doc_name,
                    "top/bottom" if pos_y is None else "left/right",
                )
                continue

            width_emu, height_emu = _first_extent(drawing)
            image = Image(
                # The bytes are embedded into the slide via BytesIO; the part
                # name is only a placeholder for the path the model requires.
                local_path=Path(str(part.partname)),
                sha256=hashlib.sha256(part.blob).hexdigest(),
                width_emu=width_emu,
                height_emu=height_emu,
                content_type=getattr(part, "content_type", None),
                alt_text=_alt_text(drawing),
                **_crop_fractions(drawing),
                **_rotation_flip(drawing),
            )
            floatings.append(
                (
                    idx,
                    _FloatingImage(
                        blob=_maybe_enhance_blob(image, part.blob, enhance_cfg),
                        image=image,
                        behind=anchor.get("behindDoc") == "1",
                        pos_x=pos_x,
                        pos_y=pos_y,
                    ),
                )
            )
    return floatings


def _maybe_enhance_blob(image: Image, blob: bytes, enhance_cfg) -> bytes:
    """Enhance a matter-page floating photo when enhancement is configured."""
    if enhance_cfg is None:
        return blob
    from docbuilder.enhance import EnhanceError, enhance_blob

    try:
        enhanced = enhance_blob(image, blob, enhance_cfg.min_dpi)
    except EnhanceError as exc:
        logger.warning("[enhance] floating image left as-is: %s", exc)
        return blob
    return enhanced if enhanced is not None else blob


def _spacing_attrs(sp_el: Any) -> tuple[float | None, float | None, float | None, str | None]:
    """One ``w:spacing`` element's ``(before_pt, after_pt, line, rule)``, or
    per-field Nones where an attribute is absent (each inherits separately)."""
    if sp_el is None:
        return (None, None, None, None)

    def pt(attr: str) -> float | None:
        raw = sp_el.get(qn(attr))
        if raw is None:
            return None
        try:
            return float(raw) / 20.0  # twips → points
        except ValueError:
            return None

    line_raw = sp_el.get(qn("w:line"))
    line: float | None = None
    if line_raw is not None:
        try:
            line = float(line_raw)
        except ValueError:
            line = None
    return (pt("w:before"), pt("w:after"), line, sp_el.get(qn("w:lineRule")))


def _doc_default_spacing(doc: Any) -> tuple[float | None, float | None, float | None, str | None]:
    """The ``docDefaults`` pPr spacing: Word applies it to every paragraph
    that does not carry its own ``w:spacing``."""
    styles = doc.styles.element
    defaults = styles.find(qn("w:docDefaults"))
    if defaults is None:
        return (None, None, None, None)
    ppr = defaults.find(f"{qn('w:pPrDefault')}/{qn('w:pPr')}")
    return _spacing_attrs(ppr.find(qn("w:spacing")) if ppr is not None else None)


def _paragraph_spacing(
    source_para: Any,
    doc: Any,
) -> tuple[float, float, float | None, float | None]:
    """Effective paragraph spacing ``(before_pt, after_pt, multiple, exact_pt)``.

    Each attribute is read from the paragraph's own ``w:pPr/w:spacing`` and
    falls back field-by-field to the document defaults. Word semantics:
    ``line`` with an auto rule is a multiple of single spacing in 240ths of a
    line (276 = 1.15); with exact/atLeast rules it is twentieths of a point.
    """
    direct, default = None, None
    pPr = source_para._p.pPr
    sp_el = pPr.find(qn("w:spacing")) if pPr is not None else None
    if sp_el is not None:
        direct = _spacing_attrs(sp_el)
        default = _doc_default_spacing(doc)
    else:
        default = _doc_default_spacing(doc)
    fields = [
        (direct_field if direct_field is not None else default_field)
        for direct_field, default_field in zip(direct or (None, None, None, None), default)
    ]
    before_pt, after_pt, line, rule = fields
    multiple = exact = None
    line_pt = float(line) if line is not None else None
    if line_pt is not None:
        if rule == "exact" or rule == "atLeast":
            exact = line_pt / 20.0
        else:
            # Word defaults a line value without an explicit rule to auto.
            multiple = line_pt / 240.0
    return (float(before_pt or 0.0), float(after_pt or 0.0), multiple, exact)


def _apply_paragraph_spacing(
    target_para: Any,
    spacing: tuple[float, float, Any, Any],
    *,
    exact_line_pt: float | None = None,
) -> None:
    """Put the source spacing on a python-pptx paragraph.

    ``exact_line_pt`` pins the line height to an exact point size instead
    of the source's multiple: every layout engine resolves "1.15×" against
    its own font metrics and flows differently, so the pour states the
    line box outright (size × pitch × multiple — the numbers Word's own
    basis produces) and the rendered flow becomes engine-independent."""
    from pptx.util import Pt as PptxPt  # pptx Length, not docx.shared's

    before_pt, after_pt, _multiple, exact_pt = spacing
    if before_pt:
        target_para.space_before = PptxPt(before_pt)
    if after_pt:
        target_para.space_after = PptxPt(after_pt)
    if exact_line_pt is not None:
        target_para.line_spacing = PptxPt(exact_line_pt)
    elif exact_pt is not None:
        target_para.line_spacing = PptxPt(exact_pt)


def _apply_paragraph_indent(source_para: Any, target_para: Any) -> None:
    """Copy the source's ``w:ind`` left/hanging/first-line indents (as EMU)."""
    pPr = source_para._p.pPr
    ind = pPr.find(qn("w:ind")) if pPr is not None else None
    if ind is None:
        return
    dst = target_para._p.get_or_add_pPr()

    def emu(twips: str) -> str | None:
        try:
            return str(int(float(twips) / 20 * 12700))
        except ValueError:
            return None

    left = ind.get(qn("w:left")) or ind.get(qn("w:start"))
    if left is not None and emu(left) is not None:
        dst.set("marL", emu(left) or "")
    first = ind.get(qn("w:firstLine"))
    hanging = ind.get(qn("w:hanging"))
    if first is not None and emu(first) is not None:
        dst.set("indent", emu(first) or "")
    elif hanging is not None and emu(hanging) is not None:
        dst.set("indent", f"-{emu(hanging)}")


def _paragraph_mark_font(source_para: Any) -> str | None:
    """The font the paragraph's mark would use: ``w:pPr/w:rPr/w:rFonts``
    (Word sizes empty lines with the mark's own face)."""
    pPr = source_para._p.pPr
    rPr = pPr.find(qn("w:rPr")) if pPr is not None else None
    if rPr is None:
        return None
    fonts = rPr.find(qn("w:rFonts"))
    if fonts is None:
        return None
    ascii_name = fonts.get(qn("w:ascii"))
    resolved = ascii_name if ascii_name else fonts.get(qn("w:hAnsi"))
    return str(resolved) if resolved else None


@dataclass
class _FontMetrics:
    """Real-metric lookup for the faces a matter document embeds.

    ``pitches`` — line pitch (em) read from the face's hhea table; the
    basis Word lays the document out on (verified: this basis is the one
    under which the source page composition fits its own content box).
    ``advances`` — mean character advance (em) for the fallback wrap model.
    ``faces`` — the regular face's bytes, for true engine wrap counts."""

    pitches: dict[str, float] = field(default_factory=dict)
    advances: dict[str, float] = field(default_factory=dict)
    faces: dict[str, bytes] = field(default_factory=dict)


def _font_metrics(embedded: list[Any]) -> _FontMetrics:
    """Build the metric lookup from decoded embedded faces."""
    metrics = _FontMetrics(
        pitches=embedded_pitch_em(embedded),
        advances=embedded_advance_em(embedded),
    )
    for font in embedded:
        if font.style == "regular" and font.typeface not in metrics.faces:
            metrics.faces[font.typeface] = font.data
    return metrics


def _pitch_for(metrics: _FontMetrics, font_name: str | None) -> float:
    """Line pitch (em) for a font: embedded face, else disk/CoreText guess."""
    if metrics.pitches and font_name and font_name in metrics.pitches:
        return metrics.pitches[font_name]
    return office_font_pitch_em(font_name)


def _dominant_font_and_size(source_para: Any, doc: Any) -> tuple[float, str | None]:
    """(size_pt, font_name) the paragraph renders at: the largest explicit
    run size (the paragraph mark's size when no run carries one) with the
    first named run's face — empty lines fall back to the mark's own face,
    which is what Word sizes them with."""
    size: float | None = None
    font_name: str | None = None
    for run in source_para.runs:
        if size is None and run.font.size is not None:
            size = run.font.size.pt
        if font_name is None and run.font.name:
            font_name = run.font.name
    if size is None:
        size = paragraph_mark_size_pt(source_para, doc)
    if font_name is None and (not source_para.runs or not source_para.text.strip()):
        font_name = _paragraph_mark_font(source_para)
    return size, font_name


def _paragraph_heights(
    doc: Any,
    box_w_in: float,
    metrics: _FontMetrics | None = None,
) -> list[float]:
    """Estimated rendered height (inches) of each source paragraph.

    Line counts come from the engine's own wrap (per-character advances of
    the embedded face, greedy word wrap) when the face is available, else
    the chars-per-line / line-pitch model the page planners use. Each line
    is as tall as the font's pitch times the run size times the paragraph's
    effective line rule (document defaults included) — the exact numbers
    the pour pins the slide to — plus before/after spacing. Empty
    paragraphs carry their paragraph-mark height.
    """
    metrics = metrics or _FontMetrics()
    heights: list[float] = []
    for para in doc.paragraphs:
        size, font_name = _dominant_font_and_size(para, doc)
        if para.text.strip():
            face = metrics.faces.get(font_name) if font_name else None
            if face is not None:
                lines = wrapped_line_count_from_data(face, para.text, size, box_w_in)
            else:
                advance_em = (
                    metrics.advances.get(font_name) if font_name else None
                ) or average_advance_em(font_name)
                if advance_em is None:
                    advance_em = _FALLBACK_ADVANCE_EM
                chars_per_line = max(box_w_in / (advance_em * size / 72.0), 1.0)
                lines = max(1, math.ceil(len(para.text) / chars_per_line))
        else:
            lines = 1
        spacing = _paragraph_spacing(para, doc)
        before_pt, after_pt, multiple, exact_pt = spacing
        if exact_pt is not None:
            line_height_in = exact_pt / 72.0
        else:
            pitch = _pitch_for(metrics, font_name)
            line_height_in = size * pitch * (multiple if multiple is not None else 1.0) / 72.0
        heights.append(lines * line_height_in + (before_pt + after_pt) / 72.0)
    return heights


def _paragraph_tops(
    doc: Any,
    box_w_in: float,
    metrics: _FontMetrics | None = None,
) -> list[float]:
    """Flow position (inches, from the content box top) of each paragraph."""
    tops: list[float] = []
    y = 0.0
    for height in _paragraph_heights(doc, box_w_in, metrics):
        tops.append(y)
        y += height
    return tops


def _resolve_x(position: tuple[str, float], box_left_in: float, deck_w_in: float) -> float:
    """Slide x (inches) of a ``positionH`` offset, by its relativeFrom."""
    relative, offset = position
    if relative in ("column", "character", "margin"):
        return box_left_in + offset
    if relative == "page":
        return offset
    logger.warning("Unsupported positionH relativeFrom %r; anchoring to the column", relative)
    return box_left_in + offset


def _resolve_y(
    position: tuple[str, float],
    box_top_in: float,
    anchor_top_in: float,
    deck_h_in: float,
) -> float:
    """Slide y (inches) of a ``positionV`` offset, by its relativeFrom."""
    relative, offset = position
    if relative in ("paragraph", "line", "bottomMargin"):
        return box_top_in + anchor_top_in + offset
    if relative in ("margin", "topMargin"):
        return box_top_in + offset
    if relative == "page":
        return offset
    logger.warning("Unsupported positionV relativeFrom %r; anchoring to the paragraph", relative)
    return box_top_in + anchor_top_in + offset


def _rotated_bounds(rotation_deg: float, w_in: float, h_in: float) -> tuple[float, float]:
    """Visual bounding box ``(w, h)`` of a shape rotated by ``rotation_deg``.

    A 90°/270° rotation swaps the sides about the same center; any other
    rotation leaves the bounds alone.
    """
    if rotation_deg % 180.0 == 90.0:
        return h_in, w_in
    return w_in, h_in


def _add_floating_image(
    slide: Slide,
    floating: _FloatingImage,
    *,
    box_left_in: float,
    box_top_in: float,
    anchor_top_in: float,
    deck_w_in: float,
    deck_h_in: float,
    doc_name: str,
) -> None:
    """Add one floating image to the slide at its resolved position."""
    from pptx.util import Emu, Inches

    if floating.pos_x is None or floating.pos_y is None:
        logger.warning("Floating image in %s has no position; skipped", doc_name)
        return

    x_in = _resolve_x(floating.pos_x, box_left_in, deck_w_in)
    y_in = _resolve_y(floating.pos_y, box_top_in, anchor_top_in, deck_h_in)

    w_emu = floating.image.width_emu
    h_emu = floating.image.height_emu
    if w_emu and h_emu:
        w_in, h_in = w_emu / _EMU_PER_IN, h_emu / _EMU_PER_IN
        # Word positions the anchor at the VISUAL (rotated) bounding box —
        # for a 90°-rotated picture that box is side-swapped — while a
        # python-pptx frame is the pre-rotation box. Put the pre-rotation
        # frame concentric with the visual box so the rendered picture
        # lands where Word put it.
        rotation = floating.image.rotation_deg or 0.0
        visual_w, visual_h = _rotated_bounds(rotation, w_in, h_in)
        clamped = x_in < 0 or y_in < 0 or x_in + visual_w > deck_w_in or y_in + visual_h > deck_h_in
        if clamped:
            x_in = max(0.0, min(x_in, deck_w_in - visual_w))
            y_in = max(0.0, min(y_in, deck_h_in - visual_h))
            logger.warning(
                "Floating image in %s falls off the page; clamped to the "
                "deck page at (%.2f, %.2f) in",
                doc_name,
                x_in,
                y_in,
            )
        picture = slide.shapes.add_picture(
            io.BytesIO(floating.blob),
            Inches(x_in + (visual_w - w_in) / 2.0),
            Inches(y_in + (visual_h - h_in) / 2.0),
            width=Emu(w_emu),
            height=Emu(h_emu),
        )
    else:
        # No stored extent: place at natural size from the image bytes.
        logger.warning(
            "Floating image in %s has no stored size; placed at its natural size",
            doc_name,
        )
        picture = slide.shapes.add_picture(io.BytesIO(floating.blob), Inches(x_in), Inches(y_in))
    _apply_picture_edits(picture, floating.image)


def render_front_matter_doc(
    prs: Presentation,
    docx_path: Path,
    page_w_in: float,
    page_h_in: float,
    enhance_cfg=None,
) -> Slide:
    """Render one matter .docx as a single rich-text slide."""
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches

    doc = Document(str(docx_path))
    doc_name = Path(docx_path).name

    n_unsupported = len(doc.inline_shapes) + len(doc.tables)
    if n_unsupported:
        logger.warning(
            "Front matter %s: %d inline shape(s)/table(s) are not rendered "
            "(text and floating images only)",
            doc_name,
            n_unsupported,
        )

    box_left_in, box_top_in, box_w_in, box_h_in = _content_box(doc, page_w_in, page_h_in, doc_name)
    floatings = _collect_floating_images(doc, doc_name, enhance_cfg)
    # Faces embedded in the document (Word writes the exact faces into the
    # file when the family is not installed) drive everything: their real
    # metrics describe how Word laid the page out, while name lookups would
    # measure a substituted system font.
    metrics = _font_metrics(docx_embedded_fonts(Path(docx_path)))
    tops = _paragraph_tops(doc, box_w_in, metrics)

    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # behindDoc images first: slide shapes stack in insertion order, so the
    # frames land under both the text box and the in-front pictures below.
    for para_idx, floating in floatings:
        if floating.behind:
            _add_floating_image(
                slide,
                floating,
                box_left_in=box_left_in,
                box_top_in=box_top_in,
                anchor_top_in=tops[para_idx] if para_idx < len(tops) else 0.0,
                deck_w_in=page_w_in,
                deck_h_in=page_h_in,
                doc_name=doc_name,
            )

    box = slide.shapes.add_textbox(
        Inches(box_left_in),
        Inches(box_top_in),
        Inches(box_w_in),
        Inches(box_h_in),
    )
    tf = box.text_frame
    tf.word_wrap = True
    # Mirror Word's default tab interval (w:defaultTabStop, 720 twips =
    # 0.5in) so hand-tabbed lines (e.g. the signature row) land where they
    # do in the source document rather than at a PowerPoint default.
    settings = doc.settings.element
    tab_el = settings.find(qn("w:defaultTabStop"))
    tab_twips = 720.0
    if tab_el is not None and tab_el.get(qn("w:val")) is not None:
        try:
            tab_twips = float(tab_el.get(qn("w:val")))
        except ValueError:
            tab_twips = 720.0
    tf._bodyPr.set("defTabSz", str(int(tab_twips / 20 * 12700)))

    for idx, source_para in enumerate(doc.paragraphs):
        para = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()

        spacing = _paragraph_spacing(source_para, doc)
        before_pt, after_pt, multiple, exact_pt = spacing
        # Pin every line box to an exact point height (size × pitch × rule)
        # so the slide's flow is the same in every layout engine — and the
        # same numbers the image anchors were computed against.
        para_size, para_font = _dominant_font_and_size(source_para, doc)
        pitch = _pitch_for(metrics, para_font)
        if exact_pt is None:
            rule = multiple if multiple is not None else 1.0
            exact_pt = para_size * pitch * rule
        _apply_paragraph_spacing(para, spacing, exact_line_pt=exact_pt)
        _apply_paragraph_indent(source_para, para)

        if not source_para.runs:
            # Empty source line: keep the vertical layout by giving the empty
            # paragraph the height the source would have used.
            para.font.size = Pt(paragraph_mark_size_pt(source_para, doc))
            continue

        if source_para.alignment is None:
            target_align = None
        else:
            target_align = _ALIGN_BY_NAME.get(source_para.alignment)
        if target_align is not None:
            para.alignment = getattr(PP_ALIGN, target_align)

        for source_run in source_para.runs:
            run = para.add_run()
            run.text = source_run.text
            font = run.font
            if source_run.font.size is not None:
                font.size = Pt(source_run.font.size.pt)
            if source_run.font.name is not None:
                font.name = source_run.font.name
            if source_run.font.bold is not None:
                font.bold = source_run.font.bold
            if source_run.font.italic is not None:
                font.italic = source_run.font.italic
            color = source_run.font.color
            if color is not None and color.type is MSO_COLOR_TYPE.RGB:
                font.color.rgb = color.rgb

    for para_idx, floating in floatings:
        if not floating.behind:
            _add_floating_image(
                slide,
                floating,
                box_left_in=box_left_in,
                box_top_in=box_top_in,
                anchor_top_in=tops[para_idx] if para_idx < len(tops) else 0.0,
                deck_w_in=page_w_in,
                deck_h_in=page_h_in,
                doc_name=doc_name,
            )

    return cast(Slide, slide)
