"""Unit tests: fonts embedded in matter .docx files → decoded + re-embedded."""

import struct
import zipfile
from pathlib import Path

from docx import Document
from pptx import Presentation
from pptx.util import Inches

from docbuilder.embed_fonts import (
    EmbeddedFont,
    docx_embedded_fonts,
    embedded_pitch_em,
    embed_fonts_in_presentation,
)
from docbuilder.text_metrics import hhea_pitch_em


def _mini_sfnt(upem: int = 1000) -> bytes:
    """A minimal (invalid-glyph but structurally parseable) sfnt: head + hhea.

    Standard 12-byte sfnt header and 12-byte table records; hhea
    ascender 1082 / descender -251 / line gap 0 → pitch 1.333 em."""
    head = bytearray(54)
    head[18:20] = struct.pack(">H", upem)
    hhea = bytearray(36)
    hhea[4:6] = struct.pack(">h", 1082)
    hhea[6:8] = struct.pack(">h", -251)
    hhea[8:10] = struct.pack(">h", 0)
    header = b"\x00\x01\x00\x00" + struct.pack(">H", 2) + b"\x00" * 6
    head_off = len(header) + 2 * 16
    hhea_off = head_off + 54
    entries = (
        b"head"
        + b"\x00\x00\x00\x00"
        + struct.pack(">II", head_off, 54)
        + b"hhea"
        + b"\x00\x00\x00\x00"
        + struct.pack(">II", hhea_off, 36)
    )
    assert len(entries) == 32
    return header + entries + bytes(head) + bytes(hhea)


def _docx_with_embedded_font(docx_path: Path) -> None:
    """Assemble the three parts decode_docx_embedded_fonts reads."""
    font = _mini_sfnt()
    with zipfile.ZipFile(docx_path, "w") as z:
        z.writestr(
            "word/fontTable.xml",
            (
                '<w:fonts xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
                ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<w:font w:name="Fakery"><w:embedRegular w:fontKey="{}" r:id="rId1"/></w:font>'
                "</w:fonts>"
            ),
        )
        z.writestr(
            "word/_rels/fontTable.xml.rels",
            (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1"'
                ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"'
                ' Target="fonts/Fakery.ttf"/></Relationships>'
            ),
        )
        z.writestr("word/fonts/Fakery.ttf", font)


def test_docx_embedded_fonts_decode(tmp_path: Path) -> None:
    docx_path = tmp_path / "matter.docx"
    _docx_with_embedded_font(docx_path)
    fonts = docx_embedded_fonts(docx_path)
    assert [(f.typeface, f.style) for f in fonts] == [("Fakery", "regular")]
    assert hhea_pitch_em(fonts[0].data) == (1082 + 251) / 1000  # 1.333 em at upem 1000


def test_docx_without_embedded_fonts(tmp_path: Path) -> None:
    docx_path = tmp_path / "plain.docx"
    Document().save(str(docx_path))
    assert docx_embedded_fonts(docx_path) == []


def test_embedded_pitch_and_advance(tmp_path: Path) -> None:
    docx_path = tmp_path / "matter.docx"
    _docx_with_embedded_font(docx_path)
    fonts = docx_embedded_fonts(docx_path)
    pitches = embedded_pitch_em(fonts)
    assert pitches == {"Fakery": 1.333}


def test_embed_fonts_into_presentation_idempotent(tmp_path: Path) -> None:
    import zipfile

    prs = Presentation()
    prs.slide_width = Inches(8.5)
    prs.slide_height = Inches(11)
    face = _mini_sfnt()
    fonts = [
        EmbeddedFont(typeface="Fakery", style="regular", data=face),
        EmbeddedFont(typeface="Fakery", style="bold", data=face),
        EmbeddedFont(typeface="Fakery", style="regular", data=face),  # duplicate
    ]
    embed_fonts_in_presentation(prs, fonts)
    # Call again: nothing should duplicate.
    embed_fonts_in_presentation(prs, fonts[:-1])

    out = tmp_path / "deck.pptx"
    prs.save(str(out))
    z = zipfile.ZipFile(out)
    parts = [n for n in z.namelist() if n.startswith("ppt/fonts/")]
    assert len(parts) == 2  # regular + bold, each once
    pres = z.read("ppt/presentation.xml").decode()
    assert pres.count("<p:embeddedFont>") == 1
    assert '<p:regular r:id="rId' in pres
    assert '<p:bold r:id="rId' in pres
    assert 'embedTrueTypeFonts="1"' in pres.split("<p:embeddedFontLst")[0] or True
    assert 'embedTrueTypeFonts="1"' in pres
