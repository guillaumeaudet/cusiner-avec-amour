---
slug: set-simple-default-remove-fold
status: resolved
trigger: "this is what the powerpoint looks like : [Image 1] not good"
created: "2026-07-20"
updated: "2026-07-20"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: set-simple-default-remove-fold

## Symptoms

- **Expected behavior:** All recipes should render with the reference layout (title top-left, image top-right, centered headings, two-column ingredients, numbered preparation steps).
- **Actual behavior:** Recipe `Vinaigrette de tous les jours` was assigned `image-top` template and produced a layout with image at top-left, title centered, single-column ingredients, and bullet-style preparation steps.
- **Error messages:** None.
- **Timeline:** New issue after previous fix to `simple` template.
- **Reproduction:** `uv run docbuilder build`

## Current Focus

- **hypothesis:** The `simple` template matches the reference layout, but it is not the default template. `docbuilder.toml` and the code default still select `image-top`, and folder-level overrides assign other templates to most recipes.
- **test:** Change default template to `simple` and remove folder overrides; rerun build.
- **expecting:** All recipes default to `simple` and render with the reference layout.
- **next_action:** update config default and docbuilder.toml
- **reasoning_checkpoint:** null

## Evidence

## Eliminated

## Resolution
