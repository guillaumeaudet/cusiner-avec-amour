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
