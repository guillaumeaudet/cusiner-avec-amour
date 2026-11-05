"""Shared python-docx helpers used by ingest and render layers."""

from __future__ import annotations

import re
from typing import Any

from docx.oxml.ns import qn

_EMPTY_FALLBACK_PT = 12.0

_MEASURE_IN = re.compile(r"^\s*([+-]?[0-9]+(?:\.[0-9]*)?)\s*(mm|cm|in|pt|pc|pi)\s*$")
_MEASURE_EM = {"mm": 36000, "cm": 360000, "in": 914400, "pt": 12700, "pc": 152400, "pi": 152400}


def pg_dim_in(pg_el: Any, attr_val: str) -> float:
    """One ``pgSz``/``pgMar`` dimension in inches, tolerant of non-integer
    twip text ('1440.0000000000002') and universal measures ('1in', '2cm').

    python-docx's typed attributes parse these strictly (``int(str_value)``)
    and crash on the stray-float margins some editors leave in the file, so
    the raw attribute is read directly; a missing attribute falls back to a
    0 margin (python-docx's own default)."""
    if pg_el is None:
        return 0.0
    raw = pg_el.get(qn(attr_val))
    if raw is None:
        return 0.0
    try:
        return float(raw) / 1440.0  # twips → inches
    except ValueError:
        pass
    match = _MEASURE_IN.match(raw)
    if match is None:
        return 0.0
    return float(match.group(1)) * _MEASURE_EM[match.group(2)] / 914400.0


def section_page_box(section: Any) -> tuple[float, float, float, float, float, float]:
    """A .docx section's page geometry in inches:
    ``(page_width, page_height, left, top, right, bottom)`` margins.

    Renderers that reproduce the source layout flow into this box so output
    breaks and whitespace land where the document's own layout put them."""
    sectPr = section._sectPr
    pgSz = sectPr.find(qn("w:pgSz"))
    pgMar = sectPr.find(qn("w:pgMar"))
    return (
        pg_dim_in(pgSz, "w:w"),
        pg_dim_in(pgSz, "w:h"),
        pg_dim_in(pgMar, "w:left"),
        pg_dim_in(pgMar, "w:top"),
        pg_dim_in(pgMar, "w:right"),
        pg_dim_in(pgMar, "w:bottom"),
    )


def paragraph_mark_size_pt(paragraph: Any, doc: Any) -> float:
    """Height Word gives a line in this document: paragraph-mark size first,
    then the Normal style, then the document default, then a 12pt fallback."""
    pPr = paragraph._p.pPr
    if pPr is not None:
        rPr = pPr.find(qn("w:rPr"))
        if rPr is not None:
            sz = rPr.find(qn("w:sz"))
            if sz is not None and sz.get(qn("w:val")):
                return float(sz.get(qn("w:val"))) / 2.0
    try:
        style_size = doc.styles["Normal"].font.size
        if style_size is not None:
            return float(style_size.pt)
    except KeyError:
        pass
    styles = doc.styles.element
    default = styles.find(qn("w:docDefaults"))
    if default is not None:
        sz = default.find(qn("w:rPrDefault") + "/" + qn("w:rPr") + "/" + qn("w:sz"))
        if sz is not None and sz.get(qn("w:val")):
            return float(sz.get(qn("w:val"))) / 2.0
    return _EMPTY_FALLBACK_PT
