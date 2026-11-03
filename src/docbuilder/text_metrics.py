"""Real font line-pitch metrics for the INDEX-mode TOC layout budget.

Word sizes each rendered line with the tallest run's font: its
ascent+descent ("single spacing" pitch) times the paragraph's own line
rule. The TOC planner must use the same numbers, so the deck breaks pages
where the source document does. On macOS the pitch comes from CoreText (OS
shipped, no downloads); elsewhere — and for any font CoreText cannot
measure — a flat fallback stands in. Results are advisory: a factor rare
fonts off is worth 1% of budget per line, which stays within a line's
height over a normal page.
"""

from __future__ import annotations

import ctypes
import sys
from functools import lru_cache
from typing import Any

# Typical TrueType ascent+descent (~1.11-1.20 em across common faces); used
# when the platform cannot measure and for fonts it cannot resolve.
_FALLBACK_PAIR = (0.9, 0.25)
FALLBACK_PITCH_EM = sum(_FALLBACK_PAIR)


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


_FALLBACK_PAIR = (0.9, 0.25)


_CORE_TEXT: Any = None


def _core_text_ascent_descent(name: str) -> tuple[float, float]:
    """CTFontGetAscent/CTFontGetDescent at 100pt, divided by 100."""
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
    core_text, cfstring_create = _CORE_TEXT
    name_ref = cfstring_create(None, name.encode("utf-8"), 0x08000100)
    font = core_text.CTFontCreateWithName(name_ref, 100.0, None)
    return core_text.CTFontGetAscent(font) / 100.0, core_text.CTFontGetDescent(font) / 100.0
