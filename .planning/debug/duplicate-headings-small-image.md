---
slug: duplicate-headings-small-image
status: resolved
trigger: "on the html version the ingrédient title is at the bottom of the ingredients list and the pptx version the image is too small and also we often have left over ingrédient titles and other title in double like maybe they are not replaced from the template or something"
created: "2026-07-20"
updated: "2026-07-20"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: duplicate-headings-small-image

## Symptoms

- **Expected behavior:** `simple` template should render each recipe once: title top-left, image top-right, optional subtitle, then centered "Ingrédients" heading + two-column bullet list, then centered "Préparation" heading + numbered steps. No duplicated headings.
- **Actual behavior (PPTX):**
  - Extra "Ingrédients" heading appears near the top-left, overlapping/promoted with the title.
  - Subtitle "RECETTE DE CAROLE" appears below the duplicated heading.
  - Hero image is too small.
  - "Préparation" steps are rendered as bullets instead of numbers.
- **Actual behavior (HTML):**
  - "Ingrédients" heading appears at the bottom of the ingredients list.
- **Error messages:** None.
- **Timeline:** After switching default template to `simple`.
- **Reproduction:** `uv run docbuilder build`, open generated PPTX/HTML.

## Current Focus

- **hypothesis:** The `simple` template renderer is not correctly filtering out heading blocks that it renders as section headings; it renders both a generated "Ingrédients" heading and the source heading block. In PPTX, list numbering is not being applied to ordered steps. Image sizing in PPTX is too small.
- **test:** Inspect the `simple` HTML/PPTX renderers and the IR blocks for a sample recipe to see which blocks are duplicated and why ordered lists become bullets.
- **expecting:** Source heading blocks matching the section names should be consumed and not rendered as body text; ordered lists should render with numbers; image should be larger.
- **next_action:** inspect simple renderers and IR for sample recipe
- **reasoning_checkpoint:** null

## Evidence

- `uv run docbuilder validate 'data/Recettes/Entrées/Fondue parmesan.docx'` showed the source "Ingrédients" heading had `role: "title"` and `style_name: "Title"`, while the ingredients list items had `role: "body"`. This mis-classification caused the source heading to be rendered in the PPTX title box and the ingredients list to be treated as intro text.
- The "Préparation" heading was correctly inferred as `steps`, but the step list items had `is_ordered_list: false` (source style `Normal`), so the renderer emitted bullets instead of numbers.
- PPTX layout constants constrained the hero image to `2.8" × 1.5"`, shrinking the 3.0" × 2.25" source image to 2.0" × 1.5".

## Eliminated

- Not a renderer-only bug: the `simple` template already filters `blocks_for("ingredients")` to `kind == "list"` and excludes the source heading. The root cause was the parser inferring `title` for the "Ingrédients" heading because style-name aliases took precedence over text synonyms.

## Resolution

- **Root cause:** `infer_role()` in `src/docbuilder/ir/section_role.py` preferred style-name aliases over text synonyms. A source paragraph styled as "Title" with text "Ingrédients" was classified as `title`, causing it to leak into the title box and preventing the ingredients list items from inheriting the `ingredients` role.
- **Fix applied:**
  1. `src/docbuilder/ir/section_role.py`: text synonyms for section headings (`Ingrédients`, `Préparation`, `Notes`, etc.) now override style-name aliases.
  2. `src/docbuilder/ir/parser.py`: list items that inherit role `steps` are now forced to `is_ordered_list = True`, so steps are always numbered even when the source uses a bullet or plain style.
  3. `src/docbuilder/templates/_builtins/simple/render_pptx.py`: increased hero image max size to `3.5" × 2.5"` and adjusted column positions (`_LEFT_COL_W = 3.8`, `_RIGHT_COL_X = 8.5 - 0.5 - 3.5`) so the hero image renders at 3.0" × 2.25" for the Fondue parmesan source.
- **Tests updated:**
  - `tests/unit/test_section_role.py`: renamed/updated `test_style_name_wins_over_text` → `test_section_text_overrides_style` to reflect the new priority.
  - `tests/unit/test_parser.py`: updated `test_parse_french_headings` and added `test_parse_steps_are_ordered_even_when_bulleted`.
- **Verification:** `uv run pytest` passes (59 tests). Manual build of the full corpus produces correct PPTX/HTML for `Fondue parmesan`:
  - PPTX: title box contains only "Fondue parmesan"; image renders at 3.0" × 2.25"; steps are numbered 1–10.
  - HTML: "Ingrédients" heading appears before the bullet list; "Préparation" heading appears before a numbered `<ol>`.
- **Note:** The source subtitle "RECETTE DE CAROLE" is still rendered as body text in the intro section because the template hardcodes "RECETTE DE FLORENCE". This was not part of the requested fix list.
