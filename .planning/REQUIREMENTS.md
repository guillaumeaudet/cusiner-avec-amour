# Requirements: DocBuilder

**Defined:** 2026-07-19
**Core Value:** A user with N recipe `.docx` files in a local folder can run `docbuilder build` and get back a book-shaped `.pptx` (and an HTML preview) — with TOC, section dividers, and consistent per-recipe layout — that they can finalize, print, or further edit as a single artifact.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### CLI & Operations

- [x] **OPS-01**: User can run DocBuilder as a local Typer CLI with `build`, `validate`, and `clean` subcommands
- [x] **OPS-02**: User can configure source path, TOC section order, template defaults/overrides, and output path via `docbuilder.toml`
- [x] **OPS-03**: User can follow a README covering install (`uv sync`), first run, adding recipes/templates, and opening the `.pptx` in PowerPoint/Keynote or importing to Google Slides

### Ingestion

- [x] **INGEST-01**: User can point the tool at a local folder of `.docx` files (default `data/Recettes`) and have it discover sections from subfolders and recipes from `.docx` files
- [x] **INGEST-02**: Tool skips hidden files, Word lock files (`~$*`), and non-`.docx` files without failing the build
- [x] **INGEST-03**: Empty sections produce no error; legacy folder `Recette Ancien Format/` is included with a warning and defaults to the `simple` template

### Parsing & IR

- [x] **PARSE-01**: Tool parses a single `.docx` into a Pydantic v2 Recipe IR (title, sections, blocks, images, style hints)
- [x] **PARSE-02**: IR is section-agnostic — missing ingredients/steps headings still produce a valid recipe (body-only OK)
- [x] **PARSE-03**: Inline images are extracted with content hash, on-disk path under the build images dir, optional alt text, and EMU dimensions when available
- [x] **PARSE-04**: Parser preserves basic formatting (headings, lists, bold/italic/underline) and paragraph style hints, including French heading style aliases where practical
- [x] **PARSE-05**: IR is fully unit-testable without mocks (pure data; golden `.docx` fixtures)
- [x] **PARSE-06**: Identical image bytes across recipes produce one file on disk (sha256 dedup) and multiple Image records pointing at it
- [x] **PARSE-07**: Each recipe has a stable `recipe_id` derived from the `.docx` filename (without extension)

### Output & Templates

- [x] **OUT-01**: User can run `docbuilder build` and get both `.build/book/index.html` and `.build/book/book.pptx`
- [x] **OUT-02**: Each recipe becomes one consistent page/slide group driven by its assigned template
- [x] **OUT-03**: Layout is consistent across recipes that share a template (typography, image placement, chrome)
- [x] **OUT-04**: Tool ships at least five templates: `simple`, `image-top`, `image-left`, `two-column`, and `cover` (section divider)
- [x] **OUT-05**: Template assignment resolves per-recipe override → per-folder default → global default, and logs the choice
- [x] **OUT-06**: Edits under `templates/` are visible in both HTML and PPTX after the next `docbuilder build`
- [x] **OUT-07**: Build writes atomically (stage then publish) so a failed build leaves the previous successful output intact
- [x] **OUT-08**: Generated PPTX uses a configurable book page size (default chosen once and documented)

### Table of Contents

- [x] **TOC-01**: Generated book includes a Table of Contents derived from the folder hierarchy (sections + recipes)
- [x] **TOC-02**: TOC entries link to their recipe targets (HTML hyperlinks and PPTX slide links)
- [x] **TOC-03**: TOC is regenerated on every build (no stale cache)

### Validation & Cleanup

- [x] **VAL-01**: User can run `docbuilder validate <path.docx>` to print the parsed IR as a Rich tree and exit 0 on success
- [x] **VAL-02**: User can run `docbuilder clean` to remove `.build/` (optional keep-images flag may be deferred if not needed)

## v1.1 Requirements

### Template Styling

- [x] **TSTYLE-01**: User can configure default recipe title typography (font family, size, color, bold/italic) in `docbuilder.toml`
- [x] **TSTYLE-02**: User can configure default section heading typography (font family, size, color, bold/italic) in `docbuilder.toml`
- [x] **TSTYLE-03**: User can configure default body text typography (font family, size, color, bold/italic) in `docbuilder.toml`
- [x] **TSTYLE-04**: User can configure per-template style overrides in `docbuilder.toml` that take precedence over defaults

### Template Layout

- [ ] **TLAYOUT-01**: User can configure page margins and section spacing (before/after paragraphs) in `docbuilder.toml`
- [ ] **TLAYOUT-02**: User can configure image placement rules (max width/height, alignment, padding) per template in `docbuilder.toml`
- [ ] **TLAYOUT-03**: User can configure per-section layout overrides (e.g., ingredients list vs. body blocks) in `docbuilder.toml`

### Template Validation

- [ ] **TVAL-01**: Tool validates template config against a schema and reports unknown keys, bad values, or missing required fields before rendering
- [ ] **TVAL-02**: Tool validates that referenced template files exist and falls back gracefully with a clear error when a template is missing

### Documentation

- [ ] **TDOC-01**: README documents how to edit template config in `docbuilder.toml` and regenerate the book with `docbuilder build`

## v2 Requirements

Deferred. Tracked but not in current roadmap.

### Tooling

- **WATCH-01**: `docbuilder watch` rebuilds on source/template change
- **PDF-01**: `docbuilder build --pdf` local PDF export
- **PULL-01**: `docbuilder pull` re-export from Drive into the local folder
- **IMG-OPT-01**: Image resize/optimize via Pillow
- **I18N-01**: French CLI/error messages

### Content / Layout

- **SMART-01**: Richer Ingredients/Steps detection beyond heading synonyms
- **TBL-01**: First-class table blocks in the IR
- **MULTI-01**: Multiple source roots contributing to one book
- **COVER-01**: Per-folder cover images
- **EPUB-01**: EPUB/MOBI export

## Out of Scope

| Feature | Reason |
|---------|--------|
| OAuth / Google API inside the tool | Architecture is local-only; user imports `.pptx` manually if they want Slides |
| Live Google Slides edit engine / batchUpdate reconciliation | Replaced by template edit + rebuild |
| Drive as source of truth in v1 | Local `data/Recettes/` is the source |
| InDesign-grade typesetting | Final polish is manual in PowerPoint/Keynote/Slides |
| Multi-user SaaS / web UI | Personal local CLI |
| Byte-identical PPTX across rebuilds | OOXML volatile metadata; structural identity is the contract |
| Real print page numbers in TOC | Unstable across editors; title + section is v1 contract |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| OPS-01 | Phase 1 | Complete |
| OPS-02 | Phase 1 | Complete |
| OPS-03 | Phase 1 | Complete |
| INGEST-01 | Phase 1 | Complete |
| INGEST-02 | Phase 1 | Complete |
| INGEST-03 | Phase 1 | Complete |
| PARSE-01 | Phase 1 | Complete |
| PARSE-02 | Phase 1 | Complete |
| PARSE-03 | Phase 1 | Complete |
| PARSE-04 | Phase 1 | Complete |
| PARSE-05 | Phase 1 | Complete |
| PARSE-06 | Phase 1 | Complete |
| PARSE-07 | Phase 1 | Complete |
| OUT-01 | Phase 1 | Complete |
| OUT-02 | Phase 1 | Complete |
| OUT-03 | Phase 1 | Complete |
| OUT-04 | Phase 1 | Complete |
| OUT-05 | Phase 1 | Complete |
| OUT-06 | Phase 1 | Complete |
| OUT-07 | Phase 1 | Complete |
| OUT-08 | Phase 1 | Complete |
| TOC-01 | Phase 1 | Complete |
| TOC-02 | Phase 1 | Complete |
| TOC-03 | Phase 1 | Complete |
| VAL-01 | Phase 1 | Complete |
| VAL-02 | Phase 1 | Complete |
| TSTYLE-01 | Phase 2 | Complete |
| TSTYLE-02 | Phase 2 | Complete |
| TSTYLE-03 | Phase 2 | Complete |
| TSTYLE-04 | Phase 2 | Complete |
| TLAYOUT-01 | Phase 3 | Pending |
| TLAYOUT-02 | Phase 3 | Pending |
| TLAYOUT-03 | Phase 3 | Pending |
| TVAL-01 | Phase 4 | Pending |
| TVAL-02 | Phase 4 | Pending |
| TDOC-01 | Phase 4 | Pending |

**Coverage:**

- v1 requirements: 26 total
- v1.1 requirements: 10 total
- Mapped to phases: 36/36 ✓
- Unmapped: 0

**Plan affinity (within Phase 1 — guidance for plan-phase, not separate roadmap phases):**
| Plan | Requirements |
|------|----------------|
| 01-01 Scaffold + config + ingest | OPS-01, OPS-02, OPS-03, INGEST-01, INGEST-02, INGEST-03 |
| 01-02 Parse + IR + images | PARSE-01..07, VAL-01 |
| 01-03 Templates + dual render | OUT-01..08, TOC-01..03, VAL-02 |

**v1.1 plan affinity (guidance for plan-phase):**
| Phase | Requirements |
|-------|--------------|
| Phase 2: Configurable Template Styling | TSTYLE-01, TSTYLE-02, TSTYLE-03, TSTYLE-04 |
| Phase 3: Configurable Template Layout | TLAYOUT-01, TLAYOUT-02, TLAYOUT-03 |
| Phase 4: Config Validation & Documentation | TVAL-01, TVAL-02, TDOC-01 |

---
*Requirements defined: 2026-07-19*
*Last updated: 2026-07-21 after v1.1 roadmap creation (Phases 2–4 map all 10 v1.1 reqs)*
