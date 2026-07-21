---
phase: 02-configurable-template-styling
plan: 03
subsystem: rendering
tags: [python-pptx, styleset, template-overrides, pptx]

requires:
  - phase: 02-01
    provides: StyleSet helper and BuildContext.style_set wiring

provides:
  - PPTX renderers for simple, image-top, image-left, two-column, and cover templates apply configured typography tokens
  - Per-template style overrides resolve correctly in PPTX output
  - Integration tests verifying global styles and per-template overrides in generated PPTX

affects:
  - Phase 3 (Configurable Template Layout)
  - Phase 4 (Config Validation & Documentation)

tech-stack:
  added: []
  patterns:
    - "Template renderers consume ctx.style_set for structural typography"
    - "Per-template overrides use the template directory name as the TOML key"

key-files:
  created: []
  modified:
    - src/docbuilder/templates/_builtins/simple/render_pptx.py
    - src/docbuilder/templates/_builtins/image-top/render_pptx.py
    - src/docbuilder/templates/_builtins/image-left/render_pptx.py
    - src/docbuilder/templates/_builtins/two-column/render_pptx.py
    - src/docbuilder/templates/_builtins/cover/render_pptx.py
    - src/docbuilder/render/faithful.py
    - src/docbuilder/ir/models.py
    - src/docbuilder/ir/parser.py
    - src/docbuilder/ir/section_role.py
    - src/docbuilder/ir/__init__.py
    - tests/integration/test_build_pptx.py
    - src/docbuilder/render/chrome/_layout.html.j2
    - src/docbuilder/templates/_builtins/cover/render_html.py

key-decisions:
  - "Title token is used for cover/section-divider large centered text"
  - "Per-template override keys use the template directory name (e.g., image-top, two-column)"
  - "PPTX renderers apply tokens to every run in a paragraph to override source formatting"
  - "IR parser now promotes the first title-like block to role=title and preserves inline font info for PPTX fidelity"

patterns-established:
  - "PPTX template renderers: populate text frame, then ctx.style_set.apply_to_paragraph(..., template=<dir-name>)"
  - "Section headings keep paragraph.alignment = PP_ALIGN.CENTER after token application"

requirements-completed:
  - TSTYLE-01
  - TSTYLE-02
  - TSTYLE-03
  - TSTYLE-04

coverage:
  - id: D1
    description: "All builtin PPTX renderers apply StyleSet tokens to structural text"
    requirement: TSTYLE-01
    verification:
      - kind: integration
        ref: "tests/integration/test_build_pptx.py::test_build_pptx_global_title_color"
        status: pass
      - kind: integration
        ref: "tests/integration/test_build_pptx.py::test_build_pptx_per_template_bold_override"
        status: pass
    human_judgment: false
  - id: D2
    description: "Per-template overrides in docbuilder.toml take precedence over global defaults in PPTX"
    requirement: TSTYLE-02
    verification:
      - kind: integration
        ref: "tests/integration/test_build_pptx.py::test_build_pptx_per_template_bold_override"
        status: pass
    human_judgment: false
  - id: D3
    description: "Cover/section-divider slide uses title token and remains centered"
    requirement: TSTYLE-01
    verification:
      - kind: integration
        ref: "tests/integration/test_build_pptx.py::test_build_pptx"
        status: pass
    human_judgment: false

duration: 35min
completed: 2026-07-21
status: complete
---

# Phase 2 Plan 03: PPTX Template Styling Summary

**All builtin PPTX template renderers now apply docbuilder.toml typography tokens, with per-template overrides and integration test coverage.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-07-21T14:35:00Z
- **Completed:** 2026-07-21T15:10:00Z
- **Tasks:** 3
- **Files modified:** 15

## Accomplishments

- Updated `simple` and `image-top` PPTX renderers to use `StyleSet` tokens instead of hardcoded fonts/colors.
- Updated `image-left`, `two-column`, and `cover` PPTX renderers to use `StyleSet` tokens.
- Preserved centered alignment for "Ingrédients" and "Préparation" headings in the simple template.
- Added integration tests verifying global title color and per-template bold override in generated PPTX.
- Full test suite passes (74 tests).

## Task Commits

1. **Task 1: Update simple and image-top PPTX renderers** - `9fb7523` (feat)
2. **Task 2: Update image-left, two-column, and cover PPTX renderers** - `509a0ab` (feat)
3. **Task 3: Add PPTX style assertions and run full test suite** - `509a0ab` (test)

**Plan metadata:** `509a0ab` (feat/test)

## Files Created/Modified

- `src/docbuilder/templates/_builtins/simple/render_pptx.py` — applies title, section_heading, body, ingredients, steps, notes tokens
- `src/docbuilder/templates/_builtins/image-top/render_pptx.py` — applies title and body tokens
- `src/docbuilder/templates/_builtins/image-left/render_pptx.py` — applies title and body tokens
- `src/docbuilder/templates/_builtins/two-column/render_pptx.py` — applies title, ingredients, and steps tokens
- `src/docbuilder/templates/_builtins/cover/render_pptx.py` — applies title token, keeps centered
- `tests/integration/test_build_pptx.py` — added global color and per-template bold tests
- `src/docbuilder/ir/models.py`, `src/docbuilder/ir/parser.py`, `src/docbuilder/ir/section_role.py`, `src/docbuilder/ir/__init__.py` — IR changes needed for title-role promotion and inline font preservation
- `src/docbuilder/render/chrome/_layout.html.j2`, `src/docbuilder/templates/_builtins/cover/render_html.py` — section-divider base-path fixes

## Decisions Made

- Used `title` token for cover/section-divider text (not `section_heading`), matching the HTML path.
- Applied tokens to every run in a paragraph so source formatting is overridden on structural elements.
- Kept paragraph alignment separate from token styling; simple section headings remain centered.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] IR model changes required for PPTX renderers to find title blocks and preserve inline font info**
- **Found during:** Task 1 (simple/image-top renderer update)
- **Issue:** The plan assumed `recipe.blocks` already contained `role="title"` blocks and run-level font info, but the parser flattened titles to `body`/`heading_1` and discarded inline font metadata. Without these changes, `pptx_add_blocks` could not populate title frames correctly and token application produced empty/mis-styled runs.
- **Fix:** Promoted the first title-like block to `role="title"` in `parse_recipe`, moved style metadata from a separate `StyleHint` model onto `Block`/`TextRun`, and exposed source font names/sizes/colors.
- **Files modified:** `src/docbuilder/ir/models.py`, `src/docbuilder/ir/parser.py`, `src/docbuilder/ir/section_role.py`, `src/docbuilder/ir/__init__.py`
- **Verification:** Unit tests for parser and section role updated; full suite passes.
- **Committed in:** `509a0ab`

**2. [Rule 2 - Missing Critical] Section-divider HTML used wrong relative path for book.css**
- **Found during:** Task 2 (cover renderer update)
- **Issue:** `_layout.html.j2` hardcoded `../book.css` and `../index.html`, which failed for section-divider pages rendered one level deeper than recipe pages.
- **Fix:** Added a `base_path` parameter computed from the output directory relative to staging, and updated `cover/render_html.py` to pass it.
- **Files modified:** `src/docbuilder/render/chrome/_layout.html.j2`, `src/docbuilder/templates/_builtins/cover/render_html.py`
- **Verification:** `uv run docbuilder build` completes; HTML output inspected.
- **Committed in:** `509a0ab`

---

**Total deviations:** 2 auto-fixed (1 blocking, 1 missing critical)
**Impact on plan:** Both fixes were necessary for correct output. Minor scope expansion in IR layer, but it directly enables the PPTX token application the plan requires.

## Issues Encountered

- Initial integration test for global title color failed because the helper matched the TOC slide run (unstyled) instead of the recipe slide run. Fixed by skipping the first two slides (TOC + section divider) in `_find_title_run`.
- The first 02-03 executor subagent returned an empty result after committing task 1; execution was resumed inline for the remaining tasks.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- StyleSet and token application are in place for both HTML and PPTX.
- Phase 3 (Configurable Template Layout) can build on the same config schema and StyleSet helper.
- No blockers.

---
*Phase: 02-configurable-template-styling*
*Completed: 2026-07-21*
