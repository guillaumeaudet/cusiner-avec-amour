# Requirements: DocBuilder

**Defined:** 2026-07-19
**Core Value:** A user with N recipe `.docx` files in a local folder can run `docbuilder build` and get back a book-shaped `.pptx` (and an HTML preview) — with TOC, section dividers, and consistent per-recipe layout — that they can finalize, print, or further edit as a single artifact.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### CLI & Operations

- [ ] **OPS-01**: User can run DocBuilder as a local Typer CLI with `build`, `validate`, and `clean` subcommands
- [ ] **OPS-02**: User can configure source path, TOC section order, template defaults/overrides, and output path via `docbuilder.toml`
- [ ] **OPS-03**: User can follow a README covering install (`uv sync`), first run, adding recipes/templates, and opening the `.pptx` in PowerPoint/Keynote or importing to Google Slides

### Ingestion

- [ ] **INGEST-01**: User can point the tool at a local folder of `.docx` files (default `data/Recettes`) and have it discover sections from subfolders and recipes from `.docx` files
- [ ] **INGEST-02**: Tool skips hidden files, Word lock files (`~$*`), and non-`.docx` files without failing the build
- [ ] **INGEST-03**: Empty sections produce no error; legacy folder `Recette Ancien Format/` is included with a warning and defaults to the `simple` template

### Parsing & IR

- [ ] **PARSE-01**: Tool parses a single `.docx` into a Pydantic v2 Recipe IR (title, sections, blocks, images, style hints)
- [ ] **PARSE-02**: IR is section-agnostic — missing ingredients/steps headings still produce a valid recipe (body-only OK)
- [ ] **PARSE-03**: Inline images are extracted with content hash, on-disk path under the build images dir, optional alt text, and EMU dimensions when available
- [ ] **PARSE-04**: Parser preserves basic formatting (headings, lists, bold/italic/underline) and paragraph style hints, including French heading style aliases where practical
- [ ] **PARSE-05**: IR is fully unit-testable without mocks (pure data; golden `.docx` fixtures)
- [ ] **PARSE-06**: Identical image bytes across recipes produce one file on disk (sha256 dedup) and multiple Image records pointing at it
- [ ] **PARSE-07**: Each recipe has a stable `recipe_id` derived from the `.docx` filename (without extension)

### Output & Templates

- [ ] **OUT-01**: User can run `docbuilder build` and get both `.build/book/index.html` and `.build/book/book.pptx`
- [ ] **OUT-02**: Each recipe becomes one consistent page/slide group driven by its assigned template
- [ ] **OUT-03**: Layout is consistent across recipes that share a template (typography, image placement, chrome)
- [ ] **OUT-04**: Tool ships at least five templates: `simple`, `image-top`, `image-left`, `two-column`, and `cover` (section divider)
- [ ] **OUT-05**: Template assignment resolves per-recipe override → per-folder default → global default, and logs the choice
- [ ] **OUT-06**: Edits under `templates/` are visible in both HTML and PPTX after the next `docbuilder build`
- [ ] **OUT-07**: Build writes atomically (stage then publish) so a failed build leaves the previous successful output intact
- [ ] **OUT-08**: Generated PPTX uses a configurable book page size (default chosen once and documented)

### Table of Contents

- [ ] **TOC-01**: Generated book includes a Table of Contents derived from the folder hierarchy (sections + recipes)
- [ ] **TOC-02**: TOC entries link to their recipe targets (HTML hyperlinks and PPTX slide links)
- [ ] **TOC-03**: TOC is regenerated on every build (no stale cache)

### Validation & Cleanup

- [ ] **VAL-01**: User can run `docbuilder validate <path.docx>` to print the parsed IR as a Rich tree and exit 0 on success
- [ ] **VAL-02**: User can run `docbuilder clean` to remove `.build/` (optional keep-images flag may be deferred if not needed)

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

Filled during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| OPS-01 | TBD | Pending |
| OPS-02 | TBD | Pending |
| OPS-03 | TBD | Pending |
| INGEST-01 | TBD | Pending |
| INGEST-02 | TBD | Pending |
| INGEST-03 | TBD | Pending |
| PARSE-01 | TBD | Pending |
| PARSE-02 | TBD | Pending |
| PARSE-03 | TBD | Pending |
| PARSE-04 | TBD | Pending |
| PARSE-05 | TBD | Pending |
| PARSE-06 | TBD | Pending |
| PARSE-07 | TBD | Pending |
| OUT-01 | TBD | Pending |
| OUT-02 | TBD | Pending |
| OUT-03 | TBD | Pending |
| OUT-04 | TBD | Pending |
| OUT-05 | TBD | Pending |
| OUT-06 | TBD | Pending |
| OUT-07 | TBD | Pending |
| OUT-08 | TBD | Pending |
| TOC-01 | TBD | Pending |
| TOC-02 | TBD | Pending |
| TOC-03 | TBD | Pending |
| VAL-01 | TBD | Pending |
| VAL-02 | TBD | Pending |

**Coverage:**
- v1 requirements: 26 total
- Mapped to phases: 0 (pending roadmap)
- Unmapped: 26

---
*Requirements defined: 2026-07-19*
*Last updated: 2026-07-19 after initialization (local-build pivot)*
