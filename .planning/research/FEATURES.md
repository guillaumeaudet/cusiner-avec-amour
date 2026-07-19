# Feature Research

**Domain:** Local document build pipeline — recipe book generator (`.docx` → HTML preview + `.pptx`)
**Researched:** 2026-07-19
**Confidence:** HIGH on Table Stakes / Anti-Features (project decisions are locked in `PROJECT.md` and `oldplan/.planning/phases/01-foundation/01-PLAN.md`); MEDIUM on Differentiators (the "local, template-driven, iteration-fast" surface is novel enough that competitor parallels are only approximate); HIGH on cross-references to the explicit Out-of-Scope list.

**Scope reminder:** this is a *local-only* CLI. The user is a single technical person. The template is the iteration surface, the `.pptx` is the deliverable, the folder hierarchy is the section structure. Zero network, zero auth, zero Google API. (See `PROJECT.md` §"Architecture pivot (2026-07-18)".)

---

## Feature Landscape

Each row is tagged **TS** (Table Stake), **DIFF** (Differentiator), or **ANTI** (Anti-Feature). Complexity is **L**ow / **M**ed / **H**igh. ID references map to active requirements in `PROJECT.md` (e.g. `OPS-01`, `PARSE-03`, `TOC-02`) where applicable.

### 1. CLI & Build Lifecycle

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| `docbuilder build` produces HTML preview + `.pptx` from a source folder | TS | M | The one-command core value. Without it, no book. | OPS-01, INGEST-01, PARSE-01, OUT-01 |
| `docbuilder validate <file.docx>` parses a single file and prints the IR | TS | M | Lets the user debug a single recipe without re-running the whole build. Idempotent and side-effect-free. (Required by 01-PLAN §"01-02 → 5") | OPS-01, PARSE-01..05 |
| `docbuilder clean` removes the build output directory | TS | L | Reset state for a fresh build; needed when changing page size or templates radically. | OUT-01 |
| File-based configuration (`docbuilder.toml`) | TS | L | Single source of truth for paths, template assignment, TOC order, book title. User is technical, TOML is the standard. (OPS-02) | — |
| Auto-generated `--help`, `--version`, shell completion | TS | L | Typer provides these for free; not using them = visible regression. (OPS-01) | — |
| Build log with progress (Rich progress bar) | TS | L | Even a small dataset of 50–100 recipes benefits from a progress bar. Free with Rich. | OPS-01 |
| Build report at the end (N recipes, M sections, T warnings) | TS | L | Tells the user "I processed 84 recipes in 7 sections; 1 recipe in `Recette Ancien Format/` triggered a warning". | PARSE-01 |
| Fail-fast with clear error on missing source folder / bad TOML | TS | L | Generic CLI hygiene. | OPS-01, OPS-02 |
| **`docbuilder watch`** auto-rebuilds on source file change | ANTI | M | Explicitly Out of Scope in 01-PLAN §"Out of Scope". User runs `build` manually. v1.x seam. | — |

### 2. Ingestion — finding recipes on disk

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| Recursive walk of `data/Recettes/` to find every `.docx` | TS | L | The whole input step. Without it, no recipes. (INGEST-01) | OPS-01 |
| Section inferred from immediate parent folder (no nested folder logic in v1) | TS | L | Folder hierarchy IS the section structure per PROJECT.md. Sub-folder depth > 1 not in the dataset. | INGEST-01 |
| Skip hidden / dotfile / non-`.docx` files | TS | L | Standard walker hygiene; prevents `.DS_Store`, `Thumbs.db`, etc. from polluting the build. | INGEST-01 |
| Empty folders logged at debug level, don't error | TS | L | Real folder has occasional empty placeholders. (01-PLAN §"01-01 → 4") | INGEST-01 |
| `Recette Ancien Format/` flagged in the build log as a legacy folder | DIFF | L | Pragmatic: user has 9 folders of recipes; one is "old format" with possible inconsistencies. Warning is enough. (01-PLAN §"01-01 → 4") | INGEST-01 |
| Per-folder template assignment via `[templates.folders]` in TOML | DIFF | M | Same section can have one layout; different sections get different layouts. Standard pattern for any "book of N categories" generator. | OPS-02, OUT-03 |
| Per-recipe template override via `[templates.recipes]` in TOML | DIFF | L | Single oddball recipe can use a different layout without re-organizing folders. | OPS-02, OUT-03 |
| Stable `recipeId` derived from filename (slug) | TS | L | The only reliable identifier — no Google Doc IDs, no content hashes needed. (OUT-07) | INGEST-01 |
| **Multi-folder source support** (e.g., a `Bonus/` and an `Autres/` source both contributing to the same book) | ANTI | M | Explicitly Out of Scope. Single `data/Recettes/` root only. v1.x seam. | — |

### 3. Parsing — `.docx` → Recipe IR

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| Pure-data Recipe IR (Pydantic v2) — no I/O beyond reading the `.docx` | TS | M | Core architectural decision. The IR is the contract between parser and renderer. Unit-testable without mocks. (PARSE-01, PARSE-05) | — |
| Preserve headings (`Title`, `Heading 1`, `Heading 2`) | TS | M | "Heading" is the only reliable way to identify the recipe title and any section labels without NLP. (PARSE-04) | PARSE-01 |
| Preserve lists (bulleted + numbered) | TS | M | Recipe ingredients and steps are almost always lists. Losing list-ness is the single most visible quality regression. (PARSE-04) | PARSE-01 |
| Preserve inline text formatting (bold, italic, underline) | TS | L | Cheap; the run-level `TextStyle` is exposed by `python-docx`. (PARSE-04) | PARSE-01 |
| Preserve paragraph-level alignment + style hints | TS | L | Cheap; needed for "centered subtitle" or "heading-styled paragraph" in templates. (PARSE-04) | PARSE-01 |
| Section-role heuristic: heading text matches `^ingredients?$` / `^steps?$` / `^method$` / `^notes?$` exactly (case-insensitive, accents tolerated) | TS | M | The v1 contract. Templates render sections differently based on role. (PARSE-02) | PARSE-01, PARSE-04 |
| Everything else is `body` (section-agnostic) | TS | L | Per PARSE-02: parser never *requires* a specific section. A `.docx` with no headings produces a single `body` section. (PARSE-02) | PARSE-01 |
| Inline image extraction with bytes + alt text + position (EMUs) | TS | M | A recipe book without pictures is broken. Position is needed for layout decisions. (PARSE-03) | PARSE-01 |
| Image dedup by sha256 — multiple recipes sharing one image produce one file on disk, many `Image` records | DIFF | M | Avoids wasted disk and PPTX size. A user with 80 recipes and 30 stock photos benefits immediately. (PROJECT.md §"Key Decisions") | PARSE-03 |
| Parser is unit-testable without mocks (pure function `parse_recipe(path) -> Recipe`) | TS | L | Allows golden-fixture tests with real `.docx` files. Removes the need for vcrpy-style HTTP recording. (PARSE-05) | PARSE-01..04 |
| **Tables in IR** (multi-column table cells, merged cells) | ANTI | M | Explicitly Out of Scope. Tables degrade to text in v1. v1.x seam. | — |
| **Auto-detect Ingredients vs Steps beyond simple heading match** (recipe-NLP, position-based heuristics, learned classifier) | ANTI | H | Explicitly Out of Scope. Users follow a convention; we don't read it for them. v2 if proven need. | — |
| **Comments / track-changes / footnotes** in IR | ANTI | M | Recipe books don't ship with these; not in user's dataset. | — |
| **DOCX→DOCX fidelity** (round-trip preserved comments, fields, mail-merge, etc.) | ANTI | H | The output is `.pptx`, not `.docx`. The IR is lossy by design. | — |

### 4. Templating & Layout

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| 3–5 layout templates shipped by default (`simple`, `image-top`, `image-left`, `two-column`, `cover`) | TS | M | Coverage for the dataset's visual range without forcing the user to write templates. (01-PLAN §"01-03 → 1") | OUT-03 |
| Per-template Python renderers (not pure Jinja2) — each template owns both its HTML and PPTX rendering | DIFF | M | PPTX needs imperative `python-pptx` calls anyway; this gives full control over both outputs. The `template.json` declares which IR fields it uses so the build can warn on missing data. (01-PLAN §"01-03 → 1") | PARSE-01, OUT-01, OUT-02 |
| User can drop a new template in `templates/<name>/` and reference it in TOML | DIFF | M | Extensibility without code changes. Standard pattern for any "templated document" tool (pandoc, quarto, marp). | OUT-03, OPS-02 |
| Jinja2 used only for the page chrome (header, footer, page number) and the TOC wrapper | DIFF | L | Lightweight templating for the boring repeating bits. Not for the recipe body — that's Python renderers. (01-PLAN §"01-03 → 2") | OUT-01 |
| Assignment resolver: per-recipe override → per-folder default → global default | TS | M | Three-level override is the standard pattern for any template-driven tool. (01-PLAN §"01-03 → 3") | OPS-02 |
| Logs the chosen template at info level | TS | L | "I rendered `tarte-au-citron.docx` with `image-top`" — answers "why did my recipe look weird?" instantly. | assignment resolver |
| Section divider page (one slide / page per section, before the first recipe) | TS | M | Visual structure of a book. Without it, recipes are a flat list. | TOC-01, OUT-03 |
| Cover slide (one slide / page at the start of the book) | TS | M | Every book has a cover. `cover` template + book title from config. | OUT-01, OPS-02 |
| **`Recette Ancien Format/` recipes default to `simple` template** | DIFF | L | Pragmatic: legacy recipes render with the safest layout; warning in build log. (01-PLAN §"01-01 → 4", §"Key Decisions") | assignment resolver, INGEST-01 |
| **Per-folder cover images** (different cover for each section) | ANTI | L | v1.x seam. Out of scope for v1. | — |
| **Custom typography / drop-caps / mixed-font recipes** | ANTI | M | Print-design concerns. Tool delivers structure; final polish happens in PowerPoint/Keynote. | — |
| **Multi-column spread layouts** (recipe-card sized frames) | ANTI | H | Different artifact (InDesign). User wants single-column printed book per PROJECT.md. | — |

### 5. HTML Preview Output

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| Standalone HTML preview at `.build/book/index.html` (browser-viewable) | TS | M | Lets user iterate on templates without round-tripping through PowerPoint. The single biggest iteration-speed win of the local-only design. (OUT-01) | OUT-01, OUT-02 |
| Each recipe gets its own page at `.build/book/pages/<section>/<recipe_id>.html` | TS | M | Permalinks to a single recipe; back-button from a section page works. (01-PLAN §"01-03 → 4") | OUT-01, OUT-02 |
| Section dividers get their own pages | TS | L | Same reason — they should be linkable. | TOC-01 |
| TOC links to section dividers and recipes via HTML `<a href>` | TS | L | Standard web navigation. (TOC-02) | TOC-01, OUT-01 |
| Build is browser-portable (no external CDN, no JS-required-to-render) | DIFF | L | Local CLI philosophy: zero network means the preview works fully offline. (PROJECT.md §"Constraints") | OUT-01 |
| CSS for templates lives in `templates/<name>/style.css` (loaded from disk) | DIFF | L | Templates own their visual style, no global stylesheet sprawl. | OUT-03 |
| **Live-reload via `docbuilder watch`** | ANTI | M | v1.x seam. v1 just rebuilds on `docbuilder build` (browser refresh). | — |
| **WYSIWYG GUI editor for templates** | ANTI | H | Out of scope. User edits HTML in any text editor and re-runs. | — |

### 6. PPTX Output

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| `python-pptx`-generated `.pptx` at `.build/book/book.pptx` | TS | M | The deliverable. Opens in PowerPoint/Keynote/LibreOffice, importable to Google Slides. (OUT-01) | OUT-01 |
| One slide per recipe | TS | M | The core unit. (OUT-02) | PARSE-01, OUT-01 |
| Layout is consistent across all recipes that share a template | TS | M | The whole reason for a template engine. (OUT-03) | OUT-03 |
| TOC slide with hyperlinks to each recipe slide | TS | M | "OUT-02" in old plan (carried over). (TOC-01, TOC-02) | TOC-01 |
| Section divider slides | TS | M | Visual structure of the book. | TOC-01, OUT-03 |
| Cover slide (first slide) | TS | L | Book convention. | OUT-01 |
| PPTX page size configurable (book trim, e.g. 6×9 in, A5, Letter) | DIFF | L | Recipe book ≠ 16:9. The "print-ready" part of the value prop. (01-PLAN §"01-03 → 5", §"Open Questions 1") | OUT-01 |
| Images embedded with preserved aspect ratio (EMUs from IR honored) | TS | M | Image extraction is wasted if the picture is squashed. (PARSE-03, 01-PLAN §"01-03 → 6") | PARSE-03, OUT-02 |
| Aspect-ratio fallback: missing EMUs → fit to placeholder box | TS | L | Real `.docx` images sometimes lack EMU metadata. Don't crash; do the sensible thing. | PARSE-03 |
| Build produces a `.pptx` that opens cleanly in PowerPoint, Keynote, AND LibreOffice (no editor-specific hacks) | DIFF | M | The output must travel across the user's tool chain. python-pptx's defaults are mostly safe; tested in 01-PLAN §"01-03 → Verification". | OUT-01 |
| **`Sec-divider with real PPTX page numbers in TOC** | ANTI | M | PPTX page numbers are not stable across editors. The TOC entries show recipe title + section name; that's the v1 contract. (PROJECT.md §"Out of Scope") | — |
| **Two-page-spread / facing-page layout** | ANTI | H | Print-design territory. User imports `.pptx` into a real layout tool if they need it. | — |
| **Per-slide-by-slide hand-crafted control** (drop-in XML manipulation, master slides) | ANTI | H | The user is the layout editor; the tool delivers structure. | — |

### 7. Table of Contents

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| TOC inferred from folder hierarchy (one entry per recipe, grouped by section) | TS | M | The whole "book" model. (TOC-01) | INGEST-01 |
| Section order configurable via `[toc].order` in TOML; falls back to alphabetical | DIFF | M | User has accented French folder names (`Déjeuners et collations`); explicit order avoids locale surprises. (01-PLAN §"01-01 → 3", §"Key Decisions") | OPS-02, TOC-01 |
| TOC entries link to their recipe (HTML `<a href>` + PPTX slide-link) | TS | M | The TOC must be navigable. (TOC-02) | TOC-01, OUT-01 |
| TOC is regenerated on every build (no caching) | TS | L | For a dataset of 50–100 recipes, generation is sub-second. Caching is complexity for no gain. (TOC-03) | TOC-01, OUT-01 |
| TOC shows recipe title + section name (no page numbers) | TS | L | Per v1 contract — see §"6 → PPTX Output" anti-feature. (PROJECT.md §"Out of Scope") | TOC-01 |
| Multi-level TOC (Section → recipes) | TS | M | Free given folder hierarchy. | TOC-01 |
| **Alphabetical index (by ingredient)** | ANTI | H | Cookbook convention, but expensive to maintain; v2 if proven need. | — |
| **List of figures / list of tables** | ANTI | M | The dataset doesn't need these; v2 if proven need. | — |

### 8. Configuration

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| `docbuilder.toml` at project root, parsed via stdlib `tomllib` (Python 3.11+) | TS | L | No extra dep, no secrets to leak. (OPS-02) | Python ≥3.11 |
| Schema: `[source]`, `[output]`, `[toc]`, `[templates]`, `[templates.folders]`, `[templates.recipes]` | TS | M | Already specified in 01-PLAN §"01-01 → 3". Each section's purpose is self-evident. | — |
| Missing config file → use defaults (sensible: `data/Recettes`, `.build/book`, `simple` template) | DIFF | L | "Zero-config reasonable defaults" is the local-CLI philosophy. User runs `docbuilder build` with no setup and gets something useful. | OPS-02 |
| Invalid TOML → fail-fast with line/column + clear error | TS | L | Standard CLI hygiene. | OPS-02 |
| **YAML / JSON config alternative** | ANTI | L | TOML is the standard for Python CLIs in 2026. Not adding YAML. | — |
| **`.env` file support** | ANTI | L | No secrets to load. The tool makes no network calls. (PROJECT.md §"Constraints") | — |

### 9. Build Safety & Reproducibility

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| Atomic build (write to `.build/book/.tmp/`, rename on success) | TS | M | Partial failures must not corrupt the previous successful build. (PROJECT.md §"Key Decisions") | OUT-01 |
| Build is idempotent: two consecutive `docbuilder build` with no source change produce byte-identical output (modulo timestamps) | DIFF | M | Catches regressions in the renderer; matches the "template is the iteration surface" model. (01-PLAN §"01-03 → Verification → idempotency") | OUT-01 |
| Failed build leaves the previous successful build in place | TS | L | Same atomicity principle — partial-failure safety. | OUT-01 |
| Clear error on malformed `.docx` (with file path, not a stack trace) | TS | L | Real `.docx` files occasionally corrupt; user must know which one. | PARSE-01 |
| Validate-before-build: `docbuilder build --check` parses every `.docx` without writing output | DIFF | L | Cheap CI hook; same engine as `validate` subcommand. | PARSE-01 |
| **Build cache keyed on file mtime** (skip unchanged recipes) | ANTI | M | For ~100 recipes a fresh build is sub-second; not worth caching. v2 if dataset grows. | — |

### 10. Documentation & Onboarding

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| README covers: install (`uv sync`), first run, adding recipes, adding templates, the "open `.pptx` in Google Slides" handoff | TS | M | Without it, the tool is unusable by anyone but the author. (OPS-03) | OPS-01..03 |
| Example fixtures in `examples/` (a small folder of sample `.docx` files) | DIFF | L | Lets a new user run `docbuilder build --source examples/` to see it work. | OUT-01 |
| **Interactive tutorial** (`docbuilder tutorial`) | ANTI | M | README is enough for a single technical user. | — |

### 11. Testing

| Feature | Cat | Complexity | Why | Dependencies |
|---|---|---|---|---|
| Unit tests for the parser with 5+ golden `.docx` fixtures (text-only, standard recipe, image-heavy, accented French, tables-degraded) | TS | M | Parser is the load-bearing component; goldens are the only way to test rich-text extraction honestly. (01-PLAN §"01-02 → Verification") | PARSE-01..05 |
| Snapshot tests for templates (parse the rendered `.pptx` back, assert slide count + text + image count + positions) | TS | M | Catches template regressions. (01-PLAN §"01-03 → Verification") | OUT-01..03 |
| Test image dedup: identical image in two recipes → one file on disk + two IR records | TS | L | Locks the dedup behavior. | PARSE-03 |
| Test section-role heuristic: `Ingrédients` (with é) → `ingredients`; `Step-by-step` → `body` | TS | L | Locks the parsing contract — users care about the é being recognized. | PARSE-02 |
| Test folder walker: empty folder, hidden file, nested folder, non-`.docx` | TS | L | Walker is the front door; the test surface is small. | INGEST-01 |
| Test assignment resolver: recipe override > folder default > global; missing default → fall through; missing global → clear error | TS | L | Three-level override = three test cases + a few edge cases. | OUT-03 |
| Test TOC integrity: count(slides) = 1 (TOC) + len(sections) + sum(recipes_per_section) for both HTML and PPTX | TS | L | One assertion catches a lot of off-by-one errors. | TOC-01..03 |
| **Live Google Slides round-trip tests** | ANTI | H | Out of scope. No Google API in the tool. | — |
| **Visual regression tests on rendered HTML** (pixel diff) | ANTI | M | Local build is fast; user re-runs and looks in the browser. | — |

---

## Feature Dependencies

```
OPS-01 (Typer CLI)
  └──requires──> OPS-02 (TOML config)
  └──requires──> INGEST-01 (folder walker)
  └──enhances──> All subcommands (build / validate / clean)

INGEST-01 (folder walker)
  └──requires──> OPS-01, OPS-02
  └──produces──> Section tree + Recipe stubs
  └──enhances──> DIFF: per-folder template assignment

PARSE-01..05 (.docx → IR)
  └──requires──> INGEST-01 (input path)
  └──produces──> Recipe IR (Pydantic)
  └──enhances──> PARSE-03: image extraction → image dedup

OUT-01 (HTML preview + .pptx output)
  └──requires──> PARSE-01, OUT-03 (templates)
  └──produces──> .build/book/
  └──enhances──> TOC-01..03 (TOC slide + section dividers)

OUT-03 (template-driven layout)
  └──requires──> PARSE-01 (IR schema is the contract)
  └──requires──> OPS-02 (template assignment config)
  └──enhances──> All 5 default templates

TOC-01 (Table of Contents)
  └──requires──> INGEST-01 (section order)
  └──requires──> OUT-01 (TOC slide/page)
  └──enhances──> TOC-02 (links)

DIFF: HTML preview (browser-portable)
  └──enhances──> OPS-01 (build is fast + offline → iteration loop)

DIFF: Atomic build (.tmp/ → rename)
  └──enhances──> OUT-01 (failed build never overwrites good one)

ANOTHER-DIFF: Image dedup (sha256)
  └──requires──> PARSE-03 (image extraction)
  └──enhances──> OUT-01 (PPTX size stays small for shared assets)
```

### Dependency Notes

- **PARSE must precede OUT**: the IR schema is the contract; renderers consume it. This is the foundational two-stage pattern in PROJECT.md.
- **Template assignment requires TOML config + IR**: without a stable `recipeId` (OUT-07) and a section name from the folder walker, the assignment resolver has nothing to match against.
- **TOC depends on section ordering being resolved**: if `[toc].order` is in TOML, it's read at config load; otherwise alphabetical happens at walker time. Either way, TOC builds after walker.
- **HTML preview and PPTX share per-template Python renderers**: writing one renderer = both outputs get the new layout. This is the "single source of truth for layout" payoff.
- **Image dedup is independent of everything else**: it's an optimization that lives entirely inside `ir/images.py`; renderers just see `Image` records with `local_path` and don't care if multiple recipes share the file.

### Conflicts (features that should NOT be combined)

- **Watch mode ↔ explicit-build-only philosophy**: auto-rebuild is a v1.x seam; in v1 the user is responsible for running `build`. Adding watch mode in v1 would contradict the "template is the iteration surface, you re-run when you want to" stance.
- **PDF export ↔ zero-network contract**: PDF via Chrome headless / weasyprint is local, but the user can already get PDF via PowerPoint/Keynote. Adding it in v1 is scope creep (deferred to v1.x).
- **Image optimization ↔ pass-through simplicity**: adding Pillow is one line in `pyproject.toml` but introduces a rendering pipeline with format-conversion edge cases. Keep the `.pptx` honest to the source for v1.
- **Recipe-NLP ↔ "section-agnostic IR"**: the v1 IR treats all paragraphs as `body` except for exact heading matches. Adding NLP-style detection breaks the IR's contract and would require re-designing the parser.

---

## MVP Definition

### Launch With (v1) — P1

Every item below is locked in `PROJECT.md` Active requirements and `oldplan/.planning/phases/01-foundation/01-PLAN.md`.

- [x] **OPS-01** Typer CLI with `build` / `validate` / `clean` subcommands
- [x] **OPS-02** `docbuilder.toml` via stdlib `tomllib`
- [x] **OPS-03** README with install, first run, add-recipe, add-template, Google Slides handoff
- [x] **INGEST-01** Recursive walk of `data/Recettes/`
- [x] **PARSE-01..05** Pydantic v2 IR; headings, lists, formatting, images, section-agnostic, unit-testable
- [x] **OUT-01** HTML preview + `.pptx` output (atomic, in `.build/book/`)
- [x] **OUT-02** One slide per recipe
- [x] **OUT-03** Template-driven consistent layout
- [x] **OUT-07** `recipeId` from filename
- [x] **TOC-01..03** TOC from folder hierarchy, with links, regenerated on every build
- [x] **5 default templates** (`simple`, `image-top`, `image-left`, `two-column`, `cover`)
- [x] **Per-folder + per-recipe template assignment** (via TOML)
- [x] **Image dedup by sha256**
- [x] **Build log with progress + final report** (Rich)
- [x] **Unit + snapshot tests** for parser, templates, walker, resolver, TOC integrity

### Add After Validation (v1.x) — P2

- [ ] **PDF export** (`docbuilder build --pdf` via weasyprint or Chrome headless) — *01-PLAN v1.x seam*
- [ ] **Watch mode** (`docbuilder watch`) — *01-PLAN v1.x seam*
- [ ] **Multi-folder source support** — *01-PLAN v1.x seam*
- [ ] **Localized CLI / error messages (French)** — *01-PLAN v1.x seam*
- [ ] **Table support in the IR** (currently degraded to text) — *01-PLAN v1.x seam*
- [ ] **Image optimization via Pillow** (resize, format conversion) — *01-PLAN v1.x seam*
- [ ] **Per-folder cover images** — *01-PLAN v1.x seam*
- [ ] **EPUB / MOBI export** (for e-readers) — *01-PLAN v1.x seam*
- [ ] **`docbuilder pull`** — Drive re-export into the local folder — *01-PLAN v1.x seam, post-Google-API-rejection*

### Future Consideration (v2+) — P3

- [ ] **Recipe-NLP** for auto-detecting Ingredients vs Steps beyond simple heading match — *deferred per PROJECT.md §"Out of Scope"*
- [ ] **PPTX page numbers in TOC** (unstable across editors) — *deferred per PROJECT.md §"Out of Scope"*
- [ ] **Alphabetical index (by ingredient)** — cookbook convention, expensive
- [ ] **List of figures / list of tables** — dataset doesn't need
- [ ] **Build cache keyed on mtime** — only if dataset grows past ~500 recipes
- [ ] **Visual regression tests on rendered HTML** — overkill for v1
- [ ] **WYSIWYG template editor** — out of philosophy; the user is the editor

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---|---|---|---|
| `docbuilder build` end-to-end | HIGH | MED | **P1** |
| Folder walker (recursive, skip hidden) | HIGH | LOW | **P1** |
| Recipe IR + parser (Pydantic) | HIGH | MED | **P1** |
| Inline image extraction (bytes, EMU, alt) | HIGH | MED | **P1** |
| 5 default templates shipped | HIGH | MED | **P1** |
| HTML preview + `.pptx` output | HIGH | MED | **P1** |
| TOC from folder hierarchy | HIGH | LOW | **P1** |
| TOML config (paths, templates, TOC order) | HIGH | LOW | **P1** |
| Atomic build (.tmp → rename) | HIGH | LOW | **P1** |
| Per-folder + per-recipe template assignment | MED | MED | **P1** |
| `docbuilder validate` subcommand | MED | LOW | **P1** |
| `docbuilder clean` subcommand | MED | LOW | **P1** |
| Build log + report (Rich) | MED | LOW | **P1** |
| Image dedup by sha256 | MED | LOW | **P1** |
| Unit + snapshot tests | HIGH | MED | **P1** |
| **HTML preview browser-portable** (no external CDN) | **HIGH** | **LOW** | **P1 — differentiator** |
| **Iteration loop: edit template → `build` → browser refresh** | **HIGH** | **LOW** | **P1 — differentiator** |
| `Recette Ancien Format/` warning + `simple` default | LOW | LOW | P2 |
| Configurable PPTX page size | MED | LOW | P2 |
| `--check` flag (parse-only no write) | LOW | LOW | P2 |
| `examples/` fixtures in repo | LOW | LOW | P2 |
| PDF export (`--pdf`) | MED | MED | P2 (v1.x) |
| Watch mode | MED | MED | P2 (v1.x) |
| French CLI messages | LOW | MED | P3 (v1.x) |
| Table support in IR | MED | MED | P2 (v1.x) |
| Image optimization (Pillow) | MED | MED | P2 (v1.x) |
| Multi-folder source | LOW | MED | P3 (v1.x) |
| Per-folder cover images | LOW | LOW | P3 (v1.x) |
| EPUB / MOBI export | LOW | HIGH | P3 (v1.x) |
| Build cache (mtime) | LOW | MED | P3 (v2+) |
| Recipe-NLP (auto-detect) | MED | HIGH | **ANTI for v1** (defer) |
| PPTX page numbers in TOC | LOW | MED | **ANTI for v1** (defer) |
| Alphabetical index | LOW | HIGH | **ANTI for v1** (defer) |
| WYSIWYG template editor | LOW | HIGH | **ANTI** (philosophy) |
| OAuth / Google API | n/a | n/a | **REJECTED** (per PROJECT.md §"Architecture pivot") |
| Drive re-sync | n/a | n/a | **REJECTED** (per PROJECT.md §"Out of Scope") |
| Edit engine / global edits via API | n/a | n/a | **REJECTED** (per PROJECT.md §"Architecture pivot") |

**Priority key:**
- **P1** — must have for launch (v1). Already specified in `PROJECT.md` Active requirements.
- **P2** — should have, add when v1 ships (v1.x). Documented seams in 01-PLAN.
- **P3** — nice to have, future (v2+).
- **ANTI** — explicitly NOT build. See §"Anti-Features" below and PROJECT.md §"Out of Scope".

---

## Competitor Feature Analysis

The "local document build" / "docx to print-ready output" space is small. Most similar tools are general-purpose converters (pandoc, docx2pdf) or static-site generators (quarto, marp, slidev). The closest match is a toolchain, not a single product.

| Feature | pandoc | Quarto | Marp / Slidev | docx2pdf | **DocBuilder (us)** |
|---|---|---|---|---|---|
| `.docx` input | YES | NO (Markdown) | NO (Markdown) | YES (read+write) | YES (via `python-docx`) |
| `.pptx` output | YES (lossy) | YES (via `powerpoint` format) | NO (HTML-based decks) | YES (round-trip) | YES (via `python-pptx`) |
| HTML preview | YES (standalone) | YES (full SSG) | YES (slide-deck) | NO | YES (book-shaped, in `.build/book/`) |
| Templating | YES (handlebars/Mustache) | YES (Pandoc templates + Quarto extensions) | YES (Marp directives / Slidev layouts) | NO | YES (per-template Python renderers) |
| Recipe-IR awareness | NO | NO | NO | NO | **YES** (Pydantic Recipe IR) |
| Book TOC (section → page) | YES (`--toc` depth-N) | YES (book project) | NO | NO | **YES** (folder hierarchy, with hyperlinks) |
| Per-document template assignment | NO (one template per build) | NO (one format per project) | NO (one theme per deck) | NO | **YES** (per-folder + per-recipe via TOML) |
| Image extraction from input | YES (`--extract-media`) | NO (Markdown image refs) | NO | YES (in-place) | YES (with EMU + dedup by sha256) |
| Section dividers | YES (chapter pages in LaTeX/PDF) | YES (`{#sec}` crossrefs) | YES (horizontal slides) | NO | **YES** (one per source folder) |
| Local-only (no network) | YES | YES | YES | YES | **YES** (zero network enforced) |
| Free / open-source | YES | YES | YES | YES | YES (MIT-style) |
| `uv`-managed Python CLI | NO (Haskell binary) | NO (Deno/Node) | NO (Node) | NO (native) | **YES** (`uv`-managed) |
| Iterates on template in git | YES (templates are files) | YES (Quarto project is git-friendly) | YES (Marp/Slidev config is git-friendly) | NO (binary only) | **YES** (templates live in `templates/`) |
| Google API integration | NO | NO | NO | NO | **NO** (explicitly removed) |
| **Recipe-book-shaped output** (cover, TOC, dividers, recipe pages) | NO (generic) | NO (generic) | NO (slides, not pages) | NO (1:1 `.docx`→`.pdf`) | **YES** (the entire product) |

**Key insight:** no competitor produces a *recipe-book-shaped* output from many `.docx` files. Pandoc gives a generic concatenated document; docx2pdf is 1:1. DocBuilder's value is in the *structure of the output* (cover → TOC → section dividers → recipe pages), which no existing tool does for the `.docx` → book case.

---

## Sources

- `.planning/PROJECT.md` — locked v1 requirements, key decisions, "Out of Scope" list, architecture pivot
- `oldplan/.planning/phases/01-foundation/01-PLAN.md` — detailed v1 scope, success criteria, "Out of Scope", "v1.x Seams"
- `oldplan/.planning/research/FEATURES.md` — old (Google-API-based) research, kept for historical cross-reference of which features were already considered and rejected
- [pandoc MANUAL](https://pandoc.org/MANUAL.html) — feature reference for the canonical "document converter" tool. Confirms that templating, custom readers/writers, filters, and `--extract-media` are standard practice in this space.
- [Quarto "All Formats"](https://quarto.org/docs/output-formats/all-formats.html) — confirms the pattern of "multi-format output from one source + templates + cross-references" for document-build tools
- [pandoc templates](https://pandoc.org/MANUAL.html#templates), [Quarto books](https://quarto.org/docs/books/), [Marp](https://marp.app/) — pattern references for "templated book from many sources"

---

*Feature research for: DocBuilder (local-only recipe book generator)*
*Researched: 2026-07-19 (greenfield, post-architecture-pivot)*
*Downstream consumer: requirements definition (Phase 1 of roadmap)*
