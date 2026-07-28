---
status: complete
quick_id: 20260728-margin-controls
---

# Quick Task Summary

## Completed

- Added `Margins` model to `src/docbuilder/templates/manifest.py`.
- Updated all built-in `template.json` files to declare per-side margins.
- Updated `src/docbuilder/templates/loader.py` to inject margins into renderer signatures while remaining backward-compatible with older templates.
- Refactored PPTX renderers for `simple`, `image-left`, `image-top`, `two-column`, and `cover` to lay out content inside the margin box.
- Refactored HTML renderers for all built-in templates to pass margins to `_layout.html.j2`.
- Updated `_layout.html.j2` to emit per-template `padding` and `@page` margin CSS.
- Removed hardcoded margin rules from `book.css` so templates control margins.
- Added `tests/unit/test_template_margins.py` and extended HTML/PPTX integration tests.

## Verification

- `pytest`: 84 passed.
- `ruff` on changed Python files: clean.
- `mypy`: new code passes; pre-existing `test_build_pptx.py` typing issues unchanged.

## Commit

See git log for the quick-task commit.
