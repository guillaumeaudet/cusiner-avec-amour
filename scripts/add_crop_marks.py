"""Add printer crop marks to a PDF, without touching its content streams.

Per page:
  - the MediaBox grows by --margin-pts on every side (extra canvas)
  - the original page bounds are declared as /TrimBox (what the shop cuts)
  - hairline marks (K-only CMYK, --stroke-pts) are drawn just outside each
    trim corner: they start --offset-pts away from the trim edge and are
    --length-pts long

Image and font streams are not re-encoded; the OutputIntent and metadata
are preserved. Only unrotated pages (/Rotate 0 or absent) are supported.

Usage:
  python add_crop_marks.py book-gracol.pdf book-gracol-marks.pdf \
      [--margin-pts 18] [--offset-pts 6] [--length-pts 9] [--stroke-pts 0.25]
"""

import argparse
import sys

import pikepdf
from pikepdf import Name


def mark_ops(x0: float, y0: float, x1: float, y1: float,
             offset: float, length: float, stroke: float) -> bytes:
    """Content-stream ops drawing one hairline per trim edge at each corner."""
    lines = [
        # (x_start, y_start, x_end, y_end) — never crossing into the trim box
        (x0, y0 - offset, x0, y0 - offset - length),          # bottom-left  ↓
        (x0 - offset, y0, x0 - offset - length, y0),          # bottom-left  ←
        (x1, y0 - offset, x1, y0 - offset - length),          # bottom-right ↓
        (x1 + offset, y0, x1 + offset + length, y0),          # bottom-right →
        (x0, y1 + offset, x0, y1 + offset + length),          # top-left     ↑
        (x0 - offset, y1, x0 - offset - length, y1),          # top-left     ←
        (x1, y1 + offset, x1, y1 + offset + length),          # top-right    ↑
        (x1 + offset, y1, x1 + offset + length, y1),          # top-right    →
    ]
    ops = [f"{stroke} w", "0 0 0 1 K"]  # K-only: prints as black on every pass
    ops += [f"{sx:.3f} {sy:.3f} m {ex:.3f} {ey:.3f} l S" for sx, sy, ex, ey in lines]
    ops.append("0 0 0 1 k\n")
    return ("\n".join(ops) + "\n").encode()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="prepress PDF (CMYK, OutputIntent)")
    parser.add_argument("output", help="PDF with crop marks")
    parser.add_argument("--margin-pts", type=float, default=18.0,
                        help="extra canvas around the trim, in points (default 18 = 0.25in)")
    parser.add_argument("--offset-pts", type=float, default=6.0,
                        help="gap between trim edge and mark start (default 6)")
    parser.add_argument("--length-pts", type=float, default=9.0,
                        help="mark length (default 9 = 0.125in)")
    parser.add_argument("--stroke-pts", type=float, default=0.25,
                        help="mark line weight (default 0.25)")
    args = parser.parse_args()

    if args.offset_pts + args.length_pts > args.margin_pts:
        print("ERROR: margin-pts must cover offset + length "
              f"({args.offset_pts} + {args.length_pts} > {args.margin_pts})")
        return 1

    pdf = pikepdf.open(args.input)
    for i, page in enumerate(pdf.pages, start=1):
        rotate = int(page.obj.get("/Rotate", 0))
        if rotate != 0:
            print(f"ERROR: page {i} has /Rotate {rotate} — unsupported, "
                  "marks would be misplaced. Flatten rotation first.")
            return 1
        p = pikepdf.Page(page)
        x0, y0, x1, y1 = (float(v) for v in p.MediaBox)
        trim = [x0, y0, x1, y1]

        p.MediaBox = [x0 - args.margin_pts, y0 - args.margin_pts,
                      x1 + args.margin_pts, y1 + args.margin_pts]
        # If a CropBox was set, keep it coincident with the new MediaBox.
        if "/CropBox" in page.obj:
            p.CropBox = p.MediaBox
        p.obj["/TrimBox"] = pikepdf.Array(trim)
        p.contents_add(pdf.make_stream(
            mark_ops(x0, y0, x1, y1,
                     args.offset_pts, args.length_pts, args.stroke_pts)
        ))

    pdf.save(args.output)
    w = 2 * args.margin_pts
    print(f"Crop marks added: {len(pdf.pages)} pages, "
          f"canvas +{args.margin_pts}pt per side, "
          f"marks {args.length_pts}pt starting {args.offset_pts}pt from trim, "
          f"{args.stroke_pts}pt K-only hairlines -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
