"""Real font line-pitch metrics for the INDEX-mode TOC layout budget.

Word sizes each rendered line with the tallest run's font: its
ascent+descent ("single spacing" pitch) times the paragraph's own line
rule. The TOC planner must use the same numbers, so the deck breaks pages
where the source document does. On macOS the pitch comes from CoreText (OS
shipped, no downloads); elsewhere — and for any font CoreText cannot
measure — a flat fallback stands in. Results are advisory: a factor rare
fonts off is worth 1% of budget per line, which stays within a line's
height over a normal page.

:func:`font_pitch_em` adds the Office line-height basis on top: Office's
layout engine sizes a single-spaced line as the font's ``usWinAscent +
usWinDescent`` plus the hhea line gap — which is why Word lines commonly
measure ~1.15–1.4 em where the typo metrics CoreText reports (fonts
flagged USE_TYPO_METRICS come across as ≈1.0 em) would under-flow them.
For that one number the fonts are read straight off disk (standard macOS
font directories); when the file cannot be resolved, the CoreText pair
stands in.
"""

from __future__ import annotations

import ctypes
import struct
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

# Typical TrueType ascent+descent (~1.11-1.20 em across common faces); used
# when the platform cannot measure and for fonts it cannot resolve.
_FALLBACK_PAIR = (0.9, 0.25)
FALLBACK_PITCH_EM = sum(_FALLBACK_PAIR)

# macOS directories Office resolves installed fonts from; the font file is
# the only practical source of the Office line-height metrics (US/2 win
# ascent/descent + hhea line gap).
_FONT_DIRS = (
    Path.home() / "Library" / "Fonts",
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
)


@lru_cache(maxsize=None)
def font_ascent_descent_em(name: str | None) -> tuple[float, float]:
    """Ascent and descent of font ``name`` as em fractions — the two numbers
    Word adds up per line (Word takes max ascent + max descent across a
    line's runs, not the larger run's pair). ``None``/unknown names return
    the fallback pair. Cached: one CoreText round-trip per distinct family."""
    if not name or sys.platform != "darwin":
        return _FALLBACK_PAIR
    try:
        return _core_text_ascent_descent(name)
    except Exception:  # noqa: BLE001 — metrics are advisory; measure → fallback
        return _FALLBACK_PAIR


def font_pitch_em(name: str | None) -> float:
    """Sum of the ascent+descent pair, i.e. the font's single-line pitch."""
    asc, des = font_ascent_descent_em(name)
    return asc + des


def _office_pitch_em(name: str | None) -> float | None:
    """Office's single-spaced line box for ``name``, as em fractions.

    Reads the installed font file from the standard macOS font directories:
    pitch = hhea ascender + |descender| + line gap over units-per-em — the
    numbers Office's layout engine adds up for a single-spaced line (the
    classic "Arial single spacing" reads 1.15 em). The file name match is
    exact so style variants ("Arial Black") don't answer for the plain
    family. ``None`` when the file cannot be found or parsed; callers fall
    back to the CoreText ascent+descent pair.
    """
    if not name or sys.platform != "darwin":
        return None
    want = name.casefold().replace(" ", "")
    if not want:
        return None
    for fonts_dir in _FONT_DIRS:
        if not fonts_dir.is_dir():
            continue
        for path in sorted(fonts_dir.iterdir()):
            if path.suffix.lower() not in (".ttf", ".otf"):
                continue
            stem = path.stem.casefold().replace(" ", "").split("-")[0]
            if stem != want:
                continue
            try:
                return _pitch_from_font_file(path)
            except Exception:  # noqa: BLE001 — advisory metrics: parse → fallback
                continue
    return None


def _pitch_from_font_bytes(data: bytes) -> float:
    """Line pitch from one sfnt font's bytes, in em fractions.

    Uses the ``hhea`` header (ascender, descender, line gap) over the
    ``head`` units-per-em — the unambiguous mount Office's single-spaced
    line box is built from (Arial reads 1.15 em, the classic Word value).
    Offsets follow the sfnt spec: 12-byte header, then 16-byte table
    records."""
    tables = _sfnt_tables(data)
    hhea_off, _ = tables["hhea"]
    head_off, _ = tables["head"]
    units_per_em = int(struct.unpack(">H", data[head_off + 18 : head_off + 20])[0])
    hhea_asc = int(struct.unpack(">h", data[hhea_off + 4 : hhea_off + 6])[0])
    hhea_desc = int(struct.unpack(">h", data[hhea_off + 6 : hhea_off + 8])[0])
    hhea_gap = int(struct.unpack(">h", data[hhea_off + 8 : hhea_off + 10])[0])
    if units_per_em <= 0:
        raise ValueError("bad units-per-em")
    return (hhea_asc - hhea_desc + max(0, hhea_gap)) / units_per_em


def _pitch_from_font_file(path: Path) -> float:
    """Line pitch from one font file on disk (for installed fonts)."""
    return _pitch_from_font_bytes(path.read_bytes())


_KNOWN_TABLE_TAGS = frozenset(
    {
        "OS/2",
        "cmap",
        "cvt ",
        "fpgm",
        "glyf",
        "head",
        "hhea",
        "hmtx",
        "loca",
        "maxp",
        "name",
        "post",
        "GSUB",
        "GPOS",
        "GDEF",
        "DSIG",
        "gasp",
        "kern",
        "vhea",
        "vmtx",
        "PCLT",
        "LTSH",
        "morx",
        "mort",
        "feat",
        "just",
        "prop",
        "fvar",
        "gvar",
        "CFF ",
        "VORG",
        "bloc",
    }
)


def _sfnt_tables(data: bytes) -> dict[str, tuple[int, int]]:
    """A sfnt font file's table directory as ``{tag: (offset, length)}``.

    Per spec: 12-byte header, then one 16-byte record per table (tag,
    checksum, offset, length); ``numTables`` sits at byte 4."""
    num_tables = struct.unpack(">H", data[4:6])[0]
    tables: dict[str, tuple[int, int]] = {}
    limit = min(num_tables, (len(data) - 12) // 16)
    for i in range(limit):
        rec = data[12 + i * 16 : 12 + i * 16 + 16]
        if len(rec) < 16:
            break
        tag = rec[:4].decode("latin1", "replace")
        tables[tag] = struct.unpack(">II", rec[8:16])
    if "head" not in tables or "hhea" not in tables:
        raise ValueError("missing head/hhea in the table directory")
    return tables


@lru_cache(maxsize=None)
def office_font_pitch_em(name: str | None) -> float:
    """Line pitch em Office's layout engine uses for ``name`` (cached).

    Falls back to the CoreText ascent+descent pair when the font file is
    not found on disk (unknown names keep the flat fallback)."""
    office = _office_pitch_em(name)
    if office is not None:
        return office
    return font_pitch_em(name)


def hhea_pitch_em(font_data: bytes) -> float:
    """Line pitch em read straight from font ``data`` (sfnt bytes) — used
    for fonts embedded in the source documents, which never sit in the
    system font directories."""
    return _pitch_from_font_bytes(font_data)


@lru_cache(maxsize=None)
def average_advance_em(name: str | None) -> float | None:
    """Mean advance width (em fraction) of a representative character run,
    measured with CoreText and cached; ``None`` when unmeasurable.

    Set widths are far from uniform across faces (Playfair Display is
    noticeably wider than Arial, wrapping ~25% fewer characters per line),
    so the text planners that estimate line wraps use the measured mean of
    the same sample they pour rather than a flat per-size constant. The
    sample mixes ordinary lowercase Latin with the accented French letters
    the corpus is full of."""
    if not name or sys.platform != "darwin":
        return None
    try:
        return _core_text_average_advance(name)
    except Exception:  # noqa: BLE001 — metrics are advisory; measure → fallback
        return None


_CORE_TEXT: Any = None

# Representative advance sample: ordinary lowercase Latin plus the accented
# French letters the recipe corpus is full of, and a space.
_ADVANCE_SAMPLE = "acdehilmnorstuvwxzéàèçou"


def _core_text() -> tuple[Any, Any]:
    """The loaded CoreText handle and its CFString factory (cached)."""
    global _CORE_TEXT
    if _CORE_TEXT is None:
        from ctypes import util as ctypes_util

        core_text = ctypes.CDLL(
            ctypes_util.find_library("CoreText")
            or "/System/Library/Frameworks/CoreText.framework/CoreText"
        )
        core_text.CTFontCreateWithName.restype = ctypes.c_void_p
        core_text.CTFontCreateWithName.argtypes = [
            ctypes.c_void_p,
            ctypes.c_double,
            ctypes.c_void_p,
        ]
        for attr in ("CTFontGetAscent", "CTFontGetDescent"):
            getter = getattr(core_text, attr)
            getter.restype = ctypes.c_double
            getter.argtypes = [ctypes.c_void_p]
        cfstring_create = ctypes.CDLL(None).CFStringCreateWithCString
        cfstring_create.restype = ctypes.c_void_p
        cfstring_create.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32]
        _CORE_TEXT = (core_text, cfstring_create)
    return cast("tuple[Any, Any]", _CORE_TEXT)


def _core_text_font_by_name(name: str) -> Any:
    """A 100pt CoreText font handle for ``name`` (CoreText substitutes when
    the family is not installed — callers that need the real face should
    rather build one from its bytes with ``_core_text_font_by_data``)."""
    core_text, cfstring_create = _core_text()
    name_ref = cfstring_create(None, name.encode("utf-8"), 0x08000100)
    return core_text.CTFontCreateWithName(name_ref, 100.0, None)


def _core_text_font_by_data(font_data: bytes) -> Any:
    """A 100pt CoreText font handle for the face in ``font_data`` (sfnt
    bytes) — the only way to measure faces that are not installed as
    files, such as Word's docx-embedded fonts, without a substitution.
    Routes through CoreGraphics (CGDataProvider → CGFont), whose data
    entry points are exported, to CTFontCreateWithGraphicsFont."""
    from ctypes import c_void_p, c_double, c_long, POINTER, c_ubyte
    from ctypes import util as ctypes_util

    core_text, _ = _core_text()
    if not hasattr(core_text, "_provider_ready"):
        core_graphics = ctypes.CDLL(
            ctypes_util.find_library("CoreGraphics")
            or "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        )
        core_graphics.CFDataCreate.restype = c_void_p
        core_graphics.CFDataCreate.argtypes = [c_void_p, POINTER(c_ubyte), c_long]
        core_graphics.CGDataProviderCreateWithCFData.restype = c_void_p
        core_graphics.CGDataProviderCreateWithCFData.argtypes = [c_void_p]
        core_graphics.CGFontCreateWithDataProvider.restype = c_void_p
        core_graphics.CGFontCreateWithDataProvider.argtypes = [c_void_p]
        core_text.CTFontCreateWithGraphicsFont.restype = c_void_p
        core_text.CTFontCreateWithGraphicsFont.argtypes = [c_void_p, c_double, c_void_p, c_void_p]
        core_text._provider_ready = core_graphics  # keep the module alive
    graphics = core_text._provider_ready
    data = graphics.CFDataCreate(None, (c_ubyte * len(font_data))(*font_data), len(font_data))
    provider = graphics.CGDataProviderCreateWithCFData(data)
    cg_font = graphics.CGFontCreateWithDataProvider(provider)
    if not cg_font:
        raise ValueError("unreadable font data")
    return core_text.CTFontCreateWithGraphicsFont(cg_font, 100.0, None, None)


def _core_text_ascent_descent(name: str) -> tuple[float, float]:
    """CTFontGetAscent/CTFontGetDescent at 100pt, divided by 100."""
    font = _core_text_font_by_name(name)
    core_text, _ = _core_text()
    return core_text.CTFontGetAscent(font) / 100.0, core_text.CTFontGetDescent(font) / 100.0


def _average_advance_of(font: Any) -> float:
    """Mean advance (em) of the sample run through a freshly built font.

    CoreText maps the sample to glyphs, then sums the horizontal advances
    (CTFontGetAdvancesForGlyphs), so the mean reflects the font's real set
    widths rather than an assumed average."""
    from ctypes import Structure, c_double

    core_text, _ = _core_text()

    class CGSize(Structure):
        _fields_ = [("width", c_double), ("height", c_double)]

    core_text.CTFontGetGlyphsForCharacters.restype = ctypes.c_bool
    core_text.CTFontGetGlyphsForCharacters.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.c_long,
    ]
    core_text.CTFontGetAdvancesForGlyphs.restype = ctypes.c_double
    core_text.CTFontGetAdvancesForGlyphs.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.POINTER(CGSize),
        ctypes.c_long,
    ]

    count = len(_ADVANCE_SAMPLE)
    chars = _ADVANCE_SAMPLE.encode("utf-16-le")
    unichars = (ctypes.c_ushort * count)(*struct.unpack(f"<{count}H", chars))
    glyphs = (ctypes.c_ushort * count)()
    if not bool(core_text.CTFontGetGlyphsForCharacters(font, unichars, glyphs, count)):
        raise ValueError("cannot map the advance sample to glyphs")
    advances = (CGSize * count)()
    total = float(
        core_text.CTFontGetAdvancesForGlyphs(font, 1, glyphs, advances, count)
    )  # kCTFontOrientationHorizontal = 1
    if total <= 0:
        raise ValueError("no advances for this face")
    return total / count / 100.0


def _core_text_average_advance(name: str) -> float:
    """Mean advance width for the family ``name`` (Substituted if not
    installed — prefer :func:`advance_em_from_data` for embedded faces)."""
    return _average_advance_of(_core_text_font_by_name(name))


def core_text_advance_from_data(font_data: bytes) -> float:
    """Mean advance width (em) of the real face in ``font_data`` (sfnt
    bytes) — no substitution, for fonts that are not installed as files."""
    return _average_advance_of(_core_text_font_by_data(font_data))


def _glyph_advances_pt(font: Any, text: str) -> list[float]:
    """Per-character advance widths (points) of ``text`` in ``font``'s
    100pt scale — the engine's own numbers, kerning aside."""
    from ctypes import Structure, c_double

    core_text, _ = _core_text()

    class CGSize(Structure):
        _fields_ = [("width", c_double), ("height", c_double)]

    core_text.CTFontGetGlyphsForCharacters.restype = ctypes.c_bool
    core_text.CTFontGetGlyphsForCharacters.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.c_long,
    ]
    core_text.CTFontGetAdvancesForGlyphs.restype = ctypes.c_double
    core_text.CTFontGetAdvancesForGlyphs.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.POINTER(ctypes.c_ushort),
        ctypes.POINTER(CGSize),
        ctypes.c_long,
    ]
    units = text.encode("utf-16-le")
    count = len(units) // 2
    if count == 0:
        return []
    unichars = (ctypes.c_ushort * count)(*struct.unpack(f"<{count}H", units))
    glyphs = (ctypes.c_ushort * count)()
    if not bool(core_text.CTFontGetGlyphsForCharacters(font, unichars, glyphs, count)):
        raise ValueError("cannot map text to glyphs")
    advances = (CGSize * count)()
    core_text.CTFontGetAdvancesForGlyphs(font, 1, glyphs, advances, count)
    return [advances[i].width for i in range(count)]


def _wrap_lines(advances_pt: list[float], text: str, limit_pt: float) -> int:
    """Greedy word-wrap line count over per-character advances (points).

    The shared core of :func:`wrapped_line_count_from_data` and
    :func:`wrapped_line_count`: the engine's own advance widths (kerning
    aside), one line break wherever the next word no longer fits."""
    lines, used, last_break = 1, 0.0, -1
    for i, adv in enumerate(advances_pt):
        ch = text[i] if i < len(text) else " "
        width = adv
        if ch in " \t":
            if used > 0:
                last_break = i
            # a space's own width carries to the next word only when it fits
            if used + width <= limit_pt:
                used += width
            continue
        if used + width > limit_pt:
            if last_break >= 0:
                lines += 1
                used = width
                last_break = -1
            else:
                # a single word longer than the line: hard-break on the char
                lines += 1
                used = width
            continue
        used += width
    return lines


def _advances_at_size(advances: list[float], size_pt: float) -> list[float]:
    """Advances measured at 100pt, scaled to ``size_pt`` points."""
    scale = size_pt / 100.0
    return [adv * scale for adv in advances]


def wrapped_line_count_from_data(
    font_data: bytes, text: str, size_pt: float, width_in: float
) -> int:
    """How many lines ``text`` wraps to at ``size_pt`` in a ``width_in``
    column, set in the real face carried in ``font_data``.

    Greedy word wrap over the engine's own per-character advances (the
    same numbers the layout engine wraps with, kerning aside) — the true
    line count for the pour, not an average-width guess."""
    font = _core_text_font_by_data(font_data)
    advances = _glyph_advances_pt(font, text)
    if not advances:
        return 1
    return _wrap_lines(_advances_at_size(advances, size_pt), text, width_in * 72.0)


def _core_text_family_name(font: Any) -> str | None:
    """The family name CoreText resolved ``font`` to — the substitution
    check: a name that is not installed measures as whatever face
    CoreText stood in, whose widths answer for nobody."""
    core_text, _ = _core_text()
    getter = core_text.CTFontCopyFamilyName
    getter.restype = ctypes.c_void_p
    getter.argtypes = [ctypes.c_void_p]
    ref = getter(font)
    if not ref:
        return None
    cf = ctypes.CDLL(None)  # CoreFoundation lives in the main binary
    get_cstring = cf.CFStringGetCString
    get_cstring.restype = ctypes.c_bool
    get_cstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    buf = ctypes.create_string_buffer(256)
    # kCFStringEncodingUTF8 = 0x08000100
    if not get_cstring(ref, buf, 256, 0x08000100):
        return None
    return buf.value.decode("utf-8", "replace")


def wrapped_line_count(name: str | None, text: str, size_pt: float, width_in: float) -> int | None:
    """How many lines ``text`` wraps to at ``size_pt`` in a ``width_in``
    column, set in the installed family ``name`` — the same engine wrap
    :func:`wrapped_line_count_from_data` performs, for faces that live on
    disk instead of inside a .docx.

    ``None`` when the face cannot be measured: non-macOS, no CoreText
    face, or a family CoreText would substitute (an uninstalled name
    must not measure as some other face's widths — callers fall back to
    their average-advance or chars-per-line model). Bold runs measure
    with the regular face — a few percent narrow, which a wrapped line
    absorbs everywhere short of the exact edge.
    """
    if not name or sys.platform != "darwin":
        return None
    try:
        font = _core_text_font_by_name(name)
        resolved = _core_text_family_name(font)
        if resolved is None or resolved.casefold() != name.casefold():
            return None
        advances = _glyph_advances_pt(font, text)
    except Exception:  # noqa: BLE001 — metrics are advisory; measure → fallback
        return None
    if not advances:
        return 1
    return _wrap_lines(_advances_at_size(advances, size_pt), text, width_in * 72.0)
