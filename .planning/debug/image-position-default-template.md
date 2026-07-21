---
slug: image-position-default-template
status: resolved
trigger: "good the font and colors seem to work. But the images are not visible in the html version and not in the same place in the PPTX. I will provide an image of the final layout I want in the default template."
created: "2026-07-20"
updated: "2026-07-20"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: image-position-default-template

## Symptoms

- **Expected behavior:** Images should be visible in the HTML preview, and the default/simple template should place the recipe image in the top-right corner of the slide/page, matching the provided reference layout (title top-left, image top-right, intro text below, ingredients in two columns, preparation numbered steps below).
- **Actual behavior:** HTML: image files are present in the output folder but not displayed when opening `index.html` directly via `file://`. PPTX: image is not in the top-right corner.
- **Error messages:** None.
- **Timeline:** Images never displayed correctly in HTML; PPTX image position never matched the desired layout.
- **Reproduction:** `uv run docbuilder build`, open generated HTML directly and view PPTX.

## Reference layout

Single-page/slide recipe layout:
- Title at top-left in large red/pink serif font.
- Subtitle "RECETTE DE FLORENCE" in green sans-serif under the title.
- Hero image at top-right, roughly same vertical height as the title/subtitle block.
- Intro paragraph in italic below the title/subtitle block on the left.
- "Ingrédients" heading centered in red/pink, followed by a two-column bullet list.
- "Préparation" heading centered in red/pink, followed by numbered steps across the full width.

## Current Focus

- **hypothesis:** HTML images are not displayed because the relative `src` path is wrong when the HTML is opened via `file://` (e.g., `../images/` resolves differently than expected). PPTX image position is wrong because the default/simple template places the image according to its own layout logic instead of anchoring it to the top-right corner.
- **test:** Inspect the generated HTML `img` src and the PPTX default template's image placement code.
- **expecting:** HTML `img` should point to a path that works when the HTML is opened directly; PPTX should place the image at the top-right of the slide.
- **next_action:** inspect generated HTML and default template renderers
- **reasoning_checkpoint:** null

## Evidence

- `2026-07-20T10:00:00` — Generated recipe HTML lives at `.build/book/pages/<section>/<recipe>.html`; images are at `.build/book/images/`. `_html_block_image` and builtin renderers used `../images/<file>`, which resolves to `pages/images/` from a section page and therefore 404s when opened via `file://`.
- `2026-07-20T10:05:00` — `_layout.html.j2` used `../book.css` and `../index.html`, producing the same depth mismatch for the shared chrome and TOC link.
- `2026-07-20T10:10:00` — `simple/render_pptx.py` rendered the image at the bottom-left as a small thumbnail (`top = Inches(7.5)`), not the requested top-right hero position.
- `2026-07-20T10:30:00` — Manual build with a sample recipe produced correct relative paths (`../../images/...`, `../../book.css`) and the PPTX inspector showed the title box at (0.50, 0.50), subtitle at (0.50, 1.20), picture at (5.20, 0.50), intro at (0.50, 1.75), ingredients heading at (0.50, 3.00) plus two bullet columns, and preparation heading at (0.50, 5.55) with numbered steps.

## Eliminated

- Image extraction / file copy bug — files exist in `output/images/`; the problem was the reference URL, not extraction.
- Browser security blocking `file://` images — verified the relative path was simply pointing to a non-existent `pages/images/` directory.

## Resolution

- **root_cause:** HTML recipe pages are emitted two directory levels below the build root (`pages/<section>/`), but image and chrome links were hard-coded to `../images/` and `../book.css`, which only works one level deep. The simple PPTX renderer also never implemented the requested reference layout and placed images at the bottom-left.
- **fix:**
  1. Added `page_relative_dir()` helper in `docbuilder.render.faithful` to compute POSIX relative paths from the output directory to the staging/images directories.
  2. Updated `_layout.html.j2` to accept a `base_path` variable and use it for `book.css` and `index.html`; all builtin HTML renderers now compute and pass the correct `base_path`.
  3. Updated `_html_block_image`, `html_block`, and `html_blocks` to accept an `image_base` prefix so image `src` attributes are emitted with the correct `../../images/` path.
  4. Rewrote `simple/render_html.py` to match the reference layout (header with title/subtitle + hero image, italic intro, two-column ingredients, full-width preparation).
  5. Rewrote `simple/render_pptx.py` to match the reference layout with title (large pink serif), subtitle (green sans-serif), hero image top-right, italic intro, centered headings, two-column ingredient bullets, and full-width numbered steps.
  6. Added bullet/number prefixes to list blocks in `pptx_add_blocks` because python-pptx does not expose public bullet-style APIs.
  7. Added CSS classes to `book.css` for the new simple layout.
  8. Added/updated integration tests in `tests/integration/test_build_html.py` to verify relative paths and the simple template structure.
- **verification:** `uv run rtk pytest tests -q` passes (58 tests). Manual `uv run docbuilder build --config /var/folders/qh/88hkmhl93k93yc2wwmx_z2h00000gn/T/opencode/sample-build/docbuilder.toml` succeeds; the generated HTML references `../../images/` and the PPTX slide has the expected shape positions and texts.
- **files_changed:**
  - `src/docbuilder/render/faithful.py`
  - `src/docbuilder/render/chrome/_layout.html.j2`
  - `src/docbuilder/render/chrome/static/book.css`
  - `src/docbuilder/templates/_builtins/simple/render_html.py`
  - `src/docbuilder/templates/_builtins/simple/render_pptx.py`
  - `src/docbuilder/templates/_builtins/image-top/render_html.py`
  - `src/docbuilder/templates/_builtins/image-left/render_html.py`
  - `src/docbuilder/templates/_builtins/two-column/render_html.py`
  - `src/docbuilder/templates/_builtins/cover/render_html.py`
  - `tests/integration/test_build_html.py`
