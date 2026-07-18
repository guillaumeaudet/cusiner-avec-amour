# Requirements: DocBuilder

**Defined:** 2026-07-18
**Core Value:** A user with N recipe Google Docs can run DocBuilder and get back a book-shaped Google Slides deck — with TOC, consistent layout, and clean source separation — that they can finalize, print, or further edit as a single artifact.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Authentication & Setup

- [ ] **AUTH-01**: User can complete one-time OAuth login and the tool stores a refresh token locally
- [ ] **AUTH-02**: Tool requests only the minimum Google scopes: `documents.readonly`, `presentations`, `drive.file`
- [ ] **AUTH-03**: Token is stored with `0600` permissions outside the repository
- [ ] **AUTH-04**: CLI exposes `docbuilder auth login` and `docbuilder whoami` for verification

### Ingestion

- [ ] **INGEST-01**: User can list Google Docs from a specified source Drive folder
- [ ] **INGEST-02**: User can select which Docs to include in a build (by folder, by ID list, or by glob)
- [ ] **INGEST-03**: Tool fetches each Doc with its current `revisionId` for change detection
- [ ] **INGEST-04**: User can run a batch build over N recipe Docs in one command
- [ ] **INGEST-05**: Tool applies exponential backoff with jitter on Google API 429/5xx errors

### Parsing & IR

- [ ] **PARSE-01**: Tool parses a single Doc into a Pydantic-based Intermediate Representation (IR) capturing title, body sections, images, and formatting hints
- [ ] **PARSE-02**: IR is section-agnostic (does not assume "Ingredients" vs "Steps" structure)
- [ ] **PARSE-03**: Inline images are extracted with bytes + alt text + position metadata
- [ ] **PARSE-04**: Parser preserves basic formatting (headings, lists, bold/italic) where it survives the Docs API
- [ ] **PARSE-05**: IR is fully unit-testable without mocks (pure data, no API calls)

### Image Handling

- [ ] **IMG-01**: Tool downloads inline Doc images via the short-lived `contentUri`
- [ ] **IMG-02**: Tool uploads downloaded images to the user's Drive (in a tool-owned folder scoped to the build)
- [ ] **IMG-03**: Tool references uploaded images in Slides via `createImage` with the Drive `webContentLink`
- [ ] **IMG-04**: Tool downscales images that exceed Slides' 50MB / 25MP limits before upload
- [ ] **IMG-05**: Tool deduplicates image uploads by sha256 hash within a build

### Output & Layout

- [ ] **OUT-01**: Tool produces a single Google Slides deck containing all parsed recipes
- [ ] **OUT-02**: Each recipe becomes one slide (or one consistent slide group) in the deck
- [ ] **OUT-03**: Layout is consistent across all recipe slides (typography, image placement, header/footer)
- [ ] **OUT-04**: Generated deck is sized for book export (custom page size, not default 16:9)
- [ ] **OUT-05**: Generated deck includes a cover slide
- [ ] **OUT-06**: Generated deck applies a master template (colors, fonts, header/footer)
- [ ] **OUT-07**: Each recipe has a stable `recipeId` (Doc ID) and deterministic slide order

### Table of Contents

- [ ] **TOC-01**: Generated deck includes an auto-built Table of Contents slide
- [ ] **TOC-02**: Each TOC entry links to its recipe slide via a clickable `slideLink`
- [ ] **TOC-03**: TOC is regenerated on every build (slide positions are the only stable address in Slides)

### Global Edits & Re-runnability

- [ ] **EDIT-01**: User can run `docbuilder update` to re-build the deck after a recipe Doc changed
- [ ] **EDIT-02**: Update command only re-renders recipes whose `revisionId` changed; unchanged recipes preserve their slide state
- [ ] **EDIT-03**: Update command preserves user hand-edits in Slides on slides that were not re-rendered
- [ ] **EDIT-04**: User can trigger global style edits (e.g., "swap body font", "add book-title footer") without re-running full ingestion
- [ ] **EDIT-05**: Local state file (`.docbuilder/state.json`) maps `(docId, revisionId) → slideObjectId` for diff-based updates

### Print & Export

- [ ] **PRINT-01**: User can export the final deck to PDF via `docbuilder build --pdf`
- [ ] **PRINT-02**: Exported PDF uses standard fonts (no font-fallback issues)
- [ ] **PRINT-03**: Documentation covers manual post-processing steps for true print (bleed, PDF/X, real page numbers)

### CLI & Operations

- [ ] **OPS-01**: Tool runs as a local CLI built on Typer with subcommands (`auth`, `build`, `update`)
- [ ] **OPS-02**: Configuration (source folder ID, target folder ID, book title, master template ID) is file-based (TOML/YAML)
- [ ] **OPS-03**: Tool ships a `README` with Google Cloud project setup, OAuth client creation, and first-run walkthrough
- [ ] **OPS-04**: `--dry-run` flag previews changes without mutating Drive or Slides

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Advanced Layout

- **ADV-01**: Multi-level TOC (categories + recipes)
- **ADV-02**: Section dividers with category labels
- **ADV-03**: Recipe-specific layout variants (e.g., dessert vs. main)
- **ADV-04**: Drop-caps, image-grid layouts, callout boxes

### Import / Source Variety

- **SRC-01**: Import recipes from web URLs (schema.org/Recipe)
- **SRC-02**: Import from PDFs / Notion / Evernote
- **SRC-03**: Watch-folder mode (re-build on Doc change)

### Smart Recipe Parsing

- **SMART-01**: Auto-detect "Ingredients" vs "Steps" sections via heuristics
- **SMART-02**: Standardize measurement units and fractions
- **SMART-03**: Auto-categorize recipes (mains, sides, desserts)

### User-Supplied Edits

- **EDIT-06**: User-defined edit operations (YAML-driven footer/logo/etc.)
- **EDIT-07**: Auto-retry transient failures

## Out of Scope

| Feature | Reason |
|---------|--------|
| InDesign-grade typesetting / print layout | Final visual layout polish happens manually in Slides UI by design |
| Recipe NLP (auto-parse Ingredients/Steps) | Adds significant heuristic complexity; defer until structural conversion is proven |
| Multi-user / SaaS | Single-user local CLI per PROJECT.md; no auth/UX infra needed |
| Web UI | CLI is sufficient; user is technical and prefers scriptable tools |
| Real-time chat / collaboration | Out of project scope |
| Versioning / rollback of generated decks | Google Drive revision history handles this |
| Mobile app | N/A for a CLI tool |
| Image hosting outside the user's Drive | Privacy: user content stays in their own account |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| AUTH-01 | Phase 1: Foundation | Pending |
| AUTH-02 | Phase 1: Foundation | Pending |
| AUTH-03 | Phase 1: Foundation | Pending |
| AUTH-04 | Phase 1: Foundation | Pending |
| OPS-01 | Phase 1: Foundation | Pending |
| OPS-02 | Phase 1: Foundation | Pending |
| OPS-03 | Phase 1: Foundation | Pending |
| INGEST-01 | Phase 1: Foundation | Pending |
| INGEST-02 | Phase 1: Foundation | Pending |
| INGEST-03 | Phase 1: Foundation | Pending |
| INGEST-05 | Phase 1: Foundation | Pending |
| PARSE-01 | Phase 2: Read | Pending |
| PARSE-02 | Phase 2: Read | Pending |
| PARSE-03 | Phase 2: Read | Pending |
| PARSE-04 | Phase 2: Read | Pending |
| PARSE-05 | Phase 2: Read | Pending |
| IMG-01 | Phase 2: Read | Pending |
| INGEST-04 | Phase 3: Render | Pending |
| IMG-02 | Phase 3: Render | Pending |
| IMG-03 | Phase 3: Render | Pending |
| IMG-04 | Phase 3: Render | Pending |
| IMG-05 | Phase 3: Render | Pending |
| OUT-01 | Phase 3: Render | Pending |
| OUT-02 | Phase 3: Render | Pending |
| OUT-03 | Phase 3: Render | Pending |
| OUT-04 | Phase 3: Render | Pending |
| OUT-05 | Phase 3: Render | Pending |
| OUT-06 | Phase 3: Render | Pending |
| OUT-07 | Phase 3: Render | Pending |
| TOC-01 | Phase 4: Navigate | Pending |
| TOC-02 | Phase 4: Navigate | Pending |
| TOC-03 | Phase 4: Navigate | Pending |
| EDIT-01 | Phase 4: Navigate | Pending |
| EDIT-02 | Phase 4: Navigate | Pending |
| EDIT-03 | Phase 4: Navigate | Pending |
| EDIT-04 | Phase 4: Navigate | Pending |
| EDIT-05 | Phase 4: Navigate | Pending |
| OPS-04 | Phase 4: Navigate | Pending |
| PRINT-01 | Phase 5: Print | Pending |
| PRINT-02 | Phase 5: Print | Pending |
| PRINT-03 | Phase 5: Print | Pending |

**Coverage:**
- v1 requirements: 41 total
- Mapped to phases: 41
- Unmapped: 0 ✓

**Phase Summary:**
- Phase 1: Foundation (11 requirements) — auth, CLI, config, ingest, rate limiting
- Phase 2: Read (6 requirements) — parser, IR, image extraction
- Phase 3: Render (12 requirements) — slide writer, image upload, multi-recipe, cover, master
- Phase 4: Navigate (9 requirements) — TOC, edit engine, re-runnability, --dry-run
- Phase 5: Print (3 requirements) — PDF export, print prep

---
*Requirements defined: 2026-07-18*
*Last updated: 2026-07-18 after roadmap creation (compressed to 5 phases)*
