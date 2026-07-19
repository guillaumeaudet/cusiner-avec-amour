"""Extract inline images from a python-docx Document via OOXML walk."""

import hashlib
import logging
from pathlib import Path
from typing import Any

from docx.oxml.ns import qn

from docbuilder.ir.models import Image

logger = logging.getLogger("docbuilder")


def _first_extent(drawing: Any) -> tuple[int | None, int | None]:
    """Return (cx, cy) EMU dimensions from the drawing element if present."""
    extent = drawing.find(qn("wp:extent"))
    if extent is None:
        # Fallback to inline/anchor extent if available.
        inline = drawing.find(qn("wp:inline"))
        if inline is not None:
            extent = inline.find(qn("wp:extent"))
        if extent is None:
            anchor = drawing.find(qn("wp:anchor"))
            if anchor is not None:
                extent = anchor.find(qn("wp:extent"))
    if extent is None:
        return None, None
    cx = extent.get("cx")
    cy = extent.get("cy")
    return int(cx) if cx else None, int(cy) if cy else None


def _alt_text(drawing: Any) -> str:
    """Read the non-visual description attribute from wp:docPr if present."""
    doc_pr = drawing.find(qn("wp:docPr"))
    if doc_pr is None:
        return ""
    descr = doc_pr.get("descr")
    return descr if descr else ""


def extract_images(doc: Any, images_dir: Path) -> list[Image]:
    """Extract all body-level images from ``doc`` into ``images_dir``.

    Images are deduplicated by SHA-256; multiple references to the same image
    bytes receive separate ``Image`` records pointing at the same file on disk.
    Only body-level drawings are captured; header/footer images are deferred.
    """
    images_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, Path] = {}
    images: list[Image] = []

    for drawing in doc.element.body.iter(qn("w:drawing")):
        for blip in drawing.iter(qn("a:blip")):
            rId = blip.get(qn("r:embed"))
            if rId is None:
                continue
            try:
                image_part = doc.part.related_parts[rId]
            except KeyError:
                logger.warning("Missing image part for rId %s", rId)
                continue

            blob = image_part.blob
            h = hashlib.sha256(blob).hexdigest()
            ext = image_part.partname.ext
            if ext:
                local_path = images_dir / f"{h}.{ext}"
            else:
                local_path = images_dir / f"{h}"

            if h not in seen:
                local_path.write_bytes(blob)
                seen[h] = local_path

            width_emu, height_emu = _first_extent(drawing)
            images.append(
                Image(
                    local_path=seen[h],
                    sha256=h,
                    width_emu=width_emu,
                    height_emu=height_emu,
                    content_type=getattr(image_part, "content_type", None),
                    alt_text=_alt_text(drawing),
                )
            )

    return images
