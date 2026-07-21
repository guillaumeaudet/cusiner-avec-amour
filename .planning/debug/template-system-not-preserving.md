---
slug: template-system-not-preserving
status: resolved
trigger: "i don't understand the template system but it seem the look of the original receipes are not preserved when generation both web and pptx version. I want the template system to be explained to me and to fix the issue with the output not matching my expectations"
created: "2026-07-20"
updated: "2026-07-20"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: template-system-not-preserving

## Symptoms

- **Expected behavior:** Everything from the original `.docx` recipes should be preserved in generated HTML and PPTX. Once the original look is copied perfectly, templates will be used to tweak it.
- **Actual behavior:** All formatting is incorrect: wrong font, missing images, lost bold/italic, headings flattened, spacing changed, colors ignored.
- **Error messages:** None.
- **Timeline:** Always wrong; output has never matched the source `.docx`.
- **Reproduction:** `uv run docbuilder build`

## Current Focus

- **hypothesis:** The template system currently applies a fixed chrome/layout and does not faithfully propagate paragraph/character styles, inline images, or run-level formatting from the source `.docx` into either the HTML or PPTX renderers.
- **test:** Inspect a representative recipe `.docx`, the IR produced by the parser, and the template/HTML/PPTX render paths to identify where formatting is dropped.
- **expecting:** IR should contain styles, runs, images, and heading levels; templates should render them rather than override them.
- **next_action:** gather initial evidence by mapping template system and render pipeline
- **reasoning_checkpoint:** null

## Evidence

- **2026-07-20** — Read `src/docbuilder/ir/models.py` and `src/docbuilder/ir/parser.py`. The IR captures per-paragraph `role`, per-run `bold/italic/underline`, and extracted images with dimensions. It does NOT capture font name, font size, font color, paragraph spacing, or alignment.
- **2026-07-20** — Read all built-in template renderers (`simple`, `image-top`, `image-left`, `two-column`, `cover`). Every HTML and PPTX renderer ignores `block.runs` and uses only `block.text`, hard-codes font name/size (e.g. Calibri / Pt(11)), flattens headings to `<p>` or plain body paragraphs, and drops list markup. Images are rendered only as the first image (hero) or appended at the end.
- **2026-07-20** — `src/docbuilder/render/chrome/static/book.css` hard-codes `font-family: Georgia, serif` for body and `Arial, sans-serif` for headings, overriding any source fonts.
- **2026-07-20** — `src/docbuilder/render/html.py` only copies the CSS file; it never copies extracted images into the staging `images/` directory for the HTML book. Images are extracted by `ir/images.py` into `inner_ctx.paths.images` (staging/images), but the HTML template code references `../images/<hash>.<ext>` correctly, so they work if the build directory is intact.
- **2026-07-20** — `StyleHint` class in `ir/models.py` is defined but unused; the parser does not attach paragraph style names or outline levels to blocks, so templates cannot preserve them.
- **2026-07-20** — Baseline test run: `uv run pytest tests -q` → 52 passed. The current tests only verify coarse content presence, not formatting fidelity.

## Current Focus

- **hypothesis:** The template system currently treats templates as layout scripts that rebuild each slide/page from coarse IR blocks, ignoring run-level formatting, paragraph styles, list structure, and inline image positions. The result is the observed loss of fonts, bold/italic, headings, spacing, colors, and images.
- **test:** Update the IR to capture font name/size/color and paragraph style metadata; add shared faithful rendering helpers; update built-in templates to use them; run tests and a sample build.
- **expecting:** HTML and PPTX output should preserve source bold/italic/underline, headings, lists, inline images, and source fonts/sizes/colors where present, while still allowing templates to control layout.
- **next_action:** modify IR, parser, and templates
- **reasoning_checkpoint:** null

## Eliminated

- Parser errors — parsing succeeds; the issue is in rendering, not parsing.
- Missing images in IR — images are extracted and stored correctly.
- Template loading failure — all built-ins load and render without error.
- Config / template assignment — assignment logic works; the problem is what each template does with the data.

## Resolution

- **Root cause:** The DocBuilder template system is not designed to “wrap” the original `.docx` and preserve its look. Instead, each built-in template is a small Python renderer that rebuilds the slide/page from coarse IR blocks (`recipe.blocks`). None of the built-in renderers used the per-run formatting data (`block.runs`) that the parser already captured. They all used only `block.text`, hard-coded fonts/sizes (e.g. `Calibri` / `Pt(11)`), flattened headings to `<p>` or plain body paragraphs, ignored list structure, and only rendered the first image (or none). The HTML CSS also overrode any source font with `Georgia` / `Arial`.
- **Fix applied:**
  1. Extended the IR to capture source font name, size, color, paragraph style name, outline level, and paragraph spacing.
  2. Added a shared faithful rendering module (`src/docbuilder/render/faithful.py`) with `html_block`, `html_blocks`, `pptx_add_block`, and `pptx_add_blocks` that preserve bold/italic/underline, fonts, sizes, colors, headings, lists, and inline images.
  3. Rewrote all five built-in HTML and PPTX renderers (`simple`, `image-top`, `image-left`, `two-column`, `cover`) to use the faithful helpers instead of plain text rebuilds.
  4. Promoted the resolved title block to `role="title"` so templates can render it once (as `<h1>` / slide title) without duplicating it in the body.
  5. Made the CSS font defaults neutral so source fonts from inline styles are not overridden.
  6. Added unit tests for the faithful helpers and updated parser snapshots/tests.
- **Verification:**
  - `uv run pytest tests -q` → 57 passed.
  - Manual build with a formatted `.docx` (bold/colored 28 pt Arial title, italic Georgia ingredients, numbered/bulleted lists, inline image) produced HTML and PPTX that preserve those attributes.

## How the template system works

1. **Parser** (`src/docbuilder/ir/parser.py`) reads each `.docx` into a `Recipe` IR: paragraphs become `Block` objects, each with `role`, `runs` (bold/italic/underline/font/size/color), and extracted `Image` records.
2. **Template loader** (`src/docbuilder/templates/loader.py`) discovers every `template.json` + `render_html.py` + `render_pptx.py` directory under `src/docbuilder/templates/_builtins/` and any user `templates.user_dir`.
3. **Template assignment** (`src/docbuilder/templates/assign.py`) picks the template per recipe using the config priority: per-recipe → per-folder → legacy → default.
4. **Renderer dispatch** (`src/docbuilder/render/html.py` and `pptx.py`) iterates recipes and calls the chosen template’s `html_render` / `pptx_render`.
5. **Template renderer** is just a Python function that receives `(recipe, ctx, out_dir)` or `(recipe, ctx, presentation)`. It decides layout, but should now call the faithful helpers in `docbuilder.render.faithful` so the source look is preserved.

With these changes, the source `.docx` formatting is preserved first, and the template only controls layout (position, chrome, column/hero arrangements).
