# Detailed Plan — Source-Faithful Formatting (finish the job)

## Goal

`docbuilder build` must reproduce the source `.docx` formatting **100%** in both outputs
(`book.pptx` and the HTML preview): font family, font size, color, bold/italic/underline,
paragraph alignment, space before/after, and line spacing. Templates keep doing **layout
only** (boxes, columns, image placement, margins). Template/config typography tokens
(`[styles]`, `[template_overrides]` in `docbuilder.toml`) must never touch recipe content.

## Context — how the pipeline works

- `src/docbuilder/ir/parser.py` parses `.docx` → Pydantic IR (`Recipe` → `Block` → `TextRun`).
- `src/docbuilder/render/faithful.py` holds shared helpers that render IR blocks to HTML
  and PPTX preserving formatting (`html_blocks`, `pptx_add_blocks`, `html_title`, ...).
- `src/docbuilder/templates/_builtins/<name>/render_pptx.py|render_html.py` are the 5
  layout templates (simple, image-top, image-left, two-column, cover). They call the
  faithful helpers.
- `src/docbuilder/render/style.py` (`StyleSet`) resolves `[styles]`/`[template_overrides]`
  tokens. It is now **chrome-only** (see "Design decisions").
- `src/docbuilder/render/html.py` writes the HTML book (TOC, section dividers, pages, book.css).

## ALREADY DONE (do not redo — verify only)

1. `src/docbuilder/ir/models.py`
   - Added `Alignment = Literal["left", "center", "right", "justify"]`.
   - `Block` gained `alignment`, `line_spacing` (multiple, e.g. 1.5),
     `line_spacing_exact_pt` (points, when `w:lineRule` is exact/atLeast).
2. `src/docbuilder/ir/parser.py` — fully rewritten around `_FormatResolver`:
   - Resolves **effective** formatting, not just direct formatting. Chain (most specific
     first): direct run `w:rPr` → run character style chain (`style.base_style`) →
     paragraph style chain → `docDefaults` (`w:rPrDefault`).
   - Resolves theme references: theme fonts (`w:asciiTheme`/`w:hAnsiTheme` → majorFont/minorFont
     from `theme1.xml`) and theme colors (`w:themeColor` → clrScheme dk1/lt1/dk2/lt2/accentN/hlink).
   - `w:sz` half-points → pt; `w:b`/`w:i`/`w:u` toggles incl. explicit-off vals (`0/false/none`).
   - Paragraph: alignment (`w:jc`), spacing before/after (twips → pt), line spacing
     (auto → multiple = val/240; exact/atLeast → pt) resolved through the same chain
     plus `w:pPrDefault`.
   - Old helpers (`_run_color`, `_run_font_size_pt`, `_paragraph_spacing`, `_ensure_style`) removed.
3. `src/docbuilder/render/faithful.py`
   - `_pptx_block_alignment(block)` maps source alignment (removed role-based defaults).
   - `_pptx_block_spacing` also applies `paragraph.line_spacing` (float = multiple, `Pt()` = exact).
   - Removed role-based font-size fallbacks (`_pptx_role_font_size` deleted).
   - HTML `_html_block_open` now emits `margin-top/bottom`, `line-height`, `text-align`.
   - Added `html_title(recipe, css_class="recipe-title")` — renders the title block as `<h1>`
     with source runs; plain-escape fallback when no title block.
   - `force_style` param kept (backward compat) but nothing in `src/` passes `True` anymore.
4. Templates — all token application removed; source headings/subtitles/titles rendered
   faithfully:
   - `simple/render_pptx.py`: no `apply_to_paragraph`, no `_set_paragraph_italic`, no
     `resolve_text_color` subtitle recolor. `_source_subtitle()` returns the block (not text).
     `_section_heading(slide, recipe, role, fallback_text, ...)` renders the source heading
     block, else plain centered fallback text. `_bullet_column` no longer takes `ctx`.
   - `simple/render_html.py`: `html_title`, faithful subtitle block, `_section_heading_html()`
     (source heading block or plain `<h2 class="recipe-section-heading">` fallback), no `force_style`.
   - `image-top`, `image-left` (both renderers) and `two-column/render_pptx.py`: all
     `apply_to_paragraph` loops and `force_style=True` removed.
   - `two-column/render_html.py`: faithful title via `html_title`, source section headings via
     `_section_heading_html` + `_section_items` (also fixes heading duplication: the source
     heading paragraph used to render twice), no `force_style`.
5. `src/docbuilder/render/html.py`: `generate_book_css`/`_css_rule`/`_TOKEN_ROLES` deleted.
   `book.css` written = base stylesheet only. Unused `html`/`StyleRole` imports removed.
6. `src/docbuilder/render/chrome/static/book.css`: header comment updated (typography comes
   inline from source; CSS is geometry/layout/print only).
7. Unused `import html` removed from `image-top/render_html.py` and `image-left/render_html.py`.

## REMAINING WORK (do these, in order)

### Task 1 — `tests/integration/__init__.py`: add formatting support to the corpus builder

`_write_docx(path, title, ingredients, steps, image=False, subtitle=None)` builds plain
documents. Extend it (add optional params, keep defaults so existing callers are unaffected):

```python
# add at module top:
from docx.shared import Pt as DocxPt
from docx.shared import RGBColor as DocxRGB

def _write_docx(path, title, ingredients, steps, image=False, subtitle=None,
                title_color: str | None = None, title_size_pt: float | None = None) -> None:
    ...
    p = doc.add_paragraph(title)
    if title_color:
        p.runs[0].font.color.rgb = DocxRGB.from_string(title_color.lstrip("#"))
    if title_size_pt:
        p.runs[0].font.size = DocxPt(int(title_size_pt))
```

Acceptance: `make_corpus` still produces the same 4 recipes by default; new params set
**direct run formatting** on the title paragraph.

### Task 2 — Rewrite the two token-override PPTX integration tests

File: `tests/integration/test_build_pptx.py`.

- `test_build_pptx_global_title_color` (line ~75): now WRONG — asserts a `[styles.title]`
  config color appears on recipe titles. Rewrite to assert **source** formatting wins:
  - Build a corpus where recipe "Poulet rôti" has `title_color="#123456"`, `title_size_pt=26`
    (Task 1 params).
  - Config includes `[styles.title]\ncolor = "#654321"` (a different color) to prove the
    config no longer overrides.
  - Assert `_find_title_run(prs, "Poulet rôti").font.color.rgb == RGBColor.from_string("123456")`
    and `.font.size.pt == 26`.
- `test_build_pptx_per_template_bold_override` (line ~92): same treatment. Either delete it
  or rewrite: set bold via a config token, assert the output run does NOT get config bold
  (use a source title without bold → `run.font.bold` is not the template value; simplest:
  assert `run.font.bold is None` when source has no bold and config sets `bold = true`).
- Keep `test_build_pptx`, `test_build_pptx_uses_template_margins` untouched (they should pass).

### Task 3 — Update HTML integration tests

File: `tests/integration/test_build_html.py`.

- Line ~26–29: asserts `.recipe-title` / `.recipe-section-heading` rules exist in
  `book.css`. Rewrite: `book.css` must exist, must contain the base layout CSS (e.g. the
  `@media print` block) and must NOT contain token rules (`".recipe-title {"`, `"Georgia"`,
  `".style-title"`).
- `test_generated_book_css_uses_config_colors` (line ~46): the generated token CSS no
  longer exists. Replace with a test that recipe pages carry **inline source styles**:
  build a corpus with `title_color` (Task 1), assert the recipe page HTML contains
  `style="...color: #123456..."` (inline span style from `html_title`) and does NOT contain
  the config color.
- `class="recipe-title"` assertions (lines ~81, 122, 129, 169, 173) stay valid — `html_title`
  keeps the CSS class. Verify each still passes; section headings rendered from source
  blocks will be `<p style="...">` — any test asserting the literal
  `<h2 class="recipe-section-heading">Ingrédients</h2>` markup must be updated to expect the
  source heading block markup (inline-styled `<p>`), keeping the plain fallback only for
  recipes whose source lacks the heading.

### Task 4 — Regenerate parser snapshots

`tests/snapshots/standard_recipe.json` and `hero_image_recipe.json` are stale (IR now has
`alignment`, `line_spacing`, `line_spacing_exact_pt` fields and effective run formatting).

```bash
uv run pytest tests/unit/test_parser.py --update-snapshots
```

(The `--update-snapshots` flag is registered in `tests/conftest.py`.) Then READ the diff of
the snapshot files and sanity-check it: e.g. `standard_recipe.docx` was built with
`title.alignment = CENTER` → snapshot should show `"alignment": "center"` on the title
block; runs should now carry `font_size_pt: 11.0` and a theme font name (from docDefaults
of the python-docx default template). If anything looks absurd (wrong types, None
everywhere), fix the resolver instead of accepting the snapshot.

### Task 5 — Add parser unit tests for effective formatting

File: `tests/unit/test_parser.py` (or a new `tests/unit/test_format_resolver.py`). Build
`.docx` files programmatically with python-docx (see existing patterns in that file):

1. **Style-inherited run formatting**: create a custom paragraph style with
   `style.font.name/size/color.rgb/bold`, apply it to a paragraph with NO direct run
   formatting → parsed `TextRun` must carry the style's name/size/color/bold.
2. **docDefaults**: default `Document()` → every run must get `font_size_pt == 11.0`
   (docDefaults `w:sz 22`) and a non-None `font_name` (theme minor font, e.g. Calibri/Aptos
   depending on the bundled default template).
3. **Alignment**: `p.alignment = WD_ALIGN_PARAGRAPH.RIGHT` → `Block.alignment == "right"`;
   `CENTER` → `"center"`; unset → `None`.
4. **Line spacing**: `p.paragraph_format.line_spacing = 1.5` → `block.line_spacing == 1.5`;
   `line_spacing = Pt(18)` → `block.line_spacing_exact_pt == 18.0`.
5. **Spacing**: `p.paragraph_format.space_before = Pt(6)` → `block.space_before_pt == 6.0`.

### Task 6 — Add faithful-helper unit tests for alignment/line spacing

File: `tests/unit/test_faithful.py`.

- HTML: `Block(alignment="right", line_spacing=1.5)` → output contains
  `text-align: right` and `line-height: 1.5`; `line_spacing_exact_pt=14.0` → `line-height: 14.0pt`.
- PPTX: same block through `pptx_add_blocks` → `paragraph.alignment == PP_ALIGN.RIGHT`,
  `paragraph.line_spacing == 1.5`; exact variant → `paragraph.line_spacing == Pt(14)`.
- `html_title`: recipe with a styled title block → `<h1 class="recipe-title"` with inline
  run styles; recipe without title block → plain `<h1 class="recipe-title">…</h1>`.

### Task 7 — Optional cleanups (low priority, do only if time)

- `src/docbuilder/render/style.py`: `StyleSet.resolve_text_color` and `TextColorOverride`
  (config.py) are now unused in the render path (subtitle recolor removed). Either remove
  them (+ their tests in `tests/unit/test_style.py` + the `text_color_overrides` field in
  `config.py` — pydantic ignores extra keys by default so old TOML keeps working), or leave
  them and add a docstring note "unused by recipe rendering". Prefer removal.
- `docbuilder.toml`: update the `[styles]` comment block to say these tokens now only affect
  generated chrome (section divider slides), never recipe content. Do not change parsing.
- `README.md` line ~34 ("Builtin templates prefer Calibri/Arial..."): update to state that
  recipe content formatting is reproduced 1:1 from the source `.docx` files.

### Task 8 — Full verification

```bash
uv run pytest                      # full suite, must be green
uvx ruff check src/ tests/         # no NEW issues vs the pre-change baseline
uv run mypy src                    # strict; builtin template render_*.py are excluded
```

Ruff baseline note: the repo already has pre-existing findings with ruff 0.17 (BLE001,
S110, I001, B008 in loader.py/context.py/style.py etc.). Do not fix those in this job; just
ensure the files touched by this change introduce no new F401/F821/F841/undefined names.
`uv run python -c "import docbuilder.cli"` already passes on the current state.

### Task 9 — Manual end-to-end check

```bash
uv run docbuilder build            # uses repo docbuilder.toml → data/Recettes
```

- Open `.build/book/index.html` and a few recipe pages: fonts/sizes/colors must match the
  source `.docx` (open the same recipe in Word/Pages to compare). No Georgia/coral.
- Open `.build/book/book.pptx`: same check. Use a small script if easier:
  walk slides/shapes/runs with python-pptx and print `font.name/size/color`.
- Re-run build twice → outputs identical (idempotency, `test_idempotency.py` covers this).

## Design decisions (do not change these)

1. **Chrome vs recipe content**: section-divider slides (`cover/render_pptx.py`) and the
   TOC still use `StyleSet` tokens — they are *generated* content with no source formatting
   to reproduce. Only recipe content is source-faithful. Keep
   `ctx.style_set.apply_to_paragraph(p, "title", template="cover")` in cover/render_pptx.py.
2. **`force_style` stays** in faithful.py as a parameter (tests use it) but no production
   code passes `True`.
3. **Effective-resolution semantics** (parser): first-found-wins across the chain
   direct → char style → para style → docDefaults; theme refs resolved at load time;
   `w:jc` "both" → "justify", "start"→"left", "end"→"right"; `w:color val="auto"` → None.
4. **HTML section headings**: source heading paragraphs render as inline-styled `<p>` (role
   ingredients/steps/notes → `<p>` tag); visual fidelity comes from the inline styles, and
   semantic tag choice stays secondary. Synthesized fallback headings (only when the source
   has none) keep the existing CSS classes and centered layout, with no token styling.
5. **PPTX line spacing**: `paragraph.line_spacing = float` (multiple) or `Pt()` (exact) —
   python-pptx accepts both.
6. Tables still degrade to plain text blocks (D-14) — table formatting fidelity is out of
   scope for this job.
7. Don't commit anything; the user will review and commit.
