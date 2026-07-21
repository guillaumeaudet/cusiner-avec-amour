---
slug: layout-potage-exotique-carottes
status: resolved
trigger: "Layout issue in output for 'Potage exotique aux carottes.docx' compared to original document"
created: "2026-07-21"
updated: "2026-07-21"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: layout-potage-exotique-carottes

## Symptoms

- **Expected behavior:** The generated slide/HTML for *Potage exotique aux carottes* should match the original .docx layout (title, subtitle, hero image, intro, ingredients, preparation).
- **Actual behavior:** The source attribution line was rendered inside the intro block instead of as the green subtitle, and several empty paragraphs from the source were reproduced as blank lines in the output.
- **Error messages:** None.
- **Timeline:** First reported during layout iteration on this recipe.
- **Reproduction:** `uv run docbuilder build` with `data/Recettes/Soupes/Potage exotique aux carottes.docx`.

## Current Focus

- **hypothesis:** The simple template's subtitle detector only recognized `RECETTE DE ...`; this recipe uses `RECETTE CRÉE PAR MA GRANDE AMIE SUZANNE`, so it was missed and rendered as intro text. Empty source paragraphs also leaked into the intro as blank lines.
- **test:** Broaden subtitle detection in the simple HTML/PPTX renderers and filter empty body paragraphs from the intro.
- **expecting:** The attribution line appears as the green subtitle in both HTML and PPTX, empty source paragraphs are removed, and the intro area is tighter.
- **next_action:** Confirm with the user whether any additional visual adjustments remain.
- **reasoning_checkpoint:** null

## Evidence

- Source `.docx` has paragraph 1: `RECETTE CRÉE PAR MA GRANDE AMIE SUZANNE` (style normal, bold/blue in source).
- Before the fix, generated HTML intro included that paragraph as a `<p>` instead of `<p class="recipe-subtitle">`.
- Before the fix, generated PPTX slide had the attribution line in the intro text box at `top=1.30`, not in a separate subtitle box at `top=1.20`.
- Source `.docx` contains four empty paragraphs between the intro text and the `Ingrédients` heading; these were reproduced as empty `<p>` tags / blank lines in the intro area.
- Other recipes in the corpus use similar source attributions: `RECETTE DE ...`, `RECETTE INSPIRÉE DE ...`, `RECETTE CRÉE PAR ...`.

## Eliminated

- Not a template assignment issue: `Potage exotique aux carottes` is correctly assigned to the `simple` template.
- Not a title/section parsing issue: title, `Ingrédients`, and `Préparation` are correctly identified.

## Resolution

- **root_cause:** The `simple` template's source-subtitle detector was hard-coded to `RECETTE DE ...`. The recipe *Potage exotique aux carottes* uses `RECETTE CRÉE PAR ...`, so the attribution was treated as regular intro text. In addition, empty body paragraphs from the source were passed through unchanged, adding unwanted blank lines in the intro.
- **fix:**
  1. Updated `_is_source_subtitle_text` in both `simple/render_pptx.py` and `simple/render_html.py` to recognize the common source-attribution prefixes used in the corpus: `RECETTE DE ...`, `RECETTE CRÉE(E) PAR ...`, `RECETTE INSPIRÉE DE ...`, `RECETTE FAITE PAR ...`, and `RECETTE PAR ...`.
  2. Added `_is_empty_text_block` helper in both renderers and filtered empty text blocks out of the intro and notes areas.
- **verification:**
  - `uv run rtk pytest -v` → 60 passed.
  - `uv run docbuilder build --config docbuilder.toml` → build succeeded.
  - Inspected generated HTML for *Potage exotique aux carottes*: the attribution now renders as `<p class="recipe-subtitle">RECETTE CRÉE PAR MA GRANDE AMIE SUZANNE</p>`, and the intro no longer contains empty paragraphs.
  - Inspected generated PPTX: the attribution is now in the dedicated subtitle text box at `top=1.20`, and the intro box at `top=1.75` contains only the real intro text.
  - Verified that recipes using `RECETTE INSPIRÉE DE ...` (e.g., *Tourtière ou pâté à la viande*, *Pâté au saumon*) are also correctly handled as subtitles.

(End of file)
