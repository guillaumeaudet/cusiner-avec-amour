# Roadmap: DocBuilder v1.1 — Template Configurability

## Phases

- [x] **Phase 2: Configurable Template Styling** - Typography defaults and per-template overrides in docbuilder.toml
- [ ] **Phase 3: Configurable Template Layout** - Page geometry, spacing, and image placement rules in docbuilder.toml
- [ ] **Phase 4: Config Validation & Documentation** - Schema validation, missing-template fallback, and README updates
- [ ] **Phase 5: INFO RECETTES Template Styling & Spacing Fidelity** - Per-section typography from INFO RECETTES.docx and 100% source spacing match in output

## Phase Details

### Phase 2: Configurable Template Styling

**Goal**: Users can control recipe typography from `docbuilder.toml` without editing Python code.
**Depends on**: Phase 1 (Foundation MVP)
**Requirements**: TSTYLE-01, TSTYLE-02, TSTYLE-03, TSTYLE-04
**Success Criteria** (what must be TRUE):

  1. User can set default title, section heading, and body typography (font family, size, color, bold/italic) in `docbuilder.toml` and see it applied in both HTML and PPTX output.
  2. User can override any typography setting per-template in `docbuilder.toml`, and the override takes precedence over defaults.
  3. User can edit typography config and regenerate the book with `docbuilder build`; changes appear in the next build without touching Python.

**Plans**: 3/3 plans executed

Plans:

- [x] 02-01-PLAN.md — Config schema, StyleSet helper, and BuildContext wiring
- [x] 02-02-PLAN.md — Generated book.css and HTML template updates
- [x] 02-03-PLAN.md — PPTX template updates and integration tests

### Phase 3: Configurable Template Layout

**Goal**: Users can control page geometry, spacing, and image placement from `docbuilder.toml`.
**Depends on**: Phase 2
**Requirements**: TLAYOUT-01, TLAYOUT-02, TLAYOUT-03
**Success Criteria** (what must be TRUE):

  1. User can configure page margins and section spacing (before/after paragraphs) in `docbuilder.toml` and see them applied in both HTML and PPTX output.
  2. User can configure image placement rules (max width/height, alignment, padding) per template in `docbuilder.toml`.
  3. User can configure per-section layout overrides (e.g., ingredients list vs. body blocks) in `docbuilder.toml`, and they take precedence over template defaults.

**Plans**: TBD

### Phase 4: Config Validation & Documentation

**Goal**: Users get clear, early feedback on config errors and know how to edit templates.
**Depends on**: Phase 2, Phase 3
**Requirements**: TVAL-01, TVAL-02, TDOC-01
**Success Criteria** (what must be TRUE):

  1. `docbuilder build` validates template config against a schema and reports unknown keys, bad values, or missing required fields before rendering.
  2. When a referenced template file is missing, the tool falls back gracefully with a clear, actionable message instead of crashing.
  3. README documents how to edit template config in `docbuilder.toml` and regenerate the book with `docbuilder build`.

**Plans**: TBD

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 2. Configurable Template Styling | 3/3 | Complete | 2026-07-21 |
| 3. Configurable Template Layout | 0/0 | Not started | - |
| 4. Config Validation & Documentation | 0/0 | Not started | - |
| 5. INFO RECETTES Template Styling & Spacing Fidelity | 0/0 | Not started | - |

### Phase 5: INFO RECETTES Template Styling & Spacing Fidelity

**Goal**: Recipe output matches the `data/INFO RECETTES.docx` style guide per section (title, provenance, section headings, body, notes, trucs & astuces), and paragraph spacing in the output PPTX/HTML is a 100% match with the input recipe `.docx` (full faithful mode: source formatting wins, INFO RECETTES typography is fallback only).

**Depends on**: Phase 2 (Configurable Template Styling)
**Requirements**: TBD (run /gsd-spec-phase or /gsd-discuss-phase 5)
**Success Criteria** (what must be TRUE):

  1. Section roles are extended so "Trucs & astuces" sections and provenance/source-attribution lines are recognized as distinct roles in the IR (no longer falling into `notes`/`body` or template-local heuristics).
  2. INFO RECETTES typography is applied as fallback tokens: title = Playfair Display 32pt bold red `#FF0000`; provenance = Arial 16pt bold uppercase with family colors (red `#FF0000` = Audet, green `#38761D` = Kelly, blue `#0000FF` = Carole, turquoise `#00FFFF` = enfants/petits-enfants, black = amis); section headings (Ingrédients/Préparation) = Playfair Display 16pt bold red; body = Georgia 12pt bold black; notes = Arial 12pt bold italic black; trucs & astuces = Arial 12pt bold italic red.
  3. Full faithful mode: for every text block, the output PPTX and HTML preserve the source run formatting (font, size, color, bold/italic/underline) and paragraph spacing — including line spacing and alignment, newly captured in the IR — so that spacing in the output matches the input `.docx` exactly; config/guide styling applies only where the source has no explicit formatting.
  4. A recipe with explicit per-run formatting in its `.docx` renders identically (fonts, colors, spacing) in the built `.pptx`, verified by a round-trip test comparing source paragraph properties to output paragraph properties.

**Plans:** 0 plans

Plans:

- [ ] TBD (run /gsd-plan-phase 5 to break down)
