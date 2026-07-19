---
phase: 01-foundation-mvp
plan: 03
subsystem: cli

tags: [python-pptx, jinja2, pydantic, typer, rich, templates]

requires:
  - phase: 01-foundation-mvp
    plan: 01
    provides: typer CLI skeleton, config loader, folder walker, output paths
  - phase: 01-foundation-mvp
    plan: 02
    provides: Recipe IR, docx parser, image extractor, validate command

provides:
  - 5 builtin templates (simple, cover, image-top, image-left, two-column)
  - template manifest schema + loader + assigner
  - HTML book renderer with Jinja2 chrome
  - PPTX book renderer with TOC + section dividers + internal links
  - atomic build writer
  - live docbuilder build and clean commands
  - integration test suite proving SC#1, SC#2, SC#3, SC#5

affects:
  - phase-02
  - rendering
  - packaging

tech-stack:
  added: []
  patterns:
    - "Template renderers expose render_html(recipe, ctx, out_dir) and render_pptx(recipe, ctx, presentation)"
    - "atomic_build(target, populate) is the only publish path"
    - "TOC link-last wiring: wire_internal_links after all slides exist"
    - "assign_recipe precedence: per-recipe > per-folder > legacy-force > default"

key-files:
  created:
    - src/docbuilder/templates/manifest.py
    - src/docbuilder/templates/loader.py
    - src/docbuilder/templates/assign.py
    - src/docbuilder/templates/_builtins/{simple,cover,image-top,image-left,two-column}/{template.json,render_html.py,render_pptx.py}
    - src/docbuilder/render/html.py
    - src/docbuilder/render/pptx.py
    - src/docbuilder/render/toc.py
    - src/docbuilder/render/chrome/{_layout.html.j2,_section_divider.html.j2,_toc.html.j2,static/book.css}
    - src/docbuilder/output/writer.py
    - tests/integration/{test_build_html.py,test_build_pptx.py,test_toc_integrity.py,test_atomic_write.py,test_idempotency.py,test_clean.py,test_template_override.py}
    - tests/__init__.py
  modified:
    - src/docbuilder/cli.py
    - pyproject.toml

key-decisions:
  - "Templates are loaded from package builtins plus optional user templates/ dir; user wins on name conflict."
  - "Template renderers are imperative Python modules, not Jinja2, to keep full control over PPTX OOXML and image placement."
  - "PPTX internal links are wired last via low-level hlinkClick XML after all slides are created."
  - "Build publishes atomically: write to a staging directory, then rename over the target directory."
  - "Build report shows sections, recipes, images (MB), wall time, and template assignment table."

patterns-established:
  - "Render callable signature: render_html(recipe, ctx, out_dir) and render_pptx(recipe, ctx, presentation)."
  - "BuildContext carries paths, config, and templates through the pipeline."
  - "Template assignment precedence: per-recipe > per-folder > legacy-force > global default."
  - "Failure in atomic_build leaves existing output untouched and cleans up staging."

requirements-completed:
  - OUT-01
  - OUT-02
  - OUT-03
  - OUT-04
  - OUT-05
  - OUT-06
  - OUT-07
  - OUT-08
  - TOC-01
  - TOC-02
  - TOC-03
  - VAL-02

coverage:
  - id: D1
    description: "CLI `docbuilder build` walks, parses, assigns, renders HTML/PPTX and publishes atomically"
    requirement: OUT-01
    verification:
      - kind: integration
        ref: "tests/integration/test_build_html.py#test_build_html"
        status: pass
      - kind: integration
        ref: "tests/integration/test_build_pptx.py#test_build_pptx"
        status: pass
      - kind: integration
        ref: "tests/integration/test_atomic_write.py#test_atomic_write_failure_preserves_target"
        status: pass
    human_judgment: false
  - id: D2
    description: "PPTX contains TOC slide + section dividers + recipe slides; TOC links resolve to matching slide titles"
    requirement: TOC-01
    verification:
      - kind: integration
        ref: "tests/integration/test_toc_integrity.py#test_toc_integrity"
        status: pass
    human_judgment: false
  - id: D3
    description: "User can add custom templates under templates/<name>/ and reference via config; user wins on name conflict"
    requirement: OUT-06
    verification:
      - kind: integration
        ref: "tests/integration/test_template_override.py#test_template_override"
        status: pass
    human_judgment: false
  - id: D4
    description: "`docbuilder clean` removes .build/book; --keep-images preserves images; idempotent exit 0"
    requirement: OUT-08
    verification:
      - kind: integration
        ref: "tests/integration/test_clean.py#test_clean_keep_images"
        status: pass
    human_judgment: false
  - id: D5
    description: "Build is structurally idempotent: two consecutive builds produce same slide counts, titles, and image hashes"
    requirement: OUT-05
    verification:
      - kind: integration
        ref: "tests/integration/test_idempotency.py#test_idempotency_structural_identity"
        status: pass
    human_judgment: false
  - id: D6
    description: "Template assigner follows precedence and forces simple for legacy recipes (D-04)"
    requirement: OUT-02
    verification:
      - kind: unit
        ref: "tests/unit/test_assign.py"
        status: pass
    human_judgment: false

duration: 120min
completed: 2026-07-19
status: complete
---

# Phase 01: Plan 03 — Render, Publish, and Integration Test Summary

**Built the full one-command loop: walk → parse → assign → render HTML/PPTX → atomic publish → build report, with a template system and integration tests that close the MVP success criteria.**

## Performance

- **Duration:** 120 min
- **Started:** 2026-07-19T17:15:00Z
- **Completed:** 2026-07-19T19:15:00Z
- **Tasks:** 3
- **Files modified:** 35

## Accomplishments

- Delivered 5 builtin templates (`simple`, `cover`, `image-top`, `image-left`, `two-column`) with manifest + HTML + PPTX renderers.
- Implemented `TemplateManifest`, `load_templates`, and `assign_recipe` with explicit precedence and user-template override.
- Built HTML book renderer using Jinja2 chrome and per-template Python renderers.
- Built PPTX book renderer with TOC slide, section dividers, recipe slides, and internal slide links wired last.
- Implemented atomic build writer so a failed build never corrupts the prior output.
- Wired live `docbuilder build` and `docbuilder clean` commands with a Rich build report.
- Added 7 integration tests covering HTML/PPTX output, TOC link integrity, atomic failure, idempotency, clean, and template override.
- Closed all 12 requirements from 01-03 (OUT-01..08, TOC-01..03, VAL-02).

## Task Commits

1. **Task 1: Templates, loader, assigner, and 5 builtin templates** — `28ec6e3` (feat)
2. **Task 2: HTML/PPTX renderers, TOC, atomic writer, and live build/clean commands** — `c2e4e7a` (feat)
3. **Task 3: Integration test suite, mypy fixes, clean --config** — `e34b210` (feat)

## Files Created/Modified

- `src/docbuilder/templates/manifest.py` — Pydantic schema for `template.json`.
- `src/docbuilder/templates/loader.py` — Builtin + user template discovery and module loading.
- `src/docbuilder/templates/assign.py` — Per-recipe/per-folder/legacy/default assignment.
- `src/docbuilder/templates/_builtins/{simple,cover,image-top,image-left,two-column}/` — Builtin templates.
- `src/docbuilder/render/html.py` — HTML book renderer.
- `src/docbuilder/render/pptx.py` — PPTX book renderer.
- `src/docbuilder/render/toc.py` — TOC tree + last-link hyperlink wiring.
- `src/docbuilder/render/chrome/` — Jinja2 chrome and CSS.
- `src/docbuilder/output/writer.py` — Atomic build writer.
- `src/docbuilder/cli.py` — Live `build`, `clean`, and `validate` commands.
- `tests/integration/` — 7 integration tests.
- `pyproject.toml` — pytest pythonpath, mypy exclusion for template renderers.

## Decisions Made

- Template renderers are imperative Python modules rather than Jinja2, because PPTX OOXML and image positioning require programmatic control.
- PPTX internal links are wired via low-level `hlinkClick` XML after all slides exist, avoiding the pitfall of linking before final slide order is known.
- Build output is published atomically by writing to a staging directory and renaming over the target.
- `docbuilder clean` accepts `--config` so it can remove custom output directories used in tests.

## Deviations from Plan

### Auto-fixed Issues

**1. [Pitfall #4] TOC link resolution failed because target map was keyed by `recipe_id` instead of visible TOC text**
- **Found during:** Integration test run for Task 3.
- **Issue:** Only section names linked; recipe titles did not match the `recipe_id` keys.
- **Fix:** Changed `target_map` to be keyed by the visible TOC text (section name or recipe title) and rewired `wire_internal_links` to look up by that text.
- **Files modified:** `src/docbuilder/render/pptx.py`, `src/docbuilder/render/toc.py`
- **Verification:** `test_build_pptx.py` and `test_toc_integrity.py` pass.
- **Committed in:** `e34b210` (Task 3)

**2. [Mypy strict] Mypy rejected untyped helpers and python-docx types**
- **Found during:** Final quality-gate run.
- **Issue:** Strict mypy reported `no-untyped-def` and `attr-defined` errors on parser/image helpers and OOXML calls.
- **Fix:** Added type annotations to helper functions, used `Any` for python-docx `Document`, and added targeted `type: ignore` comments for generated OOXML methods.
- **Files modified:** `src/docbuilder/ir/parser.py`, `src/docbuilder/ir/images.py`, `src/docbuilder/render/toc.py`, `src/docbuilder/templates/loader.py`, `src/docbuilder/cli.py`, `src/docbuilder/render/pptx.py`, `pyproject.toml`
- **Verification:** `uv run rtk mypy src` passes; `pytest` passes.
- **Committed in:** `e34b210` (Task 3)

**3. [Test harness] Integration tests could not import shared fixtures because `tests` was not a package**
- **Found during:** First integration test run.
- **Issue:** `ModuleNotFoundError: No module named 'tests'`.
- **Fix:** Added `tests/__init__.py` and `pythonpath = ["src", "."]` to pytest config.
- **Files modified:** `tests/__init__.py`, `pyproject.toml`
- **Verification:** `pytest tests/integration` passes.
- **Committed in:** `e34b210` (Task 3)

---

**Total deviations:** 3 auto-fixed (1 correctness, 1 quality, 1 test harness)
**Impact on plan:** All fixes were necessary for correctness or testability. No scope creep.

## Issues Encountered

- `python-pptx` does not expose a high-level hyperlink API; resolved by writing `hlinkClick` XML directly.
- PPTX TOC link resolution must be deferred until after all slides are created; implemented link-last wiring.
- `mypy` strict mode requires careful handling of python-docx types; used `Any` and targeted ignores for OOXML internals.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- MVP is complete and shippable.
- Phase 2 can focus on enhancements such as PDF export, image optimization, or additional templates.
- No blockers.

---
*Phase: 01-foundation-mvp*
*Completed: 2026-07-19*
