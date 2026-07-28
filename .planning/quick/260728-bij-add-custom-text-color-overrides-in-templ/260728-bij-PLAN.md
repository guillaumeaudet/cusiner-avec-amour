---
phase: quick
plan: 260728-bij
type: execute
wave: 1
depends_on: []
files_modified:
  - src/docbuilder/config.py
  - src/docbuilder/render/style.py
  - src/docbuilder/templates/_builtins/simple/render_pptx.py
  - src/docbuilder/templates/_builtins/simple/render_html.py
  - tests/unit/test_config.py
  - tests/unit/test_style.py
autonomous: true
requirements: []

must_haves:
  truths:
    - "Users can add [[text_color_overrides]] entries to docbuilder.toml with pattern + color fields"
    - "When a subtitle block's text matches a configured pattern (substring, case-insensitive), the subtitle renders in the specified color in PPTX"
    - "When a subtitle block's text matches a configured pattern, the subtitle renders in the specified color in HTML (inline style)"
    - "Builds without any [[text_color_overrides]] entries are unaffected — default subtitle styling is unchanged"
    - "Pattern matching is substring-based and accent/case-insensitive (using existing fold_accent)"
  artifacts:
    - src/docbuilder/config.py (TextColorOverride Pydantic model + Config.text_color_overrides field)
    - src/docbuilder/render/style.py (resolve_text_color helper on StyleSet)
    - src/docbuilder/templates/_builtins/simple/render_pptx.py (apply override color to subtitle paragraph)
    - src/docbuilder/templates/_builtins/simple/render_html.py (emit inline style on subtitle when override matches)
    - tests/unit/test_config.py (TOML round-trip test for [[text_color_overrides]])
    - tests/unit/test_style.py (resolve_text_color unit tests)
  key_links:
    - "Config.text_color_overrides flows into BuildContext.config → renderers read ctx.config.text_color_overrides"
    - "fold_accent from ir.section_role is used for accent-insensitive matching in both renderers (already imported in render_pptx.py and render_html.py)"
---

<objective>
Add a configurable [[text_color_overrides]] table to docbuilder.toml that lets users assign
a specific hex color to subtitle text matching a given pattern (substring, case- and
accent-insensitive). The feature targets the "source subtitle" line (e.g. "RECETTE DE MA
GRANDE AMIE SUZANNE") already detected and rendered by both the simple PPTX and HTML
renderers. No change to default behavior when no overrides are configured.

Purpose: Let cookbook authors distinguish provenance attributions visually without editing
template Python files.
Output: TextColorOverride config model, StyleSet.resolve_text_color helper, override applied
in simple/render_pptx.py and simple/render_html.py, unit tests covering config parsing and
style resolution.
</objective>

<execution_context>
@/Users/guillaumeaudet/perso/docbuilder/.opencode/gsd-core/workflows/execute-plan.md
@/Users/guillaumeaudet/perso/docbuilder/.opencode/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/STATE.md
@src/docbuilder/config.py
@src/docbuilder/render/style.py
@src/docbuilder/templates/_builtins/simple/render_pptx.py
@src/docbuilder/templates/_builtins/simple/render_html.py
@tests/unit/test_config.py
@tests/unit/test_style.py
</context>

<tasks>

<task type="tracer" tdd="true">
  <name>Task 1: Config model + StyleSet helper + PPTX subtitle color override</name>
  <files>
    src/docbuilder/config.py,
    src/docbuilder/render/style.py,
    src/docbuilder/templates/_builtins/simple/render_pptx.py,
    tests/unit/test_config.py,
    tests/unit/test_style.py
  </files>
  <behavior>
    - TextColorOverride(pattern: str, color: str) is a Pydantic BaseModel in config.py
    - Config.text_color_overrides: list[TextColorOverride] = [] (default empty → no-op)
    - load_docbuilder_toml with [[text_color_overrides]] entries round-trips correctly
    - StyleSet.resolve_text_color(text, overrides) returns the first matching override color
      or None when no override matches
    - Matching is: fold_accent(text).lower() contains fold_accent(pattern).lower()
    - render_pptx simple: when subtitle_text is present, call
      ctx.style_set.resolve_text_color(subtitle_text, ctx.config.text_color_overrides);
      if a color is returned, override the subtitle paragraph's font color after
      apply_to_paragraph via RGBColor.from_string on the resolved hex (strip leading #)
    - No-override path: subtitle rendered exactly as before (section_heading token color)
  </behavior>
  <action>
    1. In config.py, add after the StyleToken class:

       class TextColorOverride(BaseModel):
           """A pattern→color rule for subtitle text matching."""
           pattern: str
           color: str  # CSS hex color, e.g. "#3A7CA5"

       Then add to Config:
           text_color_overrides: list[TextColorOverride] = Field(default_factory=list)

    2. In render/style.py, add a method to StyleSet:

       def resolve_text_color(
           self,
           text: str,
           overrides: list,  # list[TextColorOverride] — avoid circular import; duck-typed
       ) -> str | None:
           """Return the first override color whose pattern substring-matches text.

           Matching is accent- and case-insensitive using fold_accent from
           docbuilder.ir.section_role. Returns None when no override matches.
           """
           from docbuilder.ir.section_role import fold_accent
           needle_text = fold_accent(text).lower()
           for ov in overrides:
               if fold_accent(ov.pattern).lower() in needle_text:
                   return ov.color
           return None

    3. In templates/_builtins/simple/render_pptx.py, after the
       ctx.style_set.apply_to_paragraph(subtitle_p, "section_heading", template="simple")
       call in the subtitle block, add:

           override_color = ctx.style_set.resolve_text_color(
               subtitle_text, ctx.config.text_color_overrides
           )
           if override_color:
               try:
                   subtitle_p.font.color.rgb = RGBColor.from_string(
                       override_color.lstrip("#")
                   )
               except Exception:
                   pass

       Note: `subtitle_p` is the paragraph-level font object already assigned above in that
       block. The `RGBColor` import is already present at the top of render/style.py but NOT
       in render_pptx.py; add `from pptx.dml.color import RGBColor` to the imports in
       render_pptx.py.

    4. Tests (write RED first, then implement):
       - test_config.py: add test_text_color_overrides_round_trip that writes a TOML with
         two [[text_color_overrides]] entries, loads it, and asserts
         len(config.text_color_overrides) == 2, entries have correct pattern and color fields.
       - test_style.py: add test_resolve_text_color_match and
         test_resolve_text_color_no_match:
           * match: StyleSet(...).resolve_text_color("RECETTE DE SUZANNE", [TextColorOverride(pattern="suzanne", color="#3A7CA5")]) == "#3A7CA5"
           * no-match: resolve_text_color("RECETTE DE CAROLE", [TextColorOverride(pattern="suzanne", color="#3A7CA5")]) is None
           * accent-insensitive: resolve_text_color("RECETTE DE HÉLÉNE", [TextColorOverride(pattern="helene", color="#FF0000")]) == "#FF0000"
  </action>
  <verify>
    <automated>cd /Users/guillaumeaudet/perso/docbuilder && uv run pytest tests/unit/test_config.py tests/unit/test_style.py -x -q 2>&1 | tail -20</automated>
  </verify>
  <done>
    - TextColorOverride model exists in config.py with pattern and color fields
    - Config.text_color_overrides defaults to empty list
    - TOML with [[text_color_overrides]] parses correctly
    - StyleSet.resolve_text_color returns the correct color on match and None on no-match
    - simple/render_pptx.py applies override color to the subtitle paragraph font when a match exists
    - All new unit tests pass; full test suite still passes
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: HTML subtitle color override + full test run</name>
  <files>
    src/docbuilder/templates/_builtins/simple/render_html.py,
    tests/unit/test_style.py
  </files>
  <behavior>
    - When subtitle_text matches a text_color_overrides entry, the rendered subtitle HTML
      tag gets an inline style="color: {hex};" attribute
    - When no override matches, the subtitle tag is rendered exactly as before (no inline style)
    - The existing .recipe-subtitle CSS class is preserved regardless
  </behavior>
  <action>
    In templates/_builtins/simple/render_html.py, locate the subtitle_html assignment:

        subtitle_html = (
            f'<p class="recipe-subtitle">{html.escape(subtitle_text)}</p>'
            if subtitle_text
            else ""
        )

    Replace with:

        if subtitle_text:
            override_color = ctx.style_set.resolve_text_color(
                subtitle_text, ctx.config.text_color_overrides
            )
            style_attr = f' style="color: {html.escape(override_color)};"' if override_color else ""
            subtitle_html = f'<p class="recipe-subtitle"{style_attr}>{html.escape(subtitle_text)}</p>'
        else:
            subtitle_html = ""

    Add a test in test_style.py named test_resolve_text_color_first_match_wins that
    verifies when two overrides both match, the first one in the list wins.
  </action>
  <verify>
    <automated>cd /Users/guillaumeaudet/perso/docbuilder && uv run pytest -x -q 2>&1 | tail -20</automated>
  </verify>
  <done>
    - HTML subtitle tag carries inline color style when an override matches
    - No inline style attribute when no override matches (output identical to current)
    - First-match-wins behavior is tested
    - Full test suite (unit + integration) passes with no regressions
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| toml file → config parser | User-supplied pattern strings enter the system here |
| pattern → HTML output | Matched color value is interpolated into HTML inline styles |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-bij-01 | Tampering | subtitle_html inline style | low | accept | color value is passed through html.escape() before interpolation; only the color field is injected, not the pattern; worst case is broken CSS, not XSS |
| T-bij-02 | Information Disclosure | text_color_overrides in toml | low | accept | local-only CLI; config file is user-owned; no network exposure |
| T-bij-03 | Denial of Service | regex-free substring match on every subtitle | low | accept | matching is a plain `in` check on fold_accent strings; O(n*m) where n=len(overrides), m=len(text); no regex engine, no pathological input |
</threat_model>

<verification>
1. `uv run pytest tests/unit/test_config.py tests/unit/test_style.py -x -q` — all new unit tests pass
2. `uv run pytest -x -q` — full test suite passes with no regressions
3. Manual smoke: add to docbuilder.toml:
   ```toml
   [[text_color_overrides]]
   pattern = "suzanne"
   color   = "#3A7CA5"
   ```
   Run `docbuilder build`; open HTML preview and verify the "RECETTE DE SUZANNE" subtitle renders in blue. Recipes without a matching subtitle are unaffected.
</verification>

<success_criteria>
- `TextColorOverride` model in config.py, `Config.text_color_overrides` defaults to `[]`
- `StyleSet.resolve_text_color(text, overrides)` returns first matching color or None; accent/case-insensitive; first-match-wins
- simple/render_pptx.py: subtitle font color overridden via RGBColor when a match exists
- simple/render_html.py: subtitle `<p>` tag gets `style="color: #hex;"` when a match exists; html.escape applied to color value
- No behavior change when `text_color_overrides` is empty (default)
- All unit tests pass; no integration test regressions
</success_criteria>

<output>
Create `.planning/quick/260728-bij-add-custom-text-color-overrides-in-templ/260728-bij-SUMMARY.md` when done
</output>
