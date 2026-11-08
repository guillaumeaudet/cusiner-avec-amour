"""Unit tests for the offline image-enhancement planning logic."""

import struct
from pathlib import Path

import pytest

from docbuilder.config import EnhanceConfig
from docbuilder.enhance import required_upscale_factor
from docbuilder.ir.models import Image


def minimal_png(width: int, height: int) -> bytes:
    """Bytes carrying a valid PNG header (parsers only read the IHDR dims)."""
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_len = struct.pack(">I", 13)
    ihdr_type = b"IHDR"
    body = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return sig + ihdr_len + ihdr_type + body + b"\x00\x00\x00\x00"


def png_image(tmp_path: Path, px: tuple[int, int]) -> Image:
    path = tmp_path / "test.png"
    path.write_bytes(minimal_png(*px))
    return Image(local_path=path, sha256="abc", width_emu=None, height_emu=None)


@pytest.mark.parametrize(
    "px,placed,expected",
    [
        # 72-dpi web grab in a 3.0 x 2.25 in slot: needs ~3.9x (sips tops up after 4x).
        ((230, 173), (3.0, 2.25), 300 * 3.0 / 230),
        # Borderline placement (295 dpi effective) needs only a 1.016x.
        ((768, 1024), (2.6, 2.54), 300 * 2.6 / 768),
    ],
)
def test_required_factor_below_threshold(
    tmp_path: Path, px: tuple[int, int], placed: tuple[float, float], expected: float
):
    image = png_image(tmp_path, px)
    image.width_emu = int(placed[0] * 914400)
    image.height_emu = int(placed[1] * 914400)
    factor = required_upscale_factor(image, min_dpi=300)
    assert factor == pytest.approx(expected, abs=0.01)


def test_factor_none_when_already_at_threshold(tmp_path: Path):
    # 1800x2400 at 2.0 x 2.3854 in is 900+ dpi effective: no enhancement.
    image = png_image(tmp_path, (1800, 2400))
    image.width_emu = int(2.0 * 914400)
    image.height_emu = int(2.3854 * 914400)
    assert required_upscale_factor(image, min_dpi=300) is None


def test_factor_uses_worst_axis(tmp_path: Path):
    # Portrait pixels in a wide slot: the X axis drives the factor.
    image = png_image(tmp_path, (90, 160))
    image.width_emu = int(3.0 * 914400)
    image.height_emu = int(1.0 * 914400)
    factor = required_upscale_factor(image, min_dpi=300)
    assert factor == pytest.approx(300 * 3.0 / 90, abs=0.01)


def test_missing_extent_or_missing_file_short_circuits(tmp_path: Path):
    # No extent -> cannot judge placement -> no plan.
    image = png_image(tmp_path, (450, 600))
    assert required_upscale_factor(image, min_dpi=300) is None
    # Extent present but file deleted -> no plan.
    image.width_emu = int(2.0 * 914400)
    image.height_emu = int(2.0 * 914400)
    image.local_path = tmp_path / "deleted.png"
    assert required_upscale_factor(image, min_dpi=300) is None


def test_enhance_config_defaults_disabled():
    config = EnhanceConfig()
    assert config.enabled is False
    assert config.min_dpi == 300
    assert config.binary is None
    assert config.models_dir is None
