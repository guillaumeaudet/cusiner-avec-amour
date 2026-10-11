"""Shared python-docx helpers used by ingest and render layers."""

from __future__ import annotations

from typing import Any

from docx.oxml.ns import qn

_EMPTY_FALLBACK_PT = 12.0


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
