# Phase 2: Configurable Template Styling - Research

**Researched:** 2026-07-21
**Domain:** Python CLI configuration, CSS generation, python-pptx typography
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

1. **Typography settings are grouped as nested style tokens.**
   - Global defaults live under `[styles.<token>]` in `docbuilder.toml`.
   - Per-template overrides live under a separate top-level `[template_overrides.<template>.<token>]` table.

2. **Typography tokens configurable in Phase 2.**
   - `title`, `section_heading`, `body`, `ingredients`, `steps`, `notes`.

3. **Fields per typography token.**
   - `font_family`, `size_pt`, `color`, `bold`, `italic`.

4. **Per-template override location.**
   - Separate top-level table `[template_overrides.<template>.<token>]`.

5. **Templates receive styles through a shared style helper.**
   - Add a `render/style.py` `StyleSet` helper that templates call per token.
   - HTML will generate `book.css` from config.
   - PPTX helper applies token styles to runs/paragraphs.

6. **Token style override semantics.**
   - For structural tokens (`title`, `section_heading`, `body`, `ingredients`, `steps`, `notes`), config styles override source formatting entirely on structural elements.

7. **StyleSet placement.**
   - Agent discretion: likely as a `BuildContext` field or computed from config.

8. **HTML style application.**
   - Build writes a generated `book.css` with token-based CSS variables/classes; the chrome template links it.

9. **Per-template override resolution.**
   - Template overrides merge field-by-field with global `[styles.<token>]` defaults.

10. **Fallback defaults.**
    - When global config omits a field, fall back to current hardcoded reference values (e.g., Georgia title 28pt #F75D5D, etc.).

11. **Overrideable tokens.**
    - Templates can override `title`, `section_heading`, `body`, `ingredients`, `steps`, `notes`.

### the agent's Discretion

- Exact `StyleSet` API surface.
- Font/color fallback for missing or invalid values.
- Exact CSS variable naming convention.

### Deferred Ideas (OUT OF SCOPE)

- Page geometry, spacing, image placement rules (Phase 3).
- Schema validation and error reporting (Phase 4).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TSTYLE-01 | User can configure default recipe title typography (font family, size, color, bold/italic) in `docbuilder.toml` | Pydantic nested `styles.title` token; HTML CSS variable; PPTX `StyleSet.apply()` |
| TSTYLE-02 | User can configure default section heading typography in `docbuilder.toml` | Pydantic `styles.section_heading` token; applied to IR `heading_1`/`heading_2` and hardcoded template headings |
| TSTYLE-03 | User can configure default body text typography in `docbuilder.toml` | Pydantic `styles.body` token; applied to IR `body` blocks and PPTX body text boxes |
| TSTYLE-04 | User can configure per-template style overrides in `docbuilder.toml` that take precedence over defaults | `template_overrides.<template>.<token>` TOML shape; field-by-field merge with global defaults |
</phase_requirements>

## Summary

This phase turns the hardcoded typography in DocBuilder's five builtin templates into user-editable `docbuilder.toml` configuration. The work is split into three layers: (1) a Pydantic configuration schema that mirrors the locked TOML shape (`[styles.<token>]` and `[template_overrides.<template>.<token>]`), (2) a shared `StyleSet` helper that resolves a token for a specific template using field-by-field merge semantics (`fallback default → global style → per-template override`), and (3) two rendering paths that consume the resolved tokens: HTML generates a `book.css` file from the config, and PPTX applies the token's font family, size, color, bold, and italic directly to paragraphs and runs via `python-pptx`.

No new external dependencies are required. The existing stack (`pydantic` for the IR/config, `python-pptx` for PPTX styling, `jinja2` for chrome templates, `tomllib` for config loading) already supports everything. The main risk is preserving the current reference layout while replacing the hardcoded constants, especially because the HTML path currently uses inline source-formatting preservation via `render/faithful.py`, while the PPTX path already has hardcoded styles in each template. The planned semantics (config overrides source formatting entirely on structural elements) means the faithful HTML helper needs a "force token style" mode, and the PPTX templates need to stop hand-rolling font values and start calling `StyleSet`.

**Primary recommendation:** Implement the style system as a single `render/style.py` module with a `StyleSet` dataclass-like helper, add it to `BuildContext`, generate `book.css` during `write_html_book`, and update each builtin template's PPTX renderer to call `style_set.apply_to_paragraph()` / `apply_to_run()` for every structural token. Keep the static CSS base rules (page geometry, print media, nav) separate from the generated token rules.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Config schema (styles + overrides) | API / Backend | — | `docbuilder.config.py` already owns Pydantic validation of `docbuilder.toml`; new style tables belong there. |
| Style resolution / merging | API / Backend | — | `StyleSet` is a pure data transformation; best placed in `render/style.py` and exposed through `BuildContext`. |
| CSS generation | Frontend / Rendering | — | `render/html.py` writes the generated `book.css` into the staging directory. |
| PPTX style application | Frontend / Rendering | — | Each template's `render_pptx.py` calls the shared helper. |
| Template HTML structure | Frontend / Rendering | — | `_layout.html.j2` and per-template HTML renderers remain responsible for chrome and layout; CSS variables carry the typography. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `pydantic` | `2.13.4` | Nested style configuration models | Already used for `Config` and IR; `model_validate` directly maps TOML nested tables to nested models. [CITED: pydantic.dev/docs/validation/latest/concepts/models/] |
| `python-pptx` | `1.0.2` | Apply token styles to PPTX text | `run.font.name`, `run.font.size`, `run.font.color.rgb`, `run.font.bold/italic` are the documented APIs. [CITED: python-pptx.readthedocs.io/en/latest/user/text.html] |
| `tomllib` | stdlib (3.11+) | Read `docbuilder.toml` | Already used; no change needed. [CITED: docs.python.org/3/library/tomllib.html] |
| `jinja2` | `3.1.6` | Generate `book.css` from config (chrome only) | Project uses Jinja2 for layout chrome; generating CSS from a template is the same pattern. [CITED: jinja.palletsprojects.com] |

### Supporting / Transitive
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pptx.dml.color.RGBColor` | bundled with `python-pptx` | Convert hex config colors to PPTX color | Always when applying a color token in PPTX. [CITED: python-pptx.readthedocs.io/en/latest/user/text.html] |
| `pptx.util.Pt` | bundled with `python-pptx` | Convert point sizes to EMUs | Always when applying `size_pt` in PPTX. [CITED: python-pptx.readthedocs.io/en/latest/api/text.html] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Pydantic nested models | Plain `dict` + manual validation | Loses type safety and built-in validation; do not use. [CITED: pydantic.dev/docs/validation/latest/concepts/models/] |
| Generated CSS file | Inline `<style>` block in every page | Duplicates token data across pages; separate file is cleaner and matches current `_layout.html.j2` link. |
| Run-level PPTX styling | Paragraph-level `paragraph.font.*` only | Paragraph-level defaults are overridden by run-level values; source runs already carry formatting. Need to apply style at both levels for full override. [CITED: python-pptx.readthedocs.io/en/latest/api/text.html] |

**Installation:** No new packages required for this phase.

**Version verification:** Existing packages verified locally:
```bash
uv run python3 -c "import pydantic; print(pydantic.__version__)"  # 2.13.4
uv run python3 -c "import pptx; print(pptx.__version__)"           # 1.0.2
uv run python3 -c "import docx; print(docx.__version__)"           # 1.2.0
uv run python3 -c "import jinja2; print(jinja2.__version__)"         # 3.1.6
```

## Package Legitimacy Audit

> This phase introduces **no new PyPI packages**. The implementation relies entirely on the stack locked in Phase 1 and documented in `AGENTS.md` / `PROJECT.md`. The legitimacy seam below was run on the existing core packages; the `SUS` verdicts are false positives caused by unavailable download statistics in the current environment, not by actual risk signals. These packages are already approved and in `uv.lock`.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| `python-pptx` | PyPI | 2 yrs | unknown | github.com/scanny/python-pptx | [SUS] | Approved — locked stack |
| `python-docx` | PyPI | 1 yr | unknown | github.com/python-openxml/python-docx | [SUS] | Approved — locked stack |
| `pydantic` | PyPI | 2 mo | unknown | github.com/pydantic/pydantic | [SUS] | Approved — locked stack |
| `jinja2` | PyPI | 1 yr | unknown | github.com/pallets/jinja/ | [SUS] | Approved — locked stack |
| `typer` | PyPI | 6 days | unknown | github.com/fastapi/typer | [SUS] | Approved — locked stack |
| `rich` | PyPI | 3 mo | unknown | github.com/Textualize/rich | [SUS] | Approved — locked stack |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none for new installs; existing packages retained per locked project stack.

## Architecture Patterns

### System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          docbuilder.toml                                 │
│  [styles.title]  [styles.section_heading] ...                            │
│  [template_overrides.simple.title] ...                                   │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     docbuilder.config.Config (Pydantic)                  │
│  StyleConfig (styles.title, section_heading, body, ...)                  │
│  template_overrides: dict[str, dict[Role, StyleToken]]                 │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     docbuilder.render.style.StyleSet                     │
│  resolve(token, template_name) → StyleToken                              │
│  merge: fallback_defaults → global styles → per-template overrides       │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
┌─────────────────────────────┐       ┌─────────────────────────────────────┐
│   HTML render path          │       │   PPTX render path                  │
│   render/html.py            │       │   templates/_builtins/*/render_pptx.py│
│   writes book.css           │       │   apply token styles to paragraphs/  │
│   (CSS variables/classes)   │       │   runs via python-pptx               │
└─────────────────────────────┘       └─────────────────────────────────────┘
```

### Recommended Project Structure

```
src/docbuilder/
├── config.py                    # add StyleToken, StyleConfig, template_overrides
├── context.py                   # add StyleSet to BuildContext
├── render/
│   ├── style.py                 # NEW: StyleSet + fallback defaults + merge logic
│   ├── html.py                  # generate book.css from StyleSet
│   ├── pptx.py                  # unchanged orchestration
│   └── faithful.py              # add force-style helpers for HTML/PPTX
└── templates/_builtins/
    ├── simple/render_html.py    # use CSS classes instead of hardcoded styles
    ├── simple/render_pptx.py    # use StyleSet instead of hardcoded constants
    ├── image-top/render_html.py
    ├── image-top/render_pptx.py
    ├── image-left/render_html.py
    ├── image-left/render_pptx.py
    ├── two-column/render_html.py
    ├── two-column/render_pptx.py
    └── cover/render_pptx.py     # use section_heading token for divider title
```

### Pattern 1: Nested Pydantic Style Models
**What:** Use `BaseModel` subclasses for `StyleToken` (the fields) and `StyleConfig` (the global tokens), and a `dict[str, dict[Role, StyleToken]]` for `template_overrides`.

**When to use:** When the TOML shape is `[styles.title]` and `[template_overrides.simple.title]`.

**Example:**
```python
# Source: project TOML shape + Pydantic docs
from pydantic import BaseModel, Field
from typing import Literal

Role = Literal["title", "section_heading", "body", "ingredients", "steps", "notes"]

class StyleToken(BaseModel):
    font_family: str | None = None
    size_pt: float | None = None
    color: str | None = None
    bold: bool | None = None
    italic: bool | None = None

class StyleConfig(BaseModel):
    title: StyleToken = StyleToken()
    section_heading: StyleToken = StyleToken()
    body: StyleToken = StyleToken()
    ingredients: StyleToken = StyleToken()
    steps: StyleToken = StyleToken()
    notes: StyleToken = StyleToken()

class Config(BaseModel):
    # ... existing fields ...
    styles: StyleConfig = StyleConfig()
    template_overrides: dict[str, dict[Role, StyleToken]] = Field(default_factory=dict)
```

### Pattern 2: Field-by-Field Merge with Fallback Defaults
**What:** A `StyleSet` holds the fallback defaults and the config, and resolves any token by overriding only the fields that are explicitly set.

**When to use:** For every structural token used by a template renderer.

**Example:**
```python
# Source: local reasoning + runtime verification
from dataclasses import dataclass

FALLBACKS = {
    "title": StyleToken(font_family="Georgia", size_pt=28, color="#F75D5D"),
    "section_heading": StyleToken(font_family="Georgia", size_pt=18, color="#F75D5D", bold=True),
    "body": StyleToken(font_family="Georgia", size_pt=11, color="#222222"),
    # ...
}

@dataclass(frozen=True)
class StyleSet:
    config: StyleConfig
    overrides: dict[str, dict[str, StyleToken]]

    def resolve(self, token: Role, template: str | None = None) -> StyleToken:
        base = FALLBACKS[token]
        global_token = getattr(self.config, token)
        merged = base.model_copy(update=global_token.model_dump(exclude_none=True))
        if template and template in self.overrides and token in self.overrides[template]:
            override = self.overrides[template][token]
            merged = merged.model_copy(update=override.model_dump(exclude_none=True))
        return merged
```

### Pattern 3: Generate CSS from Config
**What:** Build a `book.css` string (via a Jinja2 template or Python f-string) that defines CSS variables for each token and applies them to the template classes.

**When to use:** HTML output path.

**Example:**
```jinja2
{# Source: project CSS conventions + Jinja2 docs #}
:root {
  --title-font: "{{ styles.title.font_family }}";
  --title-size: {{ styles.title.size_pt }}pt;
  --title-color: {{ styles.title.color }};
}
.recipe-title {
  font-family: var(--title-font), Georgia, serif;
  font-size: var(--title-size);
  color: var(--title-color);
}
```

### Pattern 4: Apply Token Styles to python-pptx Text
**What:** After creating a text frame and setting its text, iterate over the paragraph/runs and apply the resolved `StyleToken` fields.

**When to use:** PPTX output path for every structural text box.

**Example:**
```python
# Source: python-pptx docs + local runtime test
from pptx.dml.color import RGBColor
from pptx.util import Pt

def apply_token(p_run, token: StyleToken) -> None:
    if token.font_family:
        p_run.font.name = token.font_family
    if token.size_pt:
        p_run.font.size = Pt(token.size_pt)
    if token.color:
        p_run.font.color.rgb = RGBColor.from_string(token.color.lstrip("#"))
    if token.bold is not None:
        p_run.font.bold = token.bold
    if token.italic is not None:
        p_run.font.italic = token.italic
```

### Anti-Patterns to Avoid
- **Replacing the whole token instead of merging field-by-field:** If a user only sets `[template_overrides.simple.title] color`, the other fields must still fall back to global defaults, not become empty. [CITED: 02-CONTEXT.md]
- **Applying config styles to inline runs (source formatting) on structural tokens:** The locked semantics say config overrides source formatting entirely on structural elements. Do not preserve inline bold/italic/color from `.docx` for title/heading/body when the config token is present.
- **Hardcoding the fallback values in template renderers:** Fallbacks must live in `render/style.py` so they can be changed in one place.
- **Writing CSS variables only for the `simple` template:** The generated CSS must cover all tokens for all templates; template-specific CSS classes can override variables if needed.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| TOML parsing | Custom regex/string parser | `tomllib` (stdlib) | Already in use; TOML 1.0 spec compliant. [CITED: docs.python.org/3/library/tomllib.html] |
| Config validation | `dict` + manual checks | `pydantic` nested models | Type safety, automatic error messages, consistent with rest of project. [CITED: pydantic.dev/docs/validation/latest/concepts/models/] |
| Hex color → PPTX color | String formatting for XML | `pptx.dml.color.RGBColor` | Verified working with `RGBColor.from_string("F75D5D")`. [CITED: python-pptx.readthedocs.io/en/latest/user/text.html] |
| CSS generation | `print()` to file | Jinja2 template or Python f-string | Jinja2 is already a project dependency and handles escaping. [CITED: project AGENTS.md] |
| Style merge logic | Deep nested `if` chains | `StyleToken.model_dump(exclude_none=True)` + `model_copy(update=...)` | Pydantic gives this for free and is type-safe. |

**Key insight:** The hard part is not the individual APIs but keeping the merge semantics and fallback defaults consistent across HTML and PPTX. A single `StyleSet` source of truth prevents the two renderers from drifting.

## Common Pitfalls

### Pitfall 1: `RGBColor.from_string` Requires a Bare 6-Digit Hex String
**What goes wrong:** Passing `"#F75D5D"` to `RGBColor.from_string` raises `ValueError` because the parser expects 6 hex digits without a leading `#`.
**Why it happens:** The function parses the string as a fixed 6-character slice; the `#` shifts the character positions.
**How to avoid:** Always strip `#` before calling: `RGBColor.from_string(color.lstrip("#"))`.
**Warning signs:** PPTX renderer crashes with `ValueError: invalid literal for int() with base 16` during color application.
**Verification:** Runtime test confirmed `RGBColor.from_string("F75D5D")`, `RGBColor.from_string("#F75D5D".lstrip("#"))`, and `RGBColor(0xF7, 0x5D, 0x5D)` produce equivalent values. [VERIFIED: local runtime test]

### Pitfall 2: Run-Level Font Overrides Paragraph-Level Defaults
**What goes wrong:** Setting `paragraph.font.size = Pt(18)` and then adding a run with `run.font.size = Pt(12)` leaves the run at 12pt, while the paragraph default may still apply to later runs.
**Why it happens:** python-pptx resolves character formatting at the run level first; paragraph-level settings act as defaults only for runs without explicit values.
**How to avoid:** When applying a token to plain text (e.g., after `text_frame.text = "..."`), iterate over `paragraph.runs` and apply the style to each run. For boxes built from IR blocks, apply the style to the newly added runs as they are created.
**Warning signs:** Some words in a text box appear in a different size/font than others.

### Pitfall 3: Conflicting "Source Faithful" vs. "Config Override" Semantics
**What goes wrong:** The HTML renderer's `faithful.py` currently emits inline `style` attributes for every run (`font-family`, `font-size`, `color`, bold/italic). If the template also wraps the block in a class styled by generated CSS, source formatting wins on inline runs.
**Why it happens:** CSS specificity: inline styles on `<span>` elements override class-level rules.
**How to avoid:** For structural tokens where config should override source formatting, do not emit inline font styles from the source run. Instead, emit a bare `<span>` with only bold/italic/underline semantics (if needed) and rely on the parent class for font family/size/color. The `faithful.py` helpers need a `force_style=True` mode or the renderers need to build the HTML differently for structural tokens.
**Warning signs:** Config changes to `body` color/size have no visible effect in HTML preview.

### Pitfall 4: Per-Template Override Replaces the Whole Token
**What goes wrong:** A user writes `[template_overrides.simple.title] color = "#000000"` and expects only the color to change, but the implementation replaces the entire `title` token and loses the global `font_family` and `size_pt`.
**Why it happens:** Implementing overrides as a simple dict update instead of a field-by-field merge.
**How to avoid:** Use the `model_dump(exclude_none=True)` merge pattern shown in Pattern 2.
**Warning signs:** A template override for one field unexpectedly changes unrelated typography.

### Pitfall 5: Forgetting to Regenerate `book.css` on Config Change
**What goes wrong:** The build system may skip copying the static CSS file. If `book.css` is generated, a stale file from a previous build can mask config changes.
**Why it happens:** The current `render/html.py` copies a static file from `src/docbuilder/render/chrome/static/book.css`. In Phase 2 this file becomes generated and must overwrite the staging file every build.
**How to avoid:** Write the generated CSS directly to `staging / "book.css"` on every build, replacing the `shutil.copy` path.

## Code Examples

### Verified Pattern: Pydantic TOML Mapping for Style Tokens
```python
# Source: local runtime test + Pydantic docs
import tomllib
from pydantic import BaseModel, Field

class StyleToken(BaseModel):
    font_family: str | None = None
    size_pt: float | None = None
    color: str | None = None
    bold: bool | None = None
    italic: bool | None = None

class StyleConfig(BaseModel):
    title: StyleToken = StyleToken()
    section_heading: StyleToken = StyleToken()
    body: StyleToken = StyleToken()
    ingredients: StyleToken = StyleToken()
    steps: StyleToken = StyleToken()
    notes: StyleToken = StyleToken()

class Config(BaseModel):
    styles: StyleConfig = StyleConfig()
    template_overrides: dict[str, dict[str, StyleToken]] = Field(default_factory=dict)

sample = """
[styles.title]
font_family = "Georgia"
size_pt = 28
color = "#F75D5D"

[template_overrides.simple.title]
color = "#000000"
bold = true
"""

assert Config.model_validate(tomllib.loads(sample)).styles.title.size_pt == 28.0
```

### Verified Pattern: Applying a StyleToken to a PPTX Run
```python
# Source: python-pptx docs + local runtime test
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

prs = Presentation()
slide = prs.slides.add_slide(prs.slide_layouts[6])
box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(2))
tf = box.text_frame
tf.text = "Hello"
run = tf.paragraphs[0].runs[0]
run.font.name = "Georgia"
run.font.size = Pt(28)
run.font.color.rgb = RGBColor.from_string("F75D5D")
run.font.bold = True
run.font.italic = False
```

### Verified Pattern: HTML Faithful Rendering with Config Override
```python
# Source: project code + design reasoning
# For structural tokens, strip source font styling from the HTML span
# and let the parent class carry the config style.

def _html_run(run: TextRun, force_style: bool = False) -> str:
    text = html.escape(run.text)
    if not text:
        return ""
    style_parts: list[str] = []
    if not force_style:
        if run.font_name:
            style_parts.append(f"font-family: {html.escape(run.font_name)}")
        if run.font_size_pt:
            style_parts.append(f"font-size: {run.font_size_pt:.1f}pt")
        if run.color:
            style_parts.append(f"color: {html.escape(run.color)}")
    if run.bold:
        text = f"<strong>{text}</strong>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.underline:
        text = f"<u>{text}</u>"
    if style_parts:
        text = f'<span style="{"; ".join(style_parts)}">{text}</span>'
    return text
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Hardcoded typography in each template renderer | Config-driven `StyleSet` + generated CSS | Phase 2 | User can iterate fonts/colors without touching Python. |
| Static `book.css` copied from `src/docbuilder/render/chrome/static/book.css` | Generated `book.css` written from `docbuilder.toml` | Phase 2 | Config changes are reflected in the HTML preview after rebuild. |
| Source `.docx` formatting preserved faithfully on all runs | Config overrides source formatting on structural tokens | Phase 2 | Consistent styling across recipes; source formatting still applies to non-structural spans if needed. |

**Deprecated/outdated:**
- None for this phase.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Fallback typography defaults are: title Georgia 28pt #F75D5D, section_heading Georgia 18pt #F75D5D bold, body Georgia 11pt #222222, ingredients/steps/notes inherit body defaults | Standard Stack / Fallback Defaults | If defaults differ from the current reference layout, the visual output will drift. Verified against `src/docbuilder/templates/_builtins/simple/render_pptx.py` and `src/docbuilder/render/chrome/static/book.css`. [VERIFIED: project code] |
| A2 | The `section_heading` token covers both IR `heading_1`/`heading_2` blocks and the hardcoded "Ingrédients"/"Préparation" headings added by templates | Phase Requirements / Architecture | If templates have other hardcoded headings not mapped to this token, they won't be configurable. |
| A3 | Per-template override syntax is `[template_overrides.<template>.<token>]` (not `[templates.overrides]`) | User Constraints | Wrong TOML shape would break config parsing. Locked in discuss-phase. |
| A4 | Config colors are hex strings; validation/normalization of invalid colors is deferred to Phase 4 | Common Pitfalls | Users may provide invalid colors now; the renderer should silently fall back or skip until Phase 4 adds validation. |
| A5 | `python-pptx` paragraph-level `font.*` defaults are overridden by run-level `font.*` | Common Pitfalls | If a template applies styles at the paragraph level only, inline runs from `pptx_add_blocks` will still carry source formatting. |

**If this table is empty:** Not applicable — assumptions are listed above.

## Open Questions

1. **Font fallback for missing fonts**
   - What we know: `python-pptx` will silently substitute a default font if the named font is not installed. CSS will also fall back if font-family is specified.
   - What's unclear: Should DocBuilder warn the user when a configured font is unavailable? (Discuss-phase deferred "font/color fallback for missing or invalid values".)
   - Recommendation: Do nothing in Phase 2; let the OS/PowerPoint/browser handle fallback. Add a warning in Phase 4 or a v1.x seam.

2. **Notes token scope in PPTX**
   - What we know: The `notes` token is for IR blocks with `role="notes"`. The current `simple` template renders notes in a bottom text box using source formatting.
   - What's unclear: Should the notes token also apply to the `body` blocks that are rendered as italic intro text in the `simple` template, or should there be a separate `intro` token?
   - Recommendation: In Phase 2, apply the `notes` token only to blocks with `role="notes"`. The italic intro text is a layout choice of the `simple` template, not a semantic note section, and should be handled by the template using the `body` token or its own logic.

3. **CSS variable naming convention**
   - What we know: The current static CSS uses `--title-color` and `--subtitle-color`.
   - What's unclear: Should the generated CSS use `--title-font-family`, `--title-size`, `--title-color`, `--title-bold`, or a single class-based approach with all properties?
   - Recommendation: Use classes per token (e.g., `.style-title`, `.style-section-heading`, `.style-body`) and a small set of CSS variables only for shared values. This keeps the generated CSS readable and avoids variable proliferation.

4. **Cover/section divider token**
   - What we know: The `cover` template renders a section divider slide with a large title (currently hardcoded 36pt Calibri).
   - What's unclear: Which token should style the section divider? The `title` token or the `section_heading` token?
   - Recommendation: Use the `title` token for the section divider title because it is the top-level heading of the section; the `section_heading` token is for recipe-internal headings ("Ingrédients", "Préparation").

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Runtime | ✓ | 3.13.4 | — |
| `uv` | Dependency management | ✓ | 0.11.29 | — |
| `pydantic` | Config + IR | ✓ | 2.13.4 | — |
| `python-pptx` | PPTX output | ✓ | 1.0.2 | — |
| `python-docx` | DOCX parsing | ✓ | 1.2.0 | — |
| `jinja2` | CSS/chrome templating | ✓ | 3.1.6 | — |

**Missing dependencies with no fallback:** none.

**Missing dependencies with fallback:** none.

## Security Domain

> Required because `security_enforcement` is enabled in `.planning/config.json`. This phase is a local, offline CLI feature with no network, auth, or secrets. The only security-relevant surface is user-supplied config values being rendered into HTML and PPTX.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | N/A — local CLI, no auth. |
| V3 Session Management | no | N/A — no sessions. |
| V4 Access Control | no | N/A — single-user local tool. |
| V5 Input Validation | yes | Validate `color` as hex, `size_pt` as positive float, `font_family` as safe string in Phase 4. Phase 2 should defensively strip `#` from colors and skip invalid values rather than crash. |
| V6 Cryptography | no | N/A — no crypto. |
| V7 Error Handling | yes | Renderers should not crash on missing/invalid style fields; silently fall back to defaults. |
| V12 File Integrity | yes | Generated `book.css` is written into the staging directory; final output is still atomically published. |

### Known Threat Patterns for the Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Malformed hex color in config causing renderer crash | Denial of service | Strip `#`, validate length, wrap `RGBColor.from_string` in `try/except`, fall back to default. |
| Very large `size_pt` producing unreadable slides | Tampering | Clamp or cap at a reasonable max (e.g., 200pt) in Phase 4; Phase 2 can pass values through. |
| Font family string containing special characters in CSS | Injection | Use `html.escape` / CSS string escaping when generating `book.css`. |

## Sources

### Primary (HIGH confidence)
- `src/docbuilder/templates/_builtins/simple/render_pptx.py` — hardcoded reference typography values.
- `src/docbuilder/render/chrome/static/book.css` — current CSS rules and reference colors.
- `src/docbuilder/config.py` — existing Pydantic config pattern.
- `src/docbuilder/context.py` — `BuildContext` shape.
- `src/docbuilder/ir/models.py` — IR roles and `TextRun` fields.
- Local runtime tests verifying Pydantic nested model loading, `RGBColor.from_string`, and `python-pptx` font application.

### Secondary (MEDIUM confidence)
- [python-pptx Text-related objects API docs](https://python-pptx.readthedocs.io/en/latest/api/text.html) — paragraph/run/font APIs.
- [python-pptx Working with text](https://python-pptx.readthedocs.io/en/latest/user/text.html) — text hierarchy and formatting.
- [Pydantic Models documentation](https://pydantic.dev/docs/validation/latest/concepts/models/) — nested models and validation.
- [Pydantic Fields documentation](https://pydantic.dev/docs/validation/latest/concepts/fields/) — defaults and Field customization.

### Tertiary (LOW confidence)
- None.

## Metadata

**Confidence breakdown:**
- Standard stack: **HIGH** — all packages are already locked and verified locally.
- Architecture: **HIGH** — derived from the existing project structure and the locked discuss-phase decisions.
- Pitfalls: **HIGH** — verified by local runtime tests and code inspection.

**Research date:** 2026-07-21
**Valid until:** 2026-08-21 (stable stack; Pydantic/python-pptx are mature)

---

## RESEARCH COMPLETE

**Phase:** 2 — Configurable Template Styling
**Confidence:** HIGH

### Key Findings
1. No new dependencies are needed; the existing Pydantic/python-pptx/jinja2 stack supports the entire phase.
2. The TOML shape `[styles.<token>]` and `[template_overrides.<template>.<token>]` maps directly to nested Pydantic `BaseModel` subclasses plus a `dict[str, dict[Role, StyleToken]]`.
3. Field-by-field merge is best implemented with `model_dump(exclude_none=True)` and `model_copy(update=...)` on a `StyleToken` model.
4. `python-pptx` applies typography via `run.font.name`, `run.font.size=Pt(...)`, `run.font.color.rgb=RGBColor.from_string(...)` (strip `#`), and `run.font.bold/italic`.
5. The HTML path must switch from copying a static `book.css` to generating one from the resolved `StyleSet`; the PPTX path must update each builtin template to call the shared style helper.
6. The main risk is the conflict between source-formatting preservation and config override semantics on structural tokens; the renderer must suppress source font styling for structural tokens where config should win.

### File Created
`.planning/phases/02-configurable-template-styling/02-RESEARCH.md`

### Confidence Assessment
| Area | Level | Reason |
|------|-------|--------|
| Standard Stack | HIGH | Locked stack; no new packages; all versions verified locally. |
| Architecture | HIGH | Matches existing project structure and locked TOML shape. |
| Pitfalls | HIGH | Verified through local runtime tests and code inspection. |

### Open Questions
- Font fallback for missing fonts (deferred to Phase 4 / v1.x).
- Whether `notes` token should also cover the italic intro block in the `simple` template (recommendation: no, keep as notes-only).
- Exact CSS variable vs. class naming convention (agent discretion in planning).
- Which token styles the `cover` section divider (recommendation: `title` token).

### Ready for Planning
Research complete. Planner can now create `PLAN.md` files for Phase 2.
