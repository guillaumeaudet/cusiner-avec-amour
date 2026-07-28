---
quick_id: 20260728-margin-controls
date: 2026-07-28
description: Add per-side margin controls to templates for PPTX and HTML output
---

# Quick Task: Add per-side margin controls to templates

## Goal

Allow each template to declare per-side margins (top, bottom, left, right) that are applied to both the PPTX slide content box and the HTML preview page.

## Plan

1. Add a `Margins` Pydantic model to `TemplateManifest` with default 0.75" on each side.
2. Update all built-in `template.json` files to declare template-specific margins.
3. Update the template loader to curry declared margins into renderer callables (backward-compatible with older templates that do not accept `margins`).
4. Refactor PPTX renderers to lay out content inside the margin-defined content box.
5. Refactor HTML renderers to pass margins to `_layout.html.j2`, which injects the per-template padding and `@page` margin.
6. Add unit + integration tests for margin parsing, HTML output, and PPTX shape positions.

## Verification

- `pytest` passes (84 tests).
- Built-in templates render with the declared margins.
- User templates can override margins and both HTML and PPTX paths respect them.
