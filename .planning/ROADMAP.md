# Roadmap: DocBuilder

## Overview

DocBuilder ships as a 5-phase build following the data dependency chain: first the foundation (auth, CLI, config, rate-limited Drive ingest), then the read pipeline (parser + IR + image extraction), then the render pipeline (single-recipe → multi-recipe batch with cover, master, and image pipeline), then navigation (TOC, edit engine with idempotent re-runs, `--dry-run`), and finally print export (PDF + post-processing docs). Each phase produces a working, testable artifact that the next phase builds on, and idempotent re-runnability is reserved for the navigate phase so manual layout work is preserved from day one.

## Phases

- [ ] **Phase 1: Foundation** - Auth, CLI shell, config, rate-limited Drive ingest
- [ ] **Phase 2: Read** - Parse Docs into typed IR with image extraction
- [ ] **Phase 3: Render** - Single → multi-recipe Slides deck with cover, master, image pipeline
- [ ] **Phase 4: Navigate** - TOC, idempotent update, global edits, --dry-run
- [ ] **Phase 5: Print** - PDF export and print-shop post-processing docs

## Phase Details

### Phase 1: Foundation
**Goal**: User can set up the tool, authenticate to Google, and discover recipe Docs in their Drive
**Mode:** mvp
**Depends on**: Nothing (first phase)
**Requirements**: AUTH-01, AUTH-02, AUTH-03, AUTH-04, OPS-01, OPS-02, OPS-03, INGEST-01, INGEST-02, INGEST-03, INGEST-05
**Success Criteria** (what must be TRUE):
  1. User can run `docbuilder auth login` once and the tool remembers them across sessions
  2. User can run `docbuilder whoami` and see their Google account + the scopes granted
  3. User can list recipe Docs from a specified Drive folder and see (name, docId, modifiedTime, revisionId) for each
  4. Token file is stored with `0600` permissions outside the repository
  5. CLI fails gracefully with a clear message (not a stack trace) on 429/5xx API errors
**Plans**: 3 plans

Plans:
- [ ] 01-01: OAuth login + token persistence + `whoami`
- [ ] 01-02: Typer CLI shell + TOML config + README
- [ ] 01-03: Drive listing + Doc fetching + exponential backoff middleware

### Phase 2: Read
**Goal**: User can convert a single recipe Doc into a structured, testable intermediate representation
**Mode:** mvp
**Depends on**: Phase 1
**Requirements**: PARSE-01, PARSE-02, PARSE-03, PARSE-04, PARSE-05, IMG-01
**Success Criteria** (what must be TRUE):
  1. User can run `docbuilder parse <docId>` and get a typed, JSON-serialized representation of the recipe (title, sections, images, formatting)
  2. The IR preserves recipe images with their bytes, alt text, and position in the document
  3. The IR is section-agnostic — it captures heading structure without assuming "Ingredients" or "Steps" labels
  4. Parser handles basic formatting (headings, lists, bold/italic) where present in the Doc
  5. Parser is exhaustively unit-testable: every code path covered by golden JSON fixtures with no API mocks
**Plans**: 2 plans

Plans:
- [ ] 02-01: Pydantic IR models + Doc→IR parser with golden fixture tests
- [ ] 02-02: Inline image download via `contentUri` + IR image model

### Phase 3: Render
**Goal**: User can produce a single, book-shaped Google Slides deck with cover, recipes, and consistent styling
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: INGEST-04, IMG-02, IMG-03, IMG-04, IMG-05, OUT-01, OUT-02, OUT-03, OUT-04, OUT-05, OUT-06, OUT-07
**Success Criteria** (what must be TRUE):
  1. User can run `docbuilder build <folder_id>` and get a new Google Slides deck with one slide per recipe, in folder order
  2. The generated deck is sized for book export (custom page size, not default 16:9) and has a cover slide
  3. Recipe images render correctly in the deck (downloaded, downscaled if needed, uploaded to the user's Drive, then referenced)
  4. All recipe slides share a consistent layout (typography, image placement, header/footer) from the master template
  5. Each recipe has a stable `recipeId` (the Doc ID) so re-runs produce deterministic slide order
  6. The build process is chunked into batches ≤50 requests so a 50-recipe build never trips a 429
**Plans**: 3 plans

Plans:
- [ ] 03-01: Single-recipe Slide Writer + first `batchUpdate` + book page size
- [ ] 03-02: Image upload pipeline (downscale, sha256 dedup, Drive upload, `webContentLink`)
- [ ] 03-03: Multi-recipe batch + cover + master template + semantic objectId convention

### Phase 4: Navigate
**Goal**: User can navigate the deck and re-build incrementally without losing their manual layout work
**Mode:** mvp
**Depends on**: Phase 3
**Requirements**: TOC-01, TOC-02, TOC-03, EDIT-01, EDIT-02, EDIT-03, EDIT-04, EDIT-05, OPS-04
**Success Criteria** (what must be TRUE):
  1. Generated deck has a Table of Contents slide with one clickable entry per recipe
  2. Each TOC entry links directly to its recipe slide
  3. User can run `docbuilder update` to re-build the deck after editing a recipe Doc; only changed recipes are re-rendered
  4. Recipes that did not change preserve their slides exactly as the user left them (manual font tweaks, drag-repositioned images, etc. survive)
  5. User can run global style edits (`docbuilder edit add-footer "..."`, `docbuilder edit swap-font --from X --to Y`) without re-running ingestion
  6. User can run any mutating command with `--dry-run` to see what would change without touching Drive or Slides
**Plans**: 3 plans

Plans:
- [ ] 04-01: Auto-generated TOC slide with `slideLink` entries (regenerated every run)
- [ ] 04-02: Edit Engine + state manifest (diff-based `update`, global style edits, semantic IDs)
- [ ] 04-03: `--dry-run` middleware that intercepts mutations and dumps request JSON

### Phase 5: Print
**Goal**: User can export the final deck to a print-ready PDF
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: PRINT-01, PRINT-02, PRINT-03
**Success Criteria** (what must be TRUE):
  1. User can run `docbuilder build --pdf` and get a PDF written to local disk
  2. Exported PDF uses the book-trim page size set on the deck and embeds standard Google fonts (no font-fallback issues)
  3. Documentation covers manual post-processing steps (bleed, PDF/X, real page numbers) the user needs for true print-shop export
**Plans**: 1 plan

Plans:
- [ ] 05-01: `--pdf` export via `Drive.Files.export` + print-shop post-processing README section

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation | 0/3 | Not started | - |
| 2. Read | 0/2 | Not started | - |
| 3. Render | 0/3 | Not started | - |
| 4. Navigate | 0/3 | Not started | - |
| 5. Print | 0/1 | Not started | - |
