"""Offline image enhancement: upscale sub-threshold images with Real-ESRGAN.

Opt-in via ``[enhance] enabled = true`` in ``docbuilder.toml``. Images whose
effective print dpi (native pixels ÷ the size their Word extent places them
at) fall below ``min_dpi`` are upscaled by the Real-ESRGAN ncnn-vulkan binary
(models fetched once by ``make models`` into ``.cache/realesrgan/``), then
topped up to the exact pixel target with ``sips`` when the fixed 4× model
scale lands just short of the threshold.

Project rules honored here:
- The build itself makes zero network calls; the only download is the
  explicit one-time ``make models`` bootstrap.
- Source image bytes are never re-encoded in place — enhanced outputs are
  new files named ``{sha256}.4x.{ext}`` in the build's images dir, cached
  across builds in ``.cache/enhanced/`` keyed by the source SHA-256, so
  builds stay deterministic and deduped enhancement never runs twice.
- A failed enhancement keeps the original image and logs a warning; the
  post-build dpi check (``make check-images``) remains the gate.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from docbuilder.image_dims import image_pixel_size
from docbuilder.ir.models import Image, Recipe

logger = logging.getLogger("docbuilder")

EMU_PER_INCH = 914_400

# The shipped macOS build bundles the photo model realesrgan-x4plus with a
# fixed 4x scale; realesr-animevideov3 variants offer 2x/3x but are tuned
# for animation, not food photography. 4x + sips top-up covers every need.
SR_MODEL = "realesrgan-x4plus"
SR_SCALE = 4
_ENH_SUFFIX = ".4x"

_CACHE_DIR = Path(".cache/enhanced")


class EnhanceError(Exception):
    """Raised when enhancement was requested but cannot proceed."""


def _required_factor(
    px: tuple[int, int], width_emu: int, height_emu: int, min_dpi: float
) -> float | None:
    """Pure plan: factor needed for ``px`` at the given extent to reach min_dpi."""
    if not px[0] or not px[1] or not width_emu or not height_emu:
        return None
    w_in = width_emu / EMU_PER_INCH
    h_in = height_emu / EMU_PER_INCH
    factor = max(min_dpi * w_in / px[0], min_dpi * h_in / px[1])
    # Skip when already at threshold (within rounding); anything above 1
    # is worth the GPU pass — landing at 295 instead of 300 fails the gate.
    return factor if factor > 1.001 else None


def required_upscale_factor(image: Image, min_dpi: float) -> float | None:
    """Factor by which an image must grow to print at ``min_dpi`` effective.

    Uses the documented Word extent (``width_emu``/``height_emu``) as the
    placed size. Returns None when the image already meets the threshold,
    when its size is unknown, or when the file/format cannot be measured.
    Vector formats (EMF/WMF) return None and are never "enhanced".
    """
    if image.width_emu is None or image.height_emu is None:
        return None
    path = image.local_path
    if not path.is_file():
        # Front/end-matter images carry package-relative part paths, not
        # staging paths (they are rendered from blob bytes); skip them.
        return None
    px = image_pixel_size(path.name, path.read_bytes())
    if px is None:
        return None
    return _required_factor(px, image.width_emu, image.height_emu, min_dpi)


def find_binary(explicit: Path | None) -> Path:
    """Locate the realesrgan-ncnn-vulkan binary: config, PATH, or make-models."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)
    which = shutil.which("realesrgan-ncnn-vulkan")
    if which:
        candidates.append(Path(which))
    candidates += sorted(Path(".cache/realesrgan/app").glob("realesrgan-ncnn-vulkan"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise EnhanceError(
        "Real-ESRGAN binary not found — run `make models` to fetch it "
        "(one-time download to .cache/realesrgan/), or set [enhance].binary "
        "in docbuilder.toml to an existing binary."
    )


def find_models_dir(explicit: Path | None, binary: Path) -> Path:
    """Locate the model folder shipped next to the binary."""
    if explicit is not None:
        if not (explicit / f"{SR_MODEL}.param").is_file():
            raise EnhanceError(f"Model {SR_MODEL} not found in [enhance].models_dir {explicit}")
        return explicit
    models = binary.parent / "models"
    if not (models / f"{SR_MODEL}.param").is_file():
        raise EnhanceError(
            f"Model {SR_MODEL}.param not found next to {binary} — run `make models`."
        )
    return models


def _run_sr(binary: Path, models_dir: Path, src: Path, dst: Path, fmt: str) -> bool:
    """Run the Real-ESRGAN binary once; True on success."""
    cmd = [
        str(binary),
        "-i",
        str(src),
        "-o",
        str(dst),
        "-n",
        SR_MODEL,
        "-s",
        str(SR_SCALE),
        "-m",
        str(models_dir),
        "-f",
        fmt,
        "-j",
        "1:4:4",
    ]
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
    except subprocess.CalledProcessError as exc:
        logger.warning(
            "[enhance] realesrgan failed on %s:\n%s", src.name, (exc.stderr or "").strip()
        )
        return False
    except subprocess.TimeoutExpired:
        logger.warning("[enhance] realesrgan timed out on %s", src.name)
        return False
    if not dst.is_file() or dst.stat().st_size == 0:
        logger.warning("[enhance] no output produced for %s", src.name)
        return False
    logger.debug("[enhance] realesrgan ok: %s", result.stdout.strip()[-80:])
    return True


def _pixel_dims(path: Path) -> tuple[int, int] | None:
    return image_pixel_size(path.name, path.read_bytes())


def _top_up(path: Path, fmt: str, target_w: int, target_h: int) -> bool:
    """Resample to the exact pixel target with macOS sips (Lanczos-family).

    Only called on the SR output when the fixed 4x model scale lands a few
    percent short of the threshold — the SR pass restores the detail, this
    adds the final stretch.
    """
    sips = shutil.which("sips")
    if sips is None:
        logger.warning("[enhance] sips unavailable — cannot top up")
        return False
    result = subprocess.run(
        [sips, "-z", str(target_h), str(target_w), str(path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logger.warning("[enhance] sips failed on %s: %s", path.name, result.stderr.strip())
        return False
    return True


def _produce_cached(src: Path, sha: str, fmt: str, binary: Path, models_dir: Path) -> Path | None:
    """Upscale ``src`` with the fixed-4x SR model into the persistent cache.

    The full 4x output is the deliverable (higher dpi is fine; file size is
    not a concern). Cache is target-free — keyed by source hash only.
    """
    cached = _CACHE_DIR / f"{sha}.{SR_SCALE}x.{fmt}"
    if cached.is_file():
        return cached

    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if not _run_sr(binary, models_dir, src, cached, fmt):
        return None
    if _pixel_dims(cached) is None:
        logger.warning("[enhance] unreadable SR output — keeping original")
        return None
    return cached


def _stretch_under_target(path: Path, target_w: int, target_h: int) -> bool:
    """Resample to the exact pixel target when even 4x fell short of 300 dpi.

    Rare (needs factor > 4). The SR pass already restored the detail; sips
    adds the final stretch. Returns False when sips is unavailable — the 4x
    output is then kept as-is.
    """
    sips = shutil.which("sips")
    if sips is None:
        logger.warning("[enhance] sips unavailable — %.0fx output kept below threshold", SR_SCALE)
        return False
    result = subprocess.run(
        [sips, "-z", str(target_h), str(target_w), str(path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logger.warning("[enhance] sips failed on %s: %s", path.name, result.stderr.strip())
        return False
    return True


def enhance_image(
    src: Path,
    images_dir: Path,
    sha: str,
    factor: float,
    binary: Path,
    models_dir: Path,
) -> Path | None:
    """Enhance one unique source image; return the new path or None on failure.

    Output lives in ``images_dir`` with a flat ``{sha}.4x.{ext}`` name (renders
    reference images by name beneath images/), backed by the persistent cache.
    When even the 4x model output still lands below the requested dpi
    (factor > 4), the staging copy is stretched to the exact target with sips.
    """
    ext = src.suffix.lower()
    fmt = "jpg" if ext in (".jpg", ".jpeg") else "png"
    cached = _produce_cached(src, sha, fmt, binary, models_dir)
    if cached is None:
        return None

    out_path = images_dir / cached.name
    shutil.copyfile(cached, out_path)

    src_px = _pixel_dims(src)
    out_px = _pixel_dims(out_path)
    if src_px is not None and out_px is not None and factor > SR_SCALE:
        # 4x was not enough for the threshold: stretch the staging copy.
        target_w = math.ceil(src_px[0] * factor)
        target_h = math.ceil(src_px[1] * factor)
        _stretch_under_target(out_path, target_w, target_h)

    out_px = _pixel_dims(out_path)
    logger.info(
        "[enhance] %s %sx%s -> %s %sx%s (%.1fx needed)",
        src.name,
        src_px[0] if src_px else "?",
        src_px[1] if src_px else "?",
        out_path.name,
        out_px[0] if out_px else "?",
        out_px[1] if out_px else "?",
        factor,
    )
    return out_path


def enhance_blob(image: Image, blob: bytes, min_dpi: int) -> bytes | None:
    """Enhance a matter-page floating image that renders from raw bytes.

    Front/end-matter floating pictures are embedded into the slide via
    ``BytesIO`` straight from the .docx part blob — there is no staging path.
    Returns enhanced bytes, or None when the image is already at threshold,
    unmeasurable, or the SR pass failed (caller falls back to the original).
    """
    content_type = (image.content_type or "").lower()
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif"}.get(content_type)
    ext = ext or Path(str(image.local_path)).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png"):
        return None
    px = image_pixel_size(f"blob{ext}", blob)
    if px is None or image.width_emu is None or image.height_emu is None:
        return None
    factor = _required_factor(px, image.width_emu, image.height_emu, min_dpi)
    if factor is None:
        return None

    binary = find_binary(None)
    models_dir = find_models_dir(None, binary)
    fmt = "jpg" if ext in (".jpg", ".jpeg") else "png"
    with tempfile.TemporaryDirectory(prefix="docbuilder-enhance-") as tmpdir:
        src = Path(tmpdir) / f"src{ext}"
        src.write_bytes(blob)
        cached = _produce_cached(src, image.sha256, fmt, binary, models_dir)
        if cached is None:
            return None
        out_path = cached
        if factor > SR_SCALE:
            # 4x was not enough for the threshold: stretch a copy locally.
            out_path = cached.with_name(f"stretch.{cached.name}")
            out_path.write_bytes(cached.read_bytes())
            target_w = math.ceil(px[0] * factor)
            target_h = math.ceil(px[1] * factor)
            _stretch_under_target(out_path, target_w, target_h)
        out_px = _pixel_dims(out_path)
        logger.info(
            "[enhance] floating image %s %dx%d -> %dx%d (%.1fx needed)",
            image.sha256[:12],
            px[0],
            px[1],
            out_px[0] if out_px else 0,
            out_px[1] if out_px else 0,
            factor,
        )
        data = out_path.read_bytes()
        out_path.unlink(missing_ok=True)
        return data


def apply_enhancements(recipes: list[Recipe], config) -> dict[str, Path]:
    """Enhance every recipe image below ``min_dpi`` and repoint the IR.

    Deduplicates by SHA-256 (one enhancement serves every placement of the
    same bytes), then rewrites ``Recipe.images`` and ``Block.image`` records
    to ``local_path`` the enhanced file. Returns the {sha: new path} map.
    """
    if not config.enhance.enabled:
        return {}

    min_dpi = config.enhance.min_dpi
    binary = find_binary(config.enhance.binary)
    models_dir = find_models_dir(config.enhance.models_dir, binary)
    images_dir = next((img.local_path.parent for recipe in recipes for img in recipe.images), None)
    if images_dir is None:
        return {}
    images_dir.mkdir(parents=True, exist_ok=True)

    # Unique images by sha (dedup across recipes and repeated references).
    uniq: dict[str, Image] = {}
    for recipe in recipes:
        seen: set[str] = set()
        for image in image_records(recipe):
            if image.sha256 in seen:
                continue
            seen.add(image.sha256)
            if image.sha256 not in uniq:
                uniq[image.sha256] = image

    plan: dict[str, float] = {}
    for sha, image in uniq.items():
        factor = required_upscale_factor(image, min_dpi)
        if factor is not None:
            plan[sha] = factor

    enhanced: dict[str, Path] = {}
    for sha, factor in plan.items():
        src = uniq[sha].local_path
        out = enhance_image(src, images_dir, sha, factor, binary, models_dir)
        if out is not None and out.is_file():
            enhanced[sha] = out
        else:
            logger.warning("[enhance] could not improve %s — original kept", src.name)

    if not enhanced:
        return {}

    fmt_type = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
    for recipe in recipes:
        for image in image_records(recipe):
            new_path = enhanced.get(image.sha256)
            if new_path is None:
                continue
            image.local_path = new_path
            image.content_type = fmt_type.get(new_path.suffix.lower().lstrip("."), "image/jpeg")

    logger.info("[enhance] enhanced %d unique image(s) below %d dpi", len(enhanced), min_dpi)
    return enhanced


def image_records(recipe: Recipe):
    """Yield every Image record of a recipe (header blocks + images list)."""
    yield from recipe.images
    for block in recipe.blocks:
        if block.image is not None:
            yield block.image
