---
slug: layout-bruschetta-mangue
status: resolved
trigger: "Layout issues in output for 'Bruschetta à la Mangue.docx' compared to original document"
created: "2026-07-21"
updated: "2026-07-21"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: layout-bruschetta-mangue

## Symptoms

- **Expected behavior:** The generated slide/HTML for *Bruschetta à la Mangue* should match the original .docx layout: large coral/salmon title, blue subtitle below the title (not overlapping), generous horizontal margins, larger hero image on the right, and two-column ingredients section.
- **Actual behavior:**
  1. The hero image is too small in the output compared to the original.
  2. Margins/content are too close to the slide sides in the PPTX output — the original has more generous margins.
  3. The subtitle "RECETTE DE MA GRANDE AMIE SUZANNE" overlaps the title "Bruschetta à la Mangue".
- **Error messages:** None.
- **Timeline:** Reported during layout iteration on this recipe.
- **Reproduction:** Build the project with the recipe file for *Bruschetta à la Mangue* using the `simple` template.

## Current Focus

- **hypothesis:** The `simple` template's layout constants (image dimensions, content margins, title/subtitle vertical positioning) are hard-coded or too aggressive for this recipe, causing overlap, cramped margins, and an undersized image.
- **test:** Adjust the PPTX and HTML layout constants and colours to match the source document.
- **expecting:** Image size increased, horizontal margins widened, subtitle moved below the title with no overlap in both PPTX and HTML outputs.
- **next_action:** Update the debug file Resolution section and return summary.
- **reasoning_checkpoint:** null

## Evidence

- Source `.docx` has title style `Title` (no explicit RGB, uses coral/salmon theme colour), subtitle text `RECETTE DE MA GRANDE AMIE SUZANNE` with RGB `6D9EEB` (blue) and the `Ingrédients` heading with RGB `F75D5D` (coral/salmon).
- Before the fix, the PPTX slide for *Bruschetta à la Mangue* had the title at `left=0.50 top=0.50 w=3.80 h=0.70` and the subtitle at `top=1.20`, i.e. the subtitle box started at the exact bottom edge of the title box, leaving no room for the 28 pt title to wrap.
- Before the fix, the hero image was rendered at `2.50" x 2.50"` and the slide margin was only `0.50"`.
- The `simple` template hard-coded title/heading colour to `#D81B60` (pink/magenta) and subtitle colour to `#43A047` (green), which do not match the source document.

## Eliminated

- Not a parsing issue: the title, subtitle, intro, ingredients, and steps are all correctly identified.
- Not a template assignment issue: the recipe is correctly assigned to the `simple` template.

## Resolution

- **root_cause:** The `simple` template's layout constants used a `0.50"` slide margin, a `3.80"` left column, a `2.50"` maximum image height, and placed the subtitle box flush against the title box. The accent colours were also hard-coded to pink/magenta and green instead of the source's coral/salmon and blue.
- **fix:**
  1. In `src/docbuilder/templates/_builtins/simple/render_pptx.py`:
     - Increased slide margin from `0.50"` to `0.75"`, reduced left column width from `3.80"` to `3.30"`, and increased maximum image height from `2.50"` to `3.00"`. The right column x is now `4.25"` and the image renders at `3.00" x 3.00"` for this recipe.
     - Increased the title box height from `0.70"` to `1.00"`, moved the subtitle from `top=1.20"` to `top=1.85"`, and moved the intro from `top=1.75"` to `top=2.25"` to guarantee a clear gap below the title.
     - Moved the `Ingrédients` heading from `top=3.00"` to `top=3.40"` and the `Préparation` heading from `top=5.55"` to `top=5.95"` to keep the sections clear of the intro.
     - Updated accent colours to `#F75D5D` (coral/salmon) for title/headings and `#6D9EEB` (blue) for the subtitle.
  2. In `src/docbuilder/templates/_builtins/simple/render_html.py`:
     - Updated the accent colours to `#F75D5D` and `#6D9EEB`.
  3. In `src/docbuilder/render/chrome/static/book.css`:
     - Updated the CSS variables to `#F75D5D` and `#6D9EEB`.
     - Increased the hero image from `40%` width / `2.2in` max-height to `45%` width / `3.0in` max-height.
- **verification:**
  - `uv run pytest -v` → 60 passed.
  - `uv run docbuilder build --config docbuilder.toml` → build succeeded.
  - Inspected generated PPTX for *Bruschetta à la Mangue*: title at `top=0.75" h=1.00" color=F75D5D`, subtitle at `top=1.85" color=6D9EEB`, hero image at `3.00" x 3.00"`, and no overlap between title/subtitle.
  - Inspected generated HTML: subtitle renders as `<p class="recipe-subtitle">` with the blue CSS variable, and the hero image uses the larger `45% / 3.0in` CSS sizing.
