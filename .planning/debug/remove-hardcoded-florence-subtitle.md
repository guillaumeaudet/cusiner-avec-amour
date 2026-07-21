---
slug: remove-hardcoded-florence-subtitle
status: resolved
trigger: "in the ppts version the words RECETTE DE FLORENCE are visible in all receipes"
created: "2026-07-20"
updated: "2026-07-20"
goal: find_and_fix
tdd_mode: false
---

# Debug Session: remove-hardcoded-florence-subtitle

## Symptoms

- **Expected behavior:** The `simple` PPTX template should not show a hardcoded "RECETTE DE FLORENCE" subtitle on every recipe.
- **Actual behavior:** Every recipe slide shows "RECETTE DE FLORENCE" as the subtitle.
- **Error messages:** None.
- **Timeline:** Present since the simple template was rewritten to the reference layout.
- **Reproduction:** `uv run docbuilder build`, open generated PPTX.

## Current Focus

- **hypothesis:** `simple/render_pptx.py` hardcodes the subtitle text "RECETTE DE FLORENCE"; the HTML renderer does the same.
- **test:** Inspect the simple template renderers and replace the hardcoded subtitle with either the source subtitle (e.g., "RECETTE DE CAROLE") or omit it.
- **expecting:** No hardcoded Florence subtitle; actual source subtitle used if available, otherwise no subtitle box.
- **next_action:** inspect and update simple renderers
- **reasoning_checkpoint:** null

## Evidence

- `src/docbuilder/templates/_builtins/simple/render_pptx.py` line 103 hardcoded `"RECETTE DE FLORENCE"` in the subtitle text box.
- `src/docbuilder/templates/_builtins/simple/render_html.py` line 83 hardcoded `<p class="recipe-subtitle">RECETTE DE FLORENCE</p>`.
- Both renderers had de-duplication logic filtering out any intro paragraph whose accent-folded text equaled `"recette de florence"`, which prevented the real source subtitle from appearing when it happened to match that name.
- Real recipe documents contain source subtitles such as `RECETTE DE CAROLE`, `RECETTE DE GUILLAUME`, `RECETTE DE MA GRANDE AMIE SUZANNE`, and occasionally `RECETTE DE FLORENCE`.

## Eliminated

- Not a parsing issue: the parser correctly preserves body/intro paragraphs.
- Not a template assignment issue: recipes are correctly assigned to the `simple` template.

## Resolution

- **root_cause:** The `simple` template renderers rendered a literal `"RECETTE DE FLORENCE"` subtitle on every recipe, and the de-duplication filter only removed exact matches of that same string, discarding genuine source subtitles when they matched it.
- **fix:**
  1. `render_pptx.py`: replaced the hardcoded subtitle with a scan for the first body/intro paragraph matching `^RECETTE DE\b` (case- and accent-insensitive). When found, the paragraph text is rendered as the subtitle and excluded from the intro section. When not found, the subtitle box is omitted and the intro box is shifted up.
  2. `render_html.py`: same source-subtitle detection; the subtitle element is only emitted when a source subtitle exists.
  3. Removed the old `"recette de florence"` hardcoded de-duplication filter in both renderers.
  4. Updated integration tests to cover recipes with and without source subtitles, and to assert no hardcoded "RECETTE DE FLORENCE" appears when the source does not contain it.
- **verification:**
  - `uv run rtk pytest -v` → 60 passed.
  - `uv run docbuilder build --config docbuilder.toml` → build succeeded.
  - Inspected generated HTML and PPTX: subtitles now reflect source text (e.g., `RECETTE DE CAROLE`, `RECETTE DE MA GRANDE AMIE SUZANNE`), and only recipes whose source actually says `RECETTE DE FLORENCE` show that text.
