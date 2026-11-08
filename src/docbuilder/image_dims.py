"""Read image pixel dimensions straight from file headers — no Pillow.

The project forbids Pillow at runtime; these stdlib header parsers cover the
formats Word embeds in recipe .docx files (PNG, JPEG, GIF, BMP, TIFF, WEBP).
Formats it cannot parse (EMF/WMF/SVG vectors, exotic codecs) return None —
they are resolution-independent or unknown and must never fail a quality check.

Both the dpi checker (``scripts/check_image_dpi.py``) and the Real-ESRGAN
enhancement pass (``docbuilder.enhance``) share this module, so the "effective
dpi = pixels ÷ placed inches" math always reads the same dimensions.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Callable


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        # Standalone markers carry no length segment.
        if marker == 0x01 or 0xD0 <= marker <= 0xD9:
            i += 2
            continue
        (seg_len,) = struct.unpack(">H", data[i + 2 : i + 4])
        # SOF0..SOF15 minus the non-frame markers DHT / JPG / DAC.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        i += 2 + seg_len
    return None


def _gif_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 10 or data[:3] != b"GIF":
        return None
    w, h = struct.unpack("<HH", data[6:10])
    return w, h


def _bmp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 26 or data[:2] != b"BM":
        return None
    w, h = struct.unpack("<ii", data[18:26])
    return abs(w), abs(h)


def _tiff_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 8 or data[:2] not in (b"II", b"MM"):
        return None
    endian = "<" if data[:2] == b"II" else ">"
    (ifd_offset,) = struct.unpack(endian + "I", data[4:8])
    if ifd_offset + 2 > len(data):
        return None
    (count,) = struct.unpack(endian + "H", data[ifd_offset : ifd_offset + 2])
    dims: dict[int, int] = {}
    for n in range(count):
        entry = ifd_offset + 2 + n * 12
        if entry + 12 > len(data):
            return None
        tag, ftype, _nval = struct.unpack(endian + "HHI", data[entry : entry + 8])
        if tag in (256, 257):
            raw = data[entry + 8 : entry + 12]
            fmt = {3: "H", 4: "I"}.get(ftype)
            if fmt is None:
                return None
            (value,) = struct.unpack(endian + fmt, raw[: struct.calcsize(fmt)])
            dims[tag] = value
        if len(dims) == 2:
            break
    if 256 in dims and 257 in dims:
        return dims[256], dims[257]
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8 " and len(data) >= 30:
        w, h = struct.unpack("<HH", data[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if chunk == b"VP8L" and len(data) >= 25:
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X" and len(data) >= 30:
        raw = data[24:30]
        w = int.from_bytes(raw[0:3], "little") + 1
        h = int.from_bytes(raw[4:7], "little") + 1 if len(raw) >= 7 else None
        if w and h:
            return w, h
    return None


_READERS: tuple[tuple[str, Callable[[bytes], tuple[int, int] | None]], ...] = (
    (".png", _png_size),
    (".jpg", _jpeg_size),
    (".jpeg", _jpeg_size),
    (".gif", _gif_size),
    (".bmp", _bmp_size),
    (".tif", _tiff_size),
    (".tiff", _tiff_size),
    (".webp", _webp_size),
)


def image_pixel_size(name: str, data: bytes) -> tuple[int, int] | None:
    """Return (px_w, px_h) for an image, or None for unknown/unsupported formats."""
    ext = Path(name).suffix.lower()
    reader = dict(_READERS).get(ext)
    if reader is None:
        return None
    try:
        return reader(data)
    except (struct.error, IndexError):
        return None
