---
slug: layout-bruschetta-overlap
status: resolved
trigger: "After enlarging the hero image for the simple template, the Bruschetta à la Mangue layout overlaps: subtitle overflows/touches title, and the Ingrédients section starts too high."
created: "2026-07-21"
updated: "2026-07-21"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: layout-bruschetta-overlap

## Symptoms

- **Expected behavior:** The generated PPTX and HTML for *Bruschetta à la Mangue* should keep the long subtitle "RECETTE DE MA GRANDE AMIE SUZANNE" on one or two lines without overlapping the title or the intro text. The "Ingrédients" section should start clearly below the enlarged hero image and the intro paragraph.
- **Actual behavior:**
  1. The subtitle text overlaps the title / does not wrap onto a second line when it is too long.
  2. The "Ingrédients" section starts too high and overlaps with the hero image and the intro text.
- **Error messages:** None.
- **Timeline:** Reported after the previous `layout-bruschetta-mangue` fix enlarged the hero image.
- **Reproduction:** Build the project with the recipe file for *Bruschetta à la Mangue* using the `simple` template and inspect the generated PPTX and HTML.

## Current Focus

- **hypothesis:** The `simple` template's subtitle text box is too short and does not enable word wrap, so long subtitles overflow. The ingredients section y-position and the intro box were sized for the previous smaller image and shorter subtitle, so the enlarged image now pushes content into the ingredients area.
- **test:** Increase the subtitle text box height and enable word wrap, lower the ingredients section, and adjust the intro/ingredients/steps vertical spacing to clear the enlarged image.
- **expecting:** Subtitle wraps onto two lines without overflow; "Ingrédients" heading starts below the image and intro text in both PPTX and HTML.
- **next_action:** Update the debug file Resolution section and return summary.
- **reasoning_checkpoint:** null

## Evidence

- PPTX slide for *Bruschetta à la Mangue* before fix:
  - Title box: `top=0.75" h=1.00"` (bottom=1.75").
  - Subtitle box: `top=1.85" h=0.35"` (bottom=2.20"), `word_wrap=False`.
  - Hero image: `top=0.75" h=3.00"` (bottom=3.75").
  - Intro box: `top=2.25" h=1.10"` (bottom=3.35").
  - "Ingrédients" heading: `top=3.40"` — overlaps the image by 0.35".
  - "Préparation" heading: `top=5.95"`.
- HTML output uses a `<p class="recipe-subtitle">` in a flex header; the first section heading had only the default `1rem` top margin, which looked tight below the enlarged 3.0in hero image.

## Eliminated

- Not a parsing issue: title, subtitle, intro, ingredients, and steps are correctly extracted.
- Not a template assignment issue: the recipe uses the `simple` template as expected.
- Not a colour issue: title and subtitle colours already match the source document from the previous fix.

## Resolution

- **root_cause:** The previous `layout-bruschetta-mangue` fix enlarged the hero image to 3.0" and shifted the subtitle to `top=1.85"`, but the subtitle box height stayed at 0.35" and `word_wrap` was disabled, so the long uppercase subtitle overflowed. The "Ingrédients" heading remained at `top=3.40"`, which is above the enlarged image's bottom at 3.75", causing overlap. The dependent "Préparation" heading also needed to move down to keep vertical rhythm.
- **fix:**
  1. In `src/docbuilder/templates/_builtins/simple/render_pptx.py`:
     - Increased subtitle box height from `0.35"` to `0.70"`.
     - Enabled `word_wrap` on the subtitle text frame and set `auto_size = MSO_AUTO_SIZE.NONE` so the long subtitle wraps to two lines without expanding into the intro.
     - Moved the intro paragraph down: `intro_y = 2.65"` when a subtitle is present (was `2.25"`).
     - Moved "Ingrédients" heading down from `3.40"` to `3.85"` to clear the 3.0" hero image.
     - Moved "Préparation" heading down from `5.95"` to `6.30"` to maintain spacing after the ingredients list.
  2. In `src/docbuilder/render/chrome/static/book.css`:
     - Added `.recipe-intro + .recipe-section-heading { margin-top: 1.5rem; }` so the first "Ingrédients" heading in HTML has extra clearance below the intro and hero image.
- **verification:**
  - `uv run pytest -v` → 60 passed.
  - `uv run docbuilder build --config docbuilder.toml` → build succeeded.
  - Inspected generated PPTX for *Bruschetta à la Mangue*: subtitle box `top=1.85" h=0.70" word_wrap=True auto_size=NONE`; image bottom=3.75"; "Ingrédients" heading top=3.85"; "Préparation" heading top=6.30" — no overlap between title/subtitle/image/ingredients.
  - Inspected generated HTML: subtitle wraps naturally in the browser; the first `.recipe-section-heading` after `.recipe-intro` now has `margin-top: 1.5rem` for extra clearance.
