# Roadmap: DocBuilder v1.1 — Template Configurability

## Phases

- [x] **Phase 2: Configurable Template Styling** - Typography defaults and per-template overrides in docbuilder.toml
- [ ] **Phase 3: Configurable Template Layout** - Page geometry, spacing, and image placement rules in docbuilder.toml
- [ ] **Phase 4: Config Validation & Documentation** - Schema validation, missing-template fallback, and README updates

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
