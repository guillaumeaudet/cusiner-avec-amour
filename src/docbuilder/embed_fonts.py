"""Fonts embedded in matter .docx files, carried into the deck.

Word embeds the exact faces a document uses into the file
(``word/fonts/*`` obfuscated ODTTF parts, referenced from
``fontTable.xml`` with a per-face GUID key). A machine that never
installed the family — Playfair Display, say — cannot resolve the name:
PowerPoint would substitute and flow the matter pages differently — and
the whole page then lands wrong.

This module decodes those embedded faces (the ODTTF obfuscation is an
XOR of the first 32 bytes with the GUID key) and, after the matter pages
are rendered, re-embeds them into the .pptx as plain ``ppt/fonts/*.fntdata``
parts with a ``p:embeddedFontLst`` — the very mechanism PowerPoint itself
writes — so the deck renders with the same faces Word printed from, and
``hhea_pitch_em`` can feed the flow estimator the same metrics.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from xml.etree import ElementTree as ET

from docbuilder.logging import get_logger

if TYPE_CHECKING:
    from pptx.presentation import Presentation


logger = get_logger()

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

_STYLE_TAGS = {
    "embedRegular": "regular",
    "embedBold": "bold",
    "embedItalic": "italic",
    "embedBoldItalic": "boldItalic",
}
_PPTX_STYLE_TAGS = {
    "regular": None,
    "bold": "bold",
    "italic": "italic",
    "boldItalic": "boldItalic",
}


@dataclass(frozen=True)
class EmbeddedFont:
    """One face embedded in a .docx, decoded (plain sfnt bytes)."""

    typeface: str
    style: str  # regular / bold / italic / boldItalic
    data: bytes


def _deobfuscate_odttf(blob: bytes, font_key: str | None) -> bytes:
    """Strip the ODTTF obfuscation: the first 32 bytes XORed with the
    font's GUID key (16 bytes, reversed), per the OOXML embedded-font
    spec. An all-zero key (Word's for un-obfuscated embeds) is a no-op."""
    hex_part = (font_key or "").strip("{}").replace("-", "")
    if not hex_part:
        return blob
    try:
        guid = bytes.fromhex(hex_part)
    except ValueError:
        logger.warning("Embedded font key %r is not a GUID; using bytes as-is", font_key)
        return blob
    if len(guid) != 16:
        return blob
    key = guid[::-1]
    head = bytearray(blob[:32])
    for i, _ in enumerate(head):
        head[i] ^= key[i % 16]
    return bytes(head) + blob[32:]


def docx_embedded_fonts(docx_path: Path) -> list[EmbeddedFont]:
    """Decode every embedded face of a .docx (empty when it embeds none)."""
    with zipfile.ZipFile(docx_path) as archive:
        names = set(archive.namelist())
        if "word/fontTable.xml" not in names:
            return []

        rel_target: dict[str, str] = {}
        rel_path = "word/_rels/fontTable.xml.rels"
        if rel_path in names:
            for rel in (
                r
                for r in ET.fromstring(archive.read(rel_path))
                if r.get("Type", "").endswith("/font")
            ):
                rel_target[rel.get("Id", "")] = rel.get("Target", "")

        fonts: list[EmbeddedFont] = []
        seen: set[tuple[str, str]] = set()
        for font_el in (
            f for f in ET.fromstring(archive.read("word/fontTable.xml")) if f.tag == f"{_W_NS}font"
        ):
            typeface = font_el.get(f"{_W_NS}name") or ""
            for embed_el in font_el:
                style = _STYLE_TAGS.get(embed_el.tag.split("}")[-1])
                if style is None:
                    continue
                r_id = embed_el.get(f"{_R_NS}id")
                key = embed_el.get(f"{_W_NS}fontKey")
                target = rel_target.get(r_id or "", "")
                part_name = "word/" + target.lstrip("/")
                if not target or part_name not in names:
                    logger.warning(
                        "Embedded font %s %s part %r missing", typeface, style, part_name
                    )
                    continue
                if (typeface, style) in seen:
                    continue
                seen.add((typeface, style))
                fonts.append(
                    EmbeddedFont(
                        typeface=typeface,
                        style=style,
                        data=_deobfuscate_odttf(archive.read(part_name), key),
                    )
                )
        return fonts


def embedded_pitch_em(fonts: list[EmbeddedFont]) -> dict[str, float]:
    """Per-typeface line pitch (em) from the embedded faces.

    The regular face wins when present; any face's metrics still beat a
    CoreText guess for a family that lives nowhere on disk."""
    from docbuilder.text_metrics import font_pitch_em, hhea_pitch_em

    pitches: dict[str, float] = {}
    for font in fonts:
        if font.typeface in pitches:
            continue
        try:
            pitch = hhea_pitch_em(font.data)
        except Exception:  # noqa: BLE001 — embedded blobs are advisory too
            logger.warning("Embedded font %s: unreadable metric tables", font.typeface)
            continue
        pitches[font.typeface] = pitch
    # Keep the CoreText pair for faces that yield nothing (consistent
    # farther-nested fallback logic lives in font_pitch_em).
    for font in fonts:
        pitches.setdefault(font.typeface, font_pitch_em(font.typeface))
    return pitches


def embedded_advance_em(fonts: list[EmbeddedFont]) -> dict[str, float]:
    """Per-typeface mean character advance (em) measured on the embedded
    faces themselves — a name lookup would substitute a system font and
    measure the wrong widths (uninstalled families, the very reason these
    fonts are embedded)."""
    from docbuilder.text_metrics import core_text_advance_from_data

    advances: dict[str, float] = {}
    for font in fonts:
        if font.typeface in advances:
            continue
        try:
            advances[font.typeface] = core_text_advance_from_data(font.data)
        except Exception:  # noqa: BLE001 — embedded measures are advisory
            logger.warning("Embedded font %s: advance measurement failed", font.typeface)
    return advances


def embed_fonts_in_presentation(prs: Presentation, fonts: list[EmbeddedFont]) -> None:
    """Embed decoded font faces into a .pptx package.

    Adds each face as a plain ``ppt/fonts/*.fntdata`` part (the format
    PowerPoint writes) related from the presentation part, records it in
    ``p:embeddedFontLst`` and switches ``p:presentation/@embedTrueTypeFonts``.
    Idempotent: faces (typeface+style) an earlier matter document already
    embedded are skipped, so one deck carries each face exactly once.
    """
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    from pptx.oxml.ns import qn
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls

    if not fonts:
        return
    pres_el = prs.part._element
    pres_el.set("embedTrueTypeFonts", "1")

    font_list = pres_el.find(qn("p:embeddedFontLst"))
    if font_list is None:
        font_list = parse_xml(f"<p:embeddedFontLst {nsdecls('p', 'r')}/>")
        notes_sz = pres_el.find(qn("p:notesSz"))
        if notes_sz is not None:
            notes_sz.addnext(font_list)
        else:
            pres_el.append(font_list)

    def entry_for(typeface: str) -> Any | None:
        for entry in font_list.findall(qn("p:embeddedFont")):
            named = entry.find(qn("p:font"))
            if named is not None and named.get("typeface") == typeface:
                return entry
        return None

    added: list[str] = []
    for font in fonts:
        entry = entry_for(font.typeface)
        slot_tag = _PPTX_STYLE_TAGS.get(font.style)  # None → the regular slot
        slot_el = qn("p:regular") if slot_tag is None else qn(f"p:{slot_tag}")
        if entry is not None and entry.find(slot_el) is not None:
            continue  # this exact face is already embedded
        part = Part(
            PackURI(f"/ppt/fonts/font{len(prs.part.rels) + 1}.fntdata"),
            "application/x-fontdata",
            prs.part.package,
            blob=font.data,
        )
        r_id = prs.part.relate_to(part, RT.FONT)
        if entry is None:
            slot = f'<p:regular r:id="{r_id}"/>'
            font_list.append(
                parse_xml(
                    f"<p:embeddedFont {nsdecls('p', 'r')}>"
                    f'<p:font typeface="{font.typeface}"/>{slot}</p:embeddedFont>'
                )
            )
        else:
            entry.append(
                parse_xml(f'<p:{slot_tag or "regular"} {nsdecls("p", "r")} r:id="{r_id}"/>')
            )
        added.append(f"{font.typeface}/{font.style}")
    if added:
        logger.info("Embedded %d font face(s) into the deck (%s)", len(added), ", ".join(added))
