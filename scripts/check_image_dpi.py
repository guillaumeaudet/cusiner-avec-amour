#!/usr/bin/env python3
"""Check that every picture placed in the book PPTX prints at >= 300 dpi.

Scans a .pptx (a zip of OOXML parts), finds every ``pic:pic`` on every slide,
resolves its embedded media part, reads the pixel dimensions directly from the
image header (PNG / JPEG / GIF / BMP / TIFF / WEBP — no Pillow, stdlib only),
and compares them to the size the picture is actually placed at on the slide
(``a:xfrm`` extent) to compute the *effective* dpi:

    effective dpi = visible pixel width / placed width (inches)

The dpi metadata stored inside the image file is ignored: it stops being
meaningful the moment Word or the renderer scales the picture. Crop metadata
(``a:srcRect``) is applied so a cropped placement is judged on the pixels that
are actually visible.

Rules follow the project constraints: no Pillow, no network, local-only. Run
it through uv so the project environment (and ``rich``) is available:

    uv run python scripts/check_image_dpi.py .build/book/book.pptx --min-dpi 300

Exit codes: 0 = every bitmap placement meets the threshold, 1 = at least one
placement is below it, 2 = usage/file error. Placement-less media (images in
the package no slide displays) are listed but never fail the run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.table import Table

from docbuilder.image_dims import image_pixel_size

EMU_PER_INCH = 914_400

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}

console = Console()


# --------------------------------------------------------------------------
# PPTX walk: every picture placement on every slide
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Placement:
    """One ``pic:pic`` drawn on a slide, with its measured properties."""

    slide: str  # e.g. "slide12"
    media_name: str  # e.g. "image7.jpeg"
    media_path: str  # zip part path
    is_vector: bool  # emf/wmf etc: dpi does not apply
    px: tuple[int, int] | None
    frame_in: tuple[float, float] | None  # placed size in inches
    crop_frac: tuple[float, float]  # visible (width, height) fractions
    orphan: bool = False  # media present but never drawn


def _slide_number(name: str) -> int:
    m = re.search(r"(\d+)", name)
    return int(m.group(1)) if m else sys.maxsize


def _rel_target_map(zf: zipfile.ZipFile, part: str) -> dict[str, str]:
    """Map relationship Id -> target path for a part's .rels.
    Relative targets resolve against the part's own folder."""
    rels_part = f"{part.rsplit('/', 1)[0]}/_rels/{part.rsplit('/', 1)[1]}.rels"
    if rels_part not in zf.namelist():
        return {}
    import xml.etree.ElementTree as ET

    root = ET.fromstring(zf.read(rels_part))
    base = part.rsplit("/", 1)[0]
    targets: dict[str, str] = {}
    for rel in root.findall(f"{{{NS['rel']}}}Relationship"):
        target = rel.get("Target", "")
        rid = rel.get("Id")
        if rid is None:
            continue
        if target.startswith("/"):
            targets[rid] = target.lstrip("/")
        else:
            # Normalise ../.. segments against the part directory.
            parts_all = (base + "/" + target).split("/")
            out: list[str] = []
            for seg in parts_all:
                if seg == "..":
                    if out:
                        out.pop()
                elif seg not in ("", "."):
                    out.append(seg)
            targets[rid] = "/".join(out)
    return targets


def collect_placements(pptx_path: Path, pixel_size_reader=image_pixel_size) -> list[Placement]:
    """Walk every slide of ``pptx_path`` and return all picture placements."""
    import xml.etree.ElementTree as ET

    placements: list[Placement] = []
    with zipfile.ZipFile(pptx_path) as zf:
        names = set(zf.namelist())
        slides = sorted(
            (n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=_slide_number,
        )
        referenced: set[str] = set()
        for slide_part in slides:
            rels = _rel_target_map(zf, slide_part)
            slide_root = ET.fromstring(zf.read(slide_part))
            slide_label = Path(slide_part).stem
            # Pictures appear as <p:pic> (PresentationML) on slides, and as
            # <pic:pic> (DrawingML) inside graphicFrame tables/charts.
            pics = list(slide_root.iter(f"{{{NS['p']}}}pic")) + list(
                slide_root.iter(f"{{{NS['pic']}}}pic")
            )
            for pic in pics:
                blip_fill = next(
                    (
                        c
                        for c in pic
                        if c.tag in (f"{{{NS['p']}}}blipFill", f"{{{NS['pic']}}}blipFill")
                    ),
                    None,
                )
                blip = blip_fill.find(f"{{{NS['a']}}}blip")
                rid = blip.get(f"{{{NS['r']}}}embed") if blip is not None else None
                media_path = rels.get(rid or "") if rid else None
                if not media_path or media_path not in names:
                    continue
                referenced.add(media_path)
                media_name = Path(media_path).name

                # Placed size: pic:spPr/a:xfrm/a:ext (spPr is p:spPr on slides).
                frame: tuple[float, float] | None = None
                crop_frac = (1.0, 1.0)
                sp_pr = next(
                    (c for c in pic if c.tag in (f"{{{NS['p']}}}spPr", f"{{{NS['pic']}}}spPr")),
                    None,
                )
                if sp_pr is not None:
                    xfrm = sp_pr.find(f"{{{NS['a']}}}xfrm")
                    ext = xfrm.find(f"{{{NS['a']}}}ext") if xfrm is not None else None
                    if ext is not None:
                        cx = int(ext.get("cx", "0"))
                        cy = int(ext.get("cy", "0"))
                        if cx and cy:
                            frame = (cx / EMU_PER_INCH, cy / EMU_PER_INCH)
                src_rect = blip_fill.find(f"{{{NS['a']}}}srcRect")
                if src_rect is not None:

                    def _side(side: str) -> float:
                        return int(src_rect.get(side) or 0) / 100_000.0  # noqa: B023

                    visible_w = 1.0 - _side("l") - _side("r")
                    visible_h = 1.0 - _side("t") - _side("b")
                    crop_frac = (max(visible_w, 0.01), max(visible_h, 0.01))

                ext_name = Path(media_path).suffix.lower()
                is_vector = ext_name in (".emf", ".wmf", ".svg")
                px: tuple[int, int] | None = None
                if not is_vector:
                    px = pixel_size_reader(media_name, zf.read(media_path))
                else:
                    px = None
                placements.append(
                    Placement(
                        slide=slide_label,
                        media_name=media_name,
                        media_path=media_path,
                        is_vector=is_vector,
                        px=px,
                        frame_in=frame,
                        crop_frac=crop_frac,
                    )
                )
        # Media shipped in the package but never placed on a slide: report
        # them so nothing hides, but they can never fail the dpi run.
        for media_path in sorted(names - referenced):
            if not media_path.startswith("ppt/media/"):
                continue
            media_name = Path(media_path).name
            ext_name = Path(media_path).suffix.lower()
            is_vector = ext_name in (".emf", ".wmf", ".svg")
            px = None if is_vector else pixel_size_reader(media_name, zf.read(media_path))
            placements.append(
                Placement(
                    slide="(unused media)",
                    media_name=media_name,
                    media_path=media_path,
                    is_vector=is_vector,
                    px=px,
                    frame_in=None,
                    crop_frac=(1.0, 1.0),
                    orphan=True,
                )
            )
    return placements


# --------------------------------------------------------------------------
# Evaluation + report
# --------------------------------------------------------------------------


def effective_dpi(placement: Placement) -> tuple[float, float] | None:
    """Effective (dpi_x, dpi_y) of a placement, or None if it cannot be judged."""
    if placement.is_vector or placement.px is None or placement.frame_in is None:
        return None
    px_w, px_h = placement.px
    # Cropped placement: judge the resolution of the pixels actually shown.
    visible_px = (px_w / placement.crop_frac[0], px_h / placement.crop_frac[1])
    w_in, h_in = placement.frame_in
    if w_in <= 0 or h_in <= 0:
        return None
    return visible_px[0] / w_in, visible_px[1] / h_in


def build_report(
    pptx_path: Path, min_dpi: float
) -> tuple[list[Placement], list[Placement], list[Placement]]:
    """Return (failures, undetermined, placements) for the given threshold."""
    placements = collect_placements(pptx_path)
    failures: list[Placement] = []
    undetermined: list[Placement] = []
    for p in placements:
        dpi = effective_dpi(p)
        if p.is_vector or p.px is None or p.frame_in is None:
            undetermined.append(p)
        elif min(dpi) < min_dpi:
            failures.append(p)
    return failures, undetermined, placements


def print_report(
    pptx_path: Path,
    min_dpi: float,
    failures: list[Placement],
    undetermined: list[Placement],
    placements: list[Placement],
) -> None:
    table = Table(title=f"Image dpi check — {pptx_path} (min {min_dpi:.0f} dpi)")
    table.add_column("slide", style="cyan")
    table.add_column("media")
    table.add_column("px")
    table.add_column("placed (in)", justify="right")
    table.add_column("effective dpi", justify="right")
    table.add_column("status")
    for p in sorted(placements, key=lambda x: (_slide_number(x.slide), x.media_path)):
        dpi = effective_dpi(p)
        placed = f"{p.frame_in[0]:.2f} × {p.frame_in[1]:.2f}" if p.frame_in else "—"
        px = f"{p.px[0]} × {p.px[1]}" if p.px else ("vector" if p.is_vector else "n/a")
        if p.is_vector:
            dpi_s, status, style = "—", "vector", "dim"
        elif p.px is None:
            dpi_s, status, style = "?", "unknown format", "yellow"
        elif p.frame_in is None or dpi is None:
            dpi_s, status, style = "?", "no placed size", "yellow"
        elif min(dpi) >= min_dpi:
            dpi_s = f"{dpi[0]:.0f} × {dpi[1]:.0f}"
            status, style = "ok", "green"
        else:
            dpi_s = f"{dpi[0]:.0f} × {dpi[1]:.0f}"
            status, style = f"low (< {min_dpi:.0f})", "bold red"
        table.add_row(p.slide, p.media_name, px, placed, dpi_s, f"[{style}]{status}[/]")
    console.print(table)

    if undetermined:
        names = sorted({p.media_name for p in undetermined})
        console.print(
            f"[yellow]Not judged ({len(undetermined)} placements): {', '.join(names)}[/yellow]"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check every picture placed in the book PPTX is at least MIN-DPI effective."
    )
    parser.add_argument(
        "pptx",
        nargs="?",
        default=".build/book/book.pptx",
        type=Path,
        help="path to the .pptx (default: .build/book/book.pptx)",
    )
    parser.add_argument(
        "--min-dpi",
        type=float,
        default=300.0,
        help="minimum acceptable effective dpi (default: 300)",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON instead of a table"
    )
    args = parser.parse_args(argv)

    pptx_path: Path = args.pptx
    if not pptx_path.is_file():
        console.print(f"[bold red]Not found:[/bold red] {pptx_path} — run 'make build' first.")
        return 2

    failures, undetermined, placements = build_report(pptx_path, args.min_dpi)

    if args.json:
        payload = {
            "pptx": str(pptx_path),
            "min_dpi": args.min_dpi,
            "placements": [
                {
                    "slide": p.slide,
                    "media": p.media_name,
                    "px": list(p.px) if p.px else None,
                    "placed_in": list(p.frame_in) if p.frame_in else None,
                    "crop_frac": list(p.crop_frac),
                    "is_vector": p.is_vector,
                    "effective_dpi": (
                        [round(d, 1) for d in dpi] if (dpi := effective_dpi(p)) else None
                    ),
                    "pass": (dpi := effective_dpi(p)) is not None and min(dpi) >= args.min_dpi,
                }
                for p in placements
            ],
            "failures": len(failures),
        }
        print(json.dumps(payload, indent=2))
        return 1 if failures else 0
    else:
        print_report(pptx_path, args.min_dpi, failures, undetermined, placements)

    if failures:
        worst = sorted(failures, key=lambda p: min(effective_dpi(p)))
        console.print(
            f"[bold red]{len(failures)} placement(s) below {args.min_dpi:.0f} dpi:[/bold red]"
        )
        for p in worst:
            dpi = effective_dpi(p)
            assert dpi is not None
            console.print(
                f"  [bold red]✗[/bold red] {p.media_name} on {p.slide}: "
                f"{p.px[0]}×{p.px[1]} px placed at {p.frame_in[0]:.2f}×{p.frame_in[1]:.2f} in "
                f"→ {min(dpi):.0f} dpi"
            )
        return 1
    bitmap_count = sum(1 for p in placements if not p.is_vector and p.px is not None)
    console.print(
        f"[bold green]✓ All {bitmap_count} bitmap placement(s) meet {args.min_dpi:.0f} dpi.[/bold green]"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
