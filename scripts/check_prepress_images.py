"""Structural prepress checks for a converted CMYK PDF (renderer-independent).

Ghostscript's own renderer draws these PowerPoint-exported pages blank, so
ink coverage and pixel checks are unreliable — we inspect the PDF structure
via qpdf instead:

  1. the expected OutputIntent is embedded in the catalog
  2. every image is DeviceCMYK
  3. page count matches the input PDF (if --input given)

Exit 1 with the reason on any violation.

Usage:
  python check_prepress_images.py book-gracol.pdf --expect-profile GRACoL2013_CRPC6 \
      [--input book-exported.pdf]
"""

import argparse
import json
import subprocess
import sys


def qpdf_json(path: str) -> dict:
    out = subprocess.run(
        ["qpdf", "--json", path], capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def deref(doc: dict, ref):
    """Resolve qpdf --json indirect references ("N 0 R") to their dict value."""
    objects = doc["qpdf"][1]
    seen = set()
    while isinstance(ref, str) and ref.endswith(" R"):
        key = f"obj:{ref}"
        if key in seen or key not in objects:
            return None
        seen.add(key)
        obj = objects[key]
        # Regular objects live under "value"; stream objects under
        # "stream" -> "dict" (e.g. the embedded ICC profile).
        ref = obj.get("value") or obj.get("stream", {}).get("dict")
    return ref


def text(value):
    """Strip qpdf's "u:" marker from UTF-8 text strings in --json output."""
    if isinstance(value, str) and value.startswith("u:"):
        return value[2:]
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", help="converted (prepress) PDF to check")
    parser.add_argument("--expect-profile", required=True,
                        help="OutputConditionIdentifier that must be embedded")
    parser.add_argument("--input", help="original PDF for the page-count check")
    args = parser.parse_args()

    doc = qpdf_json(args.pdf)

    # 1. OutputIntent embedded?
    trailer = doc["qpdf"][1]["trailer"]["value"]
    catalog = deref(doc, trailer.get("/Root")) or {}
    intents = catalog.get("/OutputIntents") or []
    if isinstance(intents, (str, dict)):
        intents = [intents]
    ok = False
    for entry in intents:
        intent = deref(doc, entry) or {}
        ident = text(intent.get("/OutputConditionIdentifier"))
        if ident == args.expect_profile:
            dest = deref(doc, intent.get("/DestOutputProfile")) or {}
            if dest.get("/N") == 4:
                ok = True
            break
    if not ok:
        print(f"ERROR: OutputIntent '{args.expect_profile}' not embedded")
        return 1
    print(f"OutputIntent: {args.expect_profile} embedded ✓")

    # 2. All images DeviceCMYK?
    bad = [
        (page["pageposfrom1"] + 1, im.get("colorspace"))
        for page in doc["pages"]
        for im in page.get("images", [])
        if im.get("colorspace") != "/DeviceCMYK"
    ]
    if bad:
        print(f"ERROR: {len(bad)} image(s) not DeviceCMYK: {bad[:5]}")
        return 1
    n_images = sum(len(p.get("images", [])) for p in doc["pages"])
    print(f"Images: all {n_images} DeviceCMYK ✓")

    # 3. Page count unchanged?
    if args.input:
        src = subprocess.run(["qpdf", "--show-npages", args.input],
                             capture_output=True, text=True, check=True)
        dst = subprocess.run(["qpdf", "--show-npages", args.pdf],
                             capture_output=True, text=True, check=True)
        if src.stdout.strip() != dst.stdout.strip():
            print(f"ERROR: page count changed "
                  f"({src.stdout.strip()} -> {dst.stdout.strip()})")
            return 1
        print(f"Pages: {dst.stdout.strip()} == input ✓")

    return 0


if __name__ == "__main__":
    sys.exit(main())
