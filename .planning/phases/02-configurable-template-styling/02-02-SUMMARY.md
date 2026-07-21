---
phase: 02-configurable-template-styling
plan: 02
subsystem: render

requires:
  - phase: 02-configurable-template-styling
    plan: 01
    provides: StyleSet helper, BuildContext.style_set, config style schema

provides:
  - Generated book.css from global StyleSet token values
  - force_style mode in faithful.py to suppress source font styling on structural elements
  - HTML template renderers using token CSS classes (.recipe-title, .recipe-body, etc.)
  - Integration tests verifying config-driven CSS colors and class presence

affects:
  - 02-03-PLAN.md (PPTX template updates)

tech-stack:
  added: []
  patterns:
    - "Generated CSS is concatenated with a static base stylesheet for layout geometry"
    - "Structural HTML uses token classes; source font styles are suppressed via force_style=True"
    - "HTML title escaping via html.escape before passing to Jinja2 |safe content"

key-files:
  created: []
  modified:
    - src/docbuilder/render/html.py
    - src/docbuilder/render/chrome/static/book.css
    - src/docbuilder/render/faithful.py
    - src/docbuilder/templates/_builtins/simple/render_html.py
    - src/docbuilder/templates/_builtins/image-top/render_html.py
    - src/docbuilder/templates/_builtins/image-left/render_html.py
    - src/docbuilder/templates/_builtins/two-column/render_html.py
    - src/docbuilder/render/chrome/_section_divider.html.j2
    - tests/unit/test_faithful.py
    - tests/integration/test_build_html.py

key-decisions:
  - "Generated CSS uses global token values only; per-template overrides are applied in PPTX, not HTML, in Phase 2"
  - "Point sizes from config are converted to rem units using a fixed 12pt base for the HTML preview"
  - "Token CSS classes include both .recipe-<token> and .style-<token> to align template markup and utility styling"
  - "HTML template renderers escape recipe titles with html.escape before interpolating into the |safe content block"

patterns-established:
  - "write_html_book writes generated book.css on every build, overwriting stale files"
  - "html_blocks(..., force_style=True) suppresses inline font-family/size/color while keeping <strong>/<em>/<u>"

requirements-completed: [TSTYLE-01, TSTYLE-02, TSTYLE-03]

coverage:
  - id: D1
    description: "Generated book.css combines StyleSet token typography with the base layout stylesheet"
    requirement: TSTYLE-01
    verification:
      - kind: integration
        ref: "tests/integration/test_build_html.py::test_build_html"
        status: pass
      - kind: integration
        ref: "tests/integration/test_build_html.py::test_generated_book_css_uses_config_colors"
        status: pass
    human_judgment: false
  - id: D2
    description: "force_style=True suppresses source font-family, font-size, and color while preserving bold/italic/underline semantics"
    requirement: TSTYLE-03
    verification:
      - kind: unit
        ref: "tests/unit/test_faithful.py::test_html_blocks_force_style_suppresses_font_styles"
        status: pass
      - kind: unit
        ref: "tests/unit/test_faithful.py::test_html_blocks_force_style_keeps_semantic_tags"
        status: pass
    human_judgment: false
  - id: D3
    description: "All builtin HTML templates use token CSS classes and force_style for structural sections"
    requirement: TSTYLE-02
    verification:
      - kind: integration
        ref: "tests/integration/test_build_html.py::test_simple_template_layout"
        status: pass
      - kind: integration
        ref: "tests/integration/test_build_html.py::test_build_html"
        status: pass
    human_judgment: false

duration: 9min
completed: 2026-07-21
status: complete
---

# Phase 2 Plan 02: Generated book.css and HTML Template Token Styling Summary

**Generated token-based book.css from the StyleSet, split base layout CSS, and updated all builtin HTML templates to use token classes with source-font-style suppression.**

## Performance

- **Duration:** 9 min
- **Started:** 2026-07-21T14:17:38Z
- **Completed:** 2026-07-21T14:27:25Z
- **Tasks:** 3
- **Files modified:** 10

## Accomplishments
- Replaced the static `shutil.copy` of `book.css` with `generate_book_css(ctx.style_set)` concatenated over the base layout stylesheet.
- Kept `src/docbuilder/render/chrome/static/book.css` focused on page geometry, print media, nav, and structural layout classes.
- Added `force_style` mode to `render/faithful.py` so structural HTML sections suppress source font-family, size, and color while keeping `<strong>`, `<em>`, and `<u>`.
- Updated `simple`, `image-top`, `image-left`, and `two-column` HTML renderers to wrap content in token classes and call `html_blocks(..., force_style=True)`.
- Added `recipe-title` class to the section divider chrome template.
- Added unit tests for `force_style` and integration tests verifying generated CSS classes and config-driven colors.

## Task Commits

Each task was committed atomically:

1. **Task 1: Generate book.css from StyleSet and split static base CSS** - `0a1a043` (feat)
2. **Task 2: Add force_style mode to faithful.py** - `7816cb8` (feat)
3. **Task 3: Update all HTML template renderers to use token classes and force_style** - `a6e4adf` (feat)

## Files Created/Modified
- `src/docbuilder/render/html.py` — Added `generate_book_css()` and wrote generated CSS over base layout CSS.
- `src/docbuilder/render/chrome/static/book.css` — Removed token typography rules; kept base layout rules.
- `src/docbuilder/render/faithful.py` — Added `force_style` parameter to `_html_run`, `html_block`, and `html_blocks`.
- `src/docbuilder/templates/_builtins/simple/render_html.py` — Removed hardcoded colors; added `force_style=True` for structural sections.
- `src/docbuilder/templates/_builtins/image-top/render_html.py` — Added `recipe-title`, `recipe-image-top`, `recipe-image`, and `recipe-body` wrappers with `force_style=True`.
- `src/docbuilder/templates/_builtins/image-left/render_html.py` — Added `recipe-title`, `recipe-image-left`, `recipe-image`, and `recipe-body` wrappers with `force_style=True`.
- `src/docbuilder/templates/_builtins/two-column/render_html.py` — Added `recipe-title` and `recipe-section-heading` classes; wrapped columns in `recipe-ingredients`/`recipe-steps` with `force_style=True`.
- `src/docbuilder/render/chrome/_section_divider.html.j2` — Uses `<h1 class="recipe-title">`.
- `tests/unit/test_faithful.py` — Added `force_style` coverage.
- `tests/integration/test_build_html.py` — Added generated CSS and config-color assertions.

## Decisions Made
- HTML preview uses global `[styles.<token>]` values only; per-template overrides are applied in the PPTX path (Plan 02-03).
- Point sizes are converted to `rem` using a fixed 12pt base so the HTML preview scales predictably.
- Both `.recipe-<token>` and `.style-<token>` classes are generated to match existing template markup and allow future utility styling.
- Recipe titles in HTML templates are escaped with `html.escape` before being interpolated into the Jinja2 `|safe` content block.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added HTML escaping for recipe titles in image-top, image-left, and two-column templates**
- **Found during:** Task 3 (template renderer updates)
- **Issue:** `image-top`, `image-left`, and `two-column` templates rendered `recipe.title` directly into the `|safe` Jinja2 content block without escaping, which could inject markup from a recipe title.
- **Fix:** Imported `html` and wrapped `recipe.title` with `html.escape()` in all three templates. Renamed the local result variable from `html` to `page_html` to avoid shadowing the imported module.
- **Files modified:** `src/docbuilder/templates/_builtins/image-top/render_html.py`, `src/docbuilder/templates/_builtins/image-left/render_html.py`, `src/docbuilder/templates/_builtins/two-column/render_html.py`
- **Verification:** `tests/integration/test_build_html.py` and `tests/unit/test_faithful.py` pass; `uv run docbuilder build` succeeds.
- **Committed in:** `a6e4adf` (Task 3 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** The escaping fix is a correctness/security requirement for rendering user-provided content. No scope creep.

## Issues Encountered
- None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- HTML CSS generation and token classes are complete.
- Plan 02-03 (PPTX template updates) can now apply `ctx.style_set.apply_to_paragraph()` / `apply_to_run()` in each builtin PPTX renderer.
- No blockers.

## Self-Check: PASSED

- [x] `02-02-SUMMARY.md` exists
- [x] `src/docbuilder/render/html.py` contains `generate_book_css`
- [x] `src/docbuilder/render/chrome/static/book.css` stripped token typography
- [x] `tests/unit/test_faithful.py` contains `force_style` tests
- [x] `tests/integration/test_build_html.py` contains generated CSS assertions
- [x] Task commits found in git history (`0a1a043`, `7816cb8`, `a6e4adf`)
- [x] Unit tests: 8 passed (test_faithful.py)
- [x] Integration tests: 4 passed (test_build_html.py)

---
*Phase: 02-configurable-template-styling*
*Completed: 2026-07-21*
