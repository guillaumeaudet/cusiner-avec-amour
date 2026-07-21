---
phase: 02-configurable-template-styling
plan: 01
subsystem: config
tags: [pydantic, python-pptx, tomllib, styles]

requires:
  - phase: 01-foundation
    provides: Config model, BuildContext, template loader, CLI build command

provides:
  - StyleRole Literal and StyleToken/StyleConfig Pydantic models
  - Config.template_overrides field for per-template typography overrides
  - StyleSet helper with fallback default → global → template field-by-field merge
  - PPTX apply_to_run / apply_to_paragraph helpers
  - BuildContext.style_set wired from config
  - Unit tests for config parsing and token resolution

affects:
  - 02-02-PLAN.md (HTML CSS generation)
  - 02-03-PLAN.md (PPTX template updates)

tech-stack:
  added: []
  patterns:
    - "Pydantic nested models map TOML [styles.<token>] tables to typed config"
    - "Field-by-field merge via model_dump(exclude_none=True) + model_copy(update=...)"
    - "BuildContext carries a StyleSet for downstream renderers"

key-files:
  created:
    - src/docbuilder/render/style.py
    - tests/unit/test_style.py
  modified:
    - src/docbuilder/config.py
    - src/docbuilder/context.py
    - src/docbuilder/cli.py
    - tests/unit/test_config.py
    - docbuilder.toml

key-decisions:
  - "Kept StyleSet as a plain Python class and allowed arbitrary_types_allowed on BuildContext to avoid Pydantic-ifying the helper"
  - "Resolved circular import between context.py and render package by using TYPE_CHECKING + lazy import for StyleSet"
  - "Applied fallback defaults in StyleSet itself rather than in config defaults, so omitted style tables always fall back to reference typography"

patterns-established:
  - "StyleSet.resolve(role, template=None) is the single source of truth for token values"
  - "PPTX color application strips # and wraps RGBColor.from_string in try/except"
  - "apply_to_paragraph iterates paragraph.runs and falls back to paragraph.font when empty"

requirements-completed: [TSTYLE-01, TSTYLE-02, TSTYLE-03, TSTYLE-04]

coverage:
  - id: D1
    description: "Config schema supports [styles.<token>] and [template_overrides.<template>.<token>] tables"
    requirement: TSTYLE-01
    verification:
      - kind: unit
        ref: "tests/unit/test_config.py::test_style_and_template_override_tables_parse"
        status: pass
    human_judgment: false
  - id: D2
    description: "StyleSet resolves tokens with fallback → global → per-template field-by-field merge"
    requirement: TSTYLE-04
    verification:
      - kind: unit
        ref: "tests/unit/test_style.py::test_fallback_title_token, test_global_override_field_by_field, test_template_override_field_by_field"
        status: pass
    human_judgment: false
  - id: D3
    description: "BuildContext exposes a StyleSet that downstream plans can consume via ctx.style_set"
    requirement: TSTYLE-01
    verification:
      - kind: unit
        ref: "tests/unit/test_style.py::test_build_context_carries_style_set"
        status: pass
      - kind: integration
        ref: "tests/integration/test_build_html.py, tests/integration/test_build_pptx.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "PPTX style application sets font name, size, color, bold, and italic on runs/paragraphs"
    requirement: TSTYLE-02
    verification:
      - kind: unit
        ref: "tests/unit/test_style.py::test_apply_to_run_sets_font_properties, test_apply_to_paragraph_applies_to_all_runs"
        status: pass
    human_judgment: false
  - id: D5
    description: "Malformed color values do not crash the renderer"
    requirement: TSTYLE-03
    verification:
      - kind: unit
        ref: "tests/unit/test_style.py::test_apply_to_run_skips_malformed_color"
        status: pass
    human_judgment: false

duration: 14min
completed: 2026-07-21
status: complete
---

# Phase 2 Plan 01: Configurable Template Styling — Config Schema & StyleSet Summary

**Pydantic style schema and StyleSet helper with fallback defaults, field-by-field merge, and PPTX application helpers, wired into BuildContext for downstream HTML/PPTX renderers.**

## Performance

- **Duration:** 14 min
- **Started:** 2026-07-21T13:58:23Z
- **Completed:** 2026-07-21T14:12:48Z
- **Tasks:** 3
- **Files modified:** 7

## Accomplishments
- Added `StyleToken`, `StyleConfig`, `StyleRole`, and `template_overrides` to the Pydantic `Config` model.
- Created `src/docbuilder/render/style.py` with reference fallback defaults and a `StyleSet` resolver.
- Implemented field-by-field merge semantics (`fallback → global → per-template`) using Pydantic `model_copy(update=...)`.
- Added `apply_to_run` and `apply_to_paragraph` helpers for python-pptx with defensive color parsing.
- Wired `style_set` into `BuildContext` via `build_context(config)`.
- Added unit tests for config parsing, fallback defaults, overrides, and PPTX application.
- Updated `docbuilder.toml` with commented/documented reference typography examples.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add StyleToken, StyleConfig, and template_overrides to config.py** - `a24dc18` (feat)
2. **Task 2: Create render/style.py with StyleSet and fallback defaults** - `2b24207` (test), `7ef76ca` (feat)
3. **Task 3: Wire StyleSet into BuildContext and add tests** - `f71cd8c` (feat)

**Rule 3 follow-up fix:** `95d05c7` (fix) — propagate `style_set` when rebuilding `BuildContext` inside the CLI `populate` callback.

## Files Created/Modified
- `src/docbuilder/config.py` — Added `StyleRole`, `StyleToken`, `StyleConfig`, and `template_overrides` to `Config`.
- `src/docbuilder/render/style.py` — Created `FALLBACK_TOKENS` and `StyleSet` resolver + PPTX application helpers.
- `src/docbuilder/context.py` — Added `style_set` field to `BuildContext` and constructed it in `build_context()`.
- `src/docbuilder/cli.py` — Copied `style_set` into the staging-scoped `BuildContext` used by `atomic_build`.
- `tests/unit/test_config.py` — Added test for style and template override table parsing.
- `tests/unit/test_style.py` — Created tests for fallback, global/template overrides, and PPTX application.
- `docbuilder.toml` — Added reference typography examples under `[styles.*]` and `[template_overrides.simple.title]`.

## Decisions Made
- Kept `StyleSet` as a plain Python class and enabled `arbitrary_types_allowed=True` on `BuildContext` rather than converting the helper into a Pydantic model, preserving its simple imperative API.
- Resolved the circular import between `context.py` and the `render` package by importing `StyleSet` under `TYPE_CHECKING` and lazily inside `build_context()`.
- Stored fallback defaults in `StyleSet.FALLBACK_TOKENS` instead of as `StyleConfig` defaults, so omitted `[styles]` tables unambiguously fall back to reference values.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Circular import after adding StyleSet to BuildContext**
- **Found during:** Task 3 (BuildContext wiring)
- **Issue:** `context.py` imported `StyleSet` from `render/style.py`; the `render` package `__init__` eagerly imports `html.py` and `pptx.py`, which import `BuildContext`, creating a cycle at module load time.
- **Fix:** Used `TYPE_CHECKING` for the `StyleSet` annotation in `context.py` and imported `StyleSet` lazily inside `build_context()`.
- **Files modified:** `src/docbuilder/context.py`
- **Verification:** `tests/unit/test_config.py tests/unit/test_style.py` pass; integration tests also pass.
- **Committed in:** `f71cd8c`

**2. [Rule 3 - Blocking] CLI populate callback constructed BuildContext without style_set**
- **Found during:** Post-task integration test run
- **Issue:** `src/docbuilder/cli.py` rebuilt a staging-scoped `BuildContext` directly with `paths/config/templates` but no `style_set`, causing a Pydantic validation error during `docbuilder build`.
- **Fix:** Passed `style_set=ctx.style_set` into the inner `BuildContext` constructor.
- **Files modified:** `src/docbuilder/cli.py`
- **Verification:** `tests/integration/test_build_html.py`, `tests/integration/test_build_pptx.py`, and all other integration tests pass.
- **Committed in:** `95d05c7`

---

**Total deviations:** 2 auto-fixed (2 blocking)
**Impact on plan:** Both fixes were required for the plan's output to actually function in the existing CLI. No scope creep.

## Issues Encountered
- Running integration tests revealed that the CLI constructs a second `BuildContext` inside the `atomic_build` callback; this was not covered by the unit tests specified in the plan. Added the missing `style_set` propagation and re-ran the full integration suite successfully.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Style resolution layer is complete and available via `ctx.style_set`.
- Phase 2 Plan 02 (HTML CSS generation) can generate `book.css` from the resolved `StyleSet`.
- Phase 2 Plan 03 (PPTX template updates) can call `ctx.style_set.apply_to_paragraph()` / `apply_to_run()` in each builtin template renderer.
- No blockers.

## Self-Check: PASSED

- [x] `02-01-SUMMARY.md` exists
- [x] `src/docbuilder/render/style.py` exists
- [x] `tests/unit/test_style.py` exists
- [x] All task commits found in git history (`a24dc18`, `2b24207`, `7ef76ca`, `f71cd8c`, `95d05c7`, `6fc70ce`)
- [x] Unit tests: 59 passed
- [x] Integration tests: 9 passed

---
*Phase: 02-configurable-template-styling*
*Completed: 2026-07-21*
