# DocBuilder

Local CLI: recipe `.docx` → book-shaped `.pptx` + HTML preview.

## Install

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

## First run

```bash
uv run docbuilder build
```

This produces `.build/book/index.html` and `.build/book/book.pptx` from the
configured source folder (`data/Recettes/` by default).

## Commands

- `uv run docbuilder build` — walk source, parse recipes, render HTML + PPTX.
- `uv run docbuilder validate <path.docx>` — print the parsed Recipe IR as JSON.
- `uv run docbuilder clean [--keep-images]` — remove build output.

## Open the `.pptx`

Open `.build/book/book.pptx` in PowerPoint, Keynote, or LibreOffice. To use it
in Google Slides, upload the file to Drive and open it with Slides manually.

**Important:** the `.pptx` is the source of truth. Google Slides import is
best-effort and may be lossy. Recipe content formatting (fonts, sizes, colors,
bold/italic/underline, alignment, spacing) is reproduced 1:1 from the source
`.docx` files in both the PPTX and the HTML preview; templates only control
layout.

## Print handoff (CMYK / GRACoL2013)

The full pipeline is one command: `make print` — it exports the book to PDF
using PowerPoint's own renderer (AppleScript; PowerPoint must be installed,
and the first run asks for a "Terminal wants to control PowerPoint"
permission), converts to CMYK, and adds printer cut marks. You get BOTH
versions: `.build/book/book-gracol.pdf` (clean) and
`.build/book/book-gracol-marks.pdf` (with cut marks) — send whichever the
shop wants.

The steps also run separately:

1. `make export-pdf` — PowerPoint opens `book.pptx` and saves it as
   `.build/book/book-exported.pdf`. PowerPoint stays open afterwards.
   First run only: allow the "Terminal wants to control PowerPoint"
   prompt (and grant Full Disk Access to PowerPoint if macOS asks).
   Note: the scriptable export is the standard `save as PDF` path (the
   "PDF (Printing)" dialog variant is not scriptable — irrelevant here,
   since the prepress step below enforces image quality and fonts).
2. `make prepress` — repairs the PDF with qpdf (PowerPoint writes a broken
   xref that Ghostscript rejects), then converts it to CMYK via the GRACoL2013
   profile (`icc/GRACoL2013_CRPC6.icc`), embeds that profile as the print
   shop's OutputIntent, embeds all fonts, and auto-verifies the result
   (OutputIntent present, every image DeviceCMYK, no RGB operators left,
   fonts embedded, page count unchanged).
   Photos are kept lossless, so the file is large (~2 MB/page). If size
   matters more than pixel fidelity, drop the `-dAutoFilter*Images=false
   -d*ImageFilter=/FlateEncode` flags from the `prepress` target to allow
   JPEG re-encoding.
3. `make cropmarks` — adds printer cut marks: each page's canvas grows by
   `MARKS_MARGIN` pt per side (default 18 pt = 0.25 in), the original page
   bounds are declared as `TrimBox` (what the shop cuts), and hairline
   K-only marks are drawn just outside each trim corner
   (`MARKS_OFFSET`/`MARKS_LENGTH`/`MARKS_STROKE`, defaults 6/9/0.25 pt).
   Both versions are kept: `book-gracol.pdf` (no marks) and
   `book-gracol-marks.pdf` (with marks) — generate both with `make print`,
   or only the unmarked one with `make build export-pdf prepress`, and send
   whichever the shop wants. With marks, the shop prints on the larger
   sheet and trims; confirm with them first (if they impose the book
   themselves, they'll want the unmarked file).
4. `make prepress-check` — verifies the prepress PDF (pre-marks) and opens
   it in Preview; open `book-gracol-marks.pdf` the same way for the final
   visual check before sending it off.

Requirements: Ghostscript (`brew install ghostscript`), qpdf (`brew install
qpdf`), poppler (`brew install poppler`, provides `pdffonts`), and the ICC
profile at `icc/GRACoL2013_CRPC6.icc` (download `GRACoL2013_CRPC6.icc` from
Idealliance, free registration). Both paths are overridable:
`make prepress PDF_IN=~/Desktop/book.pdf ICC=~/icc/other.icc`.

## Long recipes

By default (``[templates] split = "auto"``), only recipes whose title or
source file name carries a page marker — e.g. `Carbonnade flamande (2
pages).docx` — are split: the marker is absent from the book everywhere; page
1 keeps the template layout and the following pages are "(suite)" flows that
continue numbered steps. When the source document exposes its own page
geometry, the split mirrors the original print's pagination — a whole
ingredient group or preparation section that started page 2 in the source
starts page 2 in the book. Every other recipe stays on a single page (text
shrinks to fit when opened in PowerPoint). Use ``[templates] split = "off"``
to ignore the markers too.

## Fail-the-whole-build policy

If any recipe fails to parse or render, the entire build stops and the previous
`.build/book/` directory is left untouched. The staging directory is removed on
failure.

## Output layout

```
.build/book/
├── index.html
├── book.css
├── book.pptx
├── images/
│   └── <sha256>.<ext>
└── pages/
    └── <section-slug>/
        ├── index.html
        ├── <recipe_id>.html
        └── <recipe_id>-page<N>.html   ← one per "(suite)" continuation
```

## Adding recipes

Drop `.docx` files under `data/Recettes/<Section>/<recipe-slug>.docx` and run
`uv run docbuilder build` again.

## Adding templates

Create a folder under `templates/<name>/` with three files:

- `template.json` — manifest declaring the template name and fields.
- `render_html.py` — exports `render_html(recipe, ctx, out_dir)`.
- `render_pptx.py` — exports `render_pptx(recipe, ctx, presentation)`.

Reference the template via `docbuilder.toml` (`[templates].default`,
`[templates.folders]`, or `[templates.recipes]`). The next build will load it.
