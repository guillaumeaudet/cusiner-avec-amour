# Phase 2 Context — Configurable Template Styling

**Source:** `/gsd-discuss-phase 2` checkpoint (`02-DISCUSS-CHECKPOINT.json`)

## Decisions

### Config schema shape

1. **Typography settings are grouped as nested style tokens.**
   - Global defaults live under `[styles.<token>]` in `docbuilder.toml`.
   - Per-template overrides live under a separate top-level `[template_overrides.<template>.<token>]` table.

2. **Typography tokens configurable in Phase 2.**
   - `title`, `section_heading`, `body`, `ingredients`, `steps`, `notes`.

3. **Fields per typography token.**
   - `font_family`, `size_pt`, `color`, `bold`, `italic`.

4. **Per-template override location.**
   - Separate top-level table `[template_overrides.<template>.<token>]`.

### Style application path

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

### Override merge semantics

9. **Per-template override resolution.**
   - Template overrides merge field-by-field with global `[styles.<token>]` defaults.

10. **Fallback defaults.**
    - When global config omits a field, fall back to current hardcoded reference values (e.g., Georgia title 28pt #F75D5D, etc.).

11. **Overrideable tokens.**
    - Templates can override `title`, `section_heading`, `body`, `ingredients`, `steps`, `notes`.

## Scope Fence

- **In scope:** Typography configuration in `docbuilder.toml`, global defaults, per-template overrides, merge semantics, HTML CSS generation, PPTX style helper.
- **Out of scope for Phase 2:** Page geometry, spacing, image placement rules (Phase 3); schema validation and error reporting (Phase 4).

## Deferred / Open Areas

- Font/color fallback for missing or invalid values (area remaining from discuss-phase).
- Exact CSS variable naming convention.
- Exact `StyleSet` API surface (agent discretion).

## Canonical References

- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- `.planning/PROJECT.md`
- `docbuilder.toml`
- `src/docbuilder/config.py`
- `src/docbuilder/templates/loader.py`
- `src/docbuilder/templates/manifest.py`
- `src/docbuilder/templates/_builtins/simple/render_html.py`
- `src/docbuilder/templates/_builtins/simple/render_pptx.py`
- `src/docbuilder/render/faithful.py`
- `src/docbuilder/render/html.py`
- `src/docbuilder/render/pptx.py`
- `src/docbuilder/context.py`
