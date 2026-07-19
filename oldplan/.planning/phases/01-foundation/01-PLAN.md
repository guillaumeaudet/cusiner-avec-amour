# Phase 1: Build (Local) - Plan

**Status:** Draft — pending review
**Created:** 2026-07-18
**Replaces:** The previous Phase 1 plan (which was OAuth + Drive sync). The whole architecture has pivoted: the tool is now 100% local, reads `.docx` files from `data/Recettes/`, and outputs `.pptx` + HTML. No Google API, no OAuth, no token.

---

## Goal

User can run `docbuilder build` and get a `.build/book/book.pptx` + `.build/book/index.html` generated from the local `data/Recettes/` folder using one of 3-5 templates, with a TOC inferred from the folder hierarchy. Zero network calls. Zero OAuth. The `.pptx` is the final deliverable; the user opens it in PowerPoint/Keynote or imports it to Google Slides manually if they want a Slides URL.

## Why this phase exists (and why it's the only phase)

The previous 5-phase plan targeted Google Slides as a live, mutable artifact (with an Edit Engine, semantic objectIds, and incremental `batchUpdate` reconciliation). The new design treats the *template* as the iteration surface and the *output file* as the deliverable:

- Iteration loop: edit a template in `templates/` → `docbuilder build` → open the HTML preview in a browser → repeat. No network, no quota, no auth.
- Final handoff: the `.pptx` is opened or imported by the user, who then hand-edits in whatever tool they prefer. No round-tripping back through our tool.
- The whole Google API surface (Drive read, Drive write, Slides batchUpdate) is removed. The only deps are `python-docx`, `python-pptx`, `Jinja2`, and `Pydantic`.

The folder hierarchy at `data/Recettes/` (`Bonus/`, `Desserts/`, `Déjeuners et collations/`, `Entrées/`, `Légumes et condiments/`, `Plats principaux/`, `Recette Ancien Format/`, `Salades/`, `Soupes/`) IS the section structure. No need for heuristic category detection.

## Mode

mvp (vertical slice: one command produces both a previewable HTML book and a print-ready `.pptx`)

## Depends on

Nothing — this is the first and only v1 phase.

## Requirements Covered

| ID | Requirement | Where |
|---|---|---|
| OPS-01 | Tool runs as a local CLI | 01-01 |
| OPS-02 | Configuration is file-based (TOML) | 01-01 |
| OPS-03 | README with setup + first-run walkthrough | 01-01 |
| INGEST-01 | (Simplified) tool reads `.docx` files from a local source folder | 01-01 |
| PARSE-01 | Parser converts a single `.docx` into a typed Recipe IR | 01-02 |
| PARSE-02 | IR is section-agnostic | 01-02 |
| PARSE-03 | Inline images are extracted with bytes + alt text + position | 01-02 |
| PARSE-04 | Parser preserves basic formatting (headings, lists, bold/italic) | 01-02 |
| PARSE-05 | IR is fully unit-testable without mocks (pure data) | 01-02 |
| OUT-01 | Tool produces a book-shaped artifact | 01-03 |
| OUT-02 | One consistent page group per recipe | 01-03 |
| OUT-03 | Layout is consistent across all recipes (template-driven) | 01-03 |
| OUT-04 | (Dropped — page size is set on the .pptx once, no special handling needed) | — |
| OUT-05 | (Replaced by Jinja2 section divider template) | 01-03 |
| OUT-06 | (Replaced by per-folder template assignment) | 01-03 |
| OUT-07 | Each recipe has a stable `recipeId` (derived from filename / docId) | 01-02 |
| TOC-01 | Generated book includes a Table of Contents | 01-03 |
| TOC-02 | TOC entries link to their recipe page (HTML hyperlinks + PPTX hyperlink objects) | 01-03 |
| TOC-03 | TOC is regenerated on every build (cheap, no caching) | 01-03 |

**Total: ~15 v1 requirements, down from 41.** Everything in `AUTH-*`, `EDIT-*`, `IMG-02..05`, `PRINT-*`, and most of `OUT-*` is gone. The user is the Edit Engine now (they edit templates in git), the user is the publisher now (they import the `.pptx` to Google Slides if they want).

## Success Criteria

1. `docbuilder build` walks `data/Recettes/`, parses every `.docx`, and writes both `.build/book/index.html` and `.build/book/book.pptx` to disk
2. The HTML preview shows a folder-hierarchy TOC (9 sections + per-recipe entries), section dividers, and recipe pages rendered with the assigned template
3. The `.pptx` has the same structure (TOC slide, section divider slides, one slide per recipe) and is openable in PowerPoint/Keynote/LibreOffice and importable to Google Slides via the "Open with Google Slides" flow
4. Edits to any file in `templates/` are visible in both outputs after the next `docbuilder build`
5. `grep -r "googleapiclient\|google.auth" src/` returns zero matches
6. No OAuth, no token file, no `.env` file required for the build to work

## Plans

### 01-01: Project scaffold + source config + folder walker

**Tasks:**

1. `pyproject.toml` with `uv`-managed deps: `python-docx`, `python-pptx`, `jinja2`, `pydantic`, `typer`, `rich`. Python `>=3.11`. No `google-*` packages. No `tomllib` dep (stdlib). No `python-dotenv` (no secrets to load).
2. Typer CLI shell: `docbuilder build`, `docbuilder validate`, `docbuilder clean`. No `auth`, no `sync` subcommands — the tool is local-only in v1.
3. Config schema (`docbuilder.toml` at repo root) via stdlib `tomllib`:
   ```toml
   [source]
   path = "data/Recettes"
   
   [toc]
   # Optional explicit section order; falls back to alphabetical
   order = ["Plats principaux", "Entrées", "Desserts", "Salades", "Soupes", "Légumes et condiments", "Déjeuners et collations", "Bonus"]
   # "Recette Ancien Format" intentionally omitted from default order; will appear last if included
   
   [templates]
   default = "simple"
   
   [templates.folders]
   "Plats principaux" = "image-top"
   "Desserts" = "two-column"
   "Entrées" = "image-left"
   # ...etc
   
   [templates.recipes]
   # Per-recipe overrides, keyed by .docx filename (without extension)
   "tarte-au-citron" = "image-top"
   
   [output]
   path = ".build/book"
   book_title = "Mon Cahier de Recettes"
   ```
4. Folder walker (`src/docbuilder/ingest/folder_walker.py`): recursive walk of `data/Recettes/`, returns a tree of `Section` (subfolder) → `Recipe` (`.docx`) objects. Skips hidden files, dotfiles, non-`.docx` files. Empty folders logged at debug level. `Recette Ancien Format/` flagged in the build log as a legacy folder whose recipes may need cleanup.
5. README with: install (`uv sync`), first run (`uv run docbuilder build`), how to add a new recipe (drop a `.docx` in the right folder), how to add a template (drop a `.html.j2` + `.pptx.json` in `templates/`), how to import the `.pptx` to Google Slides (the 3-step "Upload to Drive → right-click → Open with → Google Slides" flow).

**Verification:**
- `uv run docbuilder build` against the actual `data/Recettes/` folder runs without error and lists 9 sections
- `docbuilder.toml` is loaded with the user's actual folder names, including accented French characters
- Empty folder test: a folder with no `.docx` files produces no error
- Section order test: with `[toc] order` set, sections appear in that order; without it, alphabetical

### 01-02: `.docx` parser + Recipe IR + image extraction

**Tasks:**

1. Pydantic v2 IR models in `src/docbuilder/ir/models.py`:
   ```python
   class Recipe(BaseModel):
       recipe_id: str           # stable, derived from filename
       source_path: Path        # absolute path to the .docx
       title: str
       sections: list[Section]
       images: list[Image]      # by-reference; bytes live in .build/book/images/
   
   class Section(BaseModel):
       role: Literal["title", "body", "ingredients", "steps", "notes"]  # best-effort heuristic
       heading: str | None
       blocks: list[Block]
   
   class Block(BaseModel):
       kind: Literal["text", "image", "list", "page_break"]
       text_runs: list[TextRun] | None
       image: Image | None
       list_items: list[list[TextRun]] | None
       style_hint: StyleHint
   
   class TextRun(BaseModel):
       text: str
       bold: bool
       italic: bool
       underline: bool
   
   class Image(BaseModel):
       local_path: Path         # .build/book/images/<sha256>.<ext>
       content_type: str
       width_emu: int
       height_emu: int
       sha256: str
       alt_text: str | None
   
   class StyleHint(BaseModel):
       paragraph_style: Literal["normal", "heading_1", "heading_2", "title", "subtitle"]
       alignment: Literal["left", "center", "right"]
   ```
2. Parser in `src/docbuilder/ir/parser.py`: `parse_recipe(path: Path) -> Recipe`. Pure function, no I/O beyond reading the `.docx`. Uses `python-docx` to walk paragraphs → runs → styles. Heading detection via `paragraph.style.name` (matches `Heading 1` / `Heading 2` / `Title`). Section role heuristic: heading text matches `^ingredients?$`, `^steps?$`, `^method$`, `^notes?$` (case-insensitive, accents tolerated). Everything else is `body`.
3. Image extraction in `src/docbuilder/ir/images.py`: `extract_images(doc: Document, build_dir: Path) -> list[Image]`. Walks the document's inline shapes, hashes each image's bytes with sha256, writes to `.build/book/images/<sha256>.<ext>`, returns `Image` records. Deduped by hash.
4. Section-agnostic guarantee (PARSE-02): the parser never requires a "title" or "ingredients" section. A `.docx` with no headings produces a single `body` section. A `.docx` with all headings produces a stack of named sections. Tested explicitly.
5. `docbuilder validate <path>` command: parses a single `.docx`, prints the IR as a Rich tree, exits 0. Lets the user inspect what the parser sees without running a full build.

**Verification:**
- Parser unit tests with 5+ golden `.docx` fixtures in `tests/fixtures/`:
  - Pure flowing text (no headings)
  - Standard recipe (title + ingredients + steps)
  - Recipe with a hero image + multiple inline images
  - Recipe with tables (degraded to text — tables aren't in v1 IR)
  - Recipe with accented French characters
- Image extraction: identical image in two recipes produces one file on disk + two `Image` records pointing at it
- Section role heuristic: `Ingrédients` (with the é) gets role `ingredients`; `Step-by-step` gets role `body` (not steps — only exact "steps" / "method" matches win)

### 01-03: Template engine + render (HTML + PPTX)

**Tasks:**

1. Template directory layout in `templates/`:
   ```
   templates/
   ├── simple/
   │   ├── template.json         # name, description, fields, html_renderer, pptx_renderer
   │   ├── render_html.py        # def render(recipe, ctx) -> str (HTML)
   │   └── render_pptx.py        # def render(recipe, ctx, slide) -> None (mutates slide)
   ├── image-left/
   │   └── ...
   ├── image-top/
   │   └── ...
   ├── two-column/
   │   └── ...
   └── cover/
       └── ...
   ```
   Python renderers (not Jinja2) so each template has full control over both HTML and PPTX output. The `template.json` declares which fields it uses so the build can warn if a recipe is missing data.
2. Jinja2 wrapper templates in `templates/_layout/` for the page chrome (header, footer, page numbers) and the TOC. These wrap the per-recipe renderer output.
3. Template assignment resolver in `src/docbuilder/templates/assign.py`: `assign_recipe(recipe, config) -> Template`. Lookup order: per-recipe override → per-folder default → global default. Logs the chosen template at info level.
4. HTML render in `src/docbuilder/render/html.py`: for each recipe, calls its template's `render_html(recipe, ctx)` to get the recipe HTML, wraps it in the section's divider page, wraps that in the page chrome, writes to `.build/book/pages/<section>/<recipe_id>.html`. Builds the index page from the folder tree, with hyperlinks to each section divider and each recipe.
5. PPTX render in `src/docbuilder/render/pptx.py`: creates a `Presentation()` with the book page size (default A5 landscape or 6"x9" portrait — configurable). For each section, inserts a divider slide using the `cover` template style. For each recipe, inserts a slide and calls its template's `render_pptx(recipe, ctx, slide)` which mutates the slide in place (adds text frames, images, etc.). The TOC slide is built from the folder tree with `slide-link` style hyperlinks to each section/recipe slide.
6. Image embedding: PPTX renderer reads from `.build/book/images/<sha256>.<ext>` and calls `slide.shapes.add_picture(...)`. Aspect ratio preserved (EMUs from IR are honored; missing EMUs → fit to placeholder).
7. Output directory write: atomic. Build to `.build/book/.tmp/` first, rename to `.build/book/` on success. If the build fails partway, the previous successful build is untouched.
8. `docbuilder clean` command: removes `.build/`. Optional `--keep-images` to keep the image cache.

**Verification:**
- Each of the 5 templates renders a known fixture recipe to a known HTML string (snapshot test) and a known PPTX slide shape (parse the `.pptx` back with `python-pptx` and assert slide count, text content, image count, positions)
- Assignment resolver: recipe override beats folder default beats global; missing folder default falls through to global; missing global raises a clear error
- TOC integrity: the number of section dividers + 1 (TOC slide) + N (recipe slides) equals `1 + len(sections) + sum(recipes per section)` for both HTML and PPTX
- Build idempotency: running `docbuilder build` twice with no source changes produces byte-identical outputs (modulo timestamps in the TOC if any)
- File watcher test: dropping a new `.docx` into `data/Recettes/Desserts/` and re-running produces a new slide in the right section

## Out of Scope (v1)

- **OAuth / Google API** — not in v1. The user opens the `.pptx` in Google Slides manually if they want.
- **Re-syncing from Drive** — the local folder IS the source. If the user wants a "pull from Drive" feature later, it's a v1.x addition.
- **Edit engine / global edits** — replaced by template editing in git. `docbuilder build` is the "edit" command.
- **PDF export from the tool** — the user prints to PDF from PowerPoint/Keynote, or imports to Google Slides and exports to PDF there.
- **Image optimization (resize, format conversion)** — pass-through. If a `.docx` has a 10 MB image, the `.pptx` has a 10 MB image. Pillow can be added in v1.x if it becomes a problem.
- **Recipe-specific parsing (auto-detect Ingredients vs Steps beyond the simple heading match)** — v1 uses the simple heading match. A more sophisticated heuristic is a v2 feature.
- **Section dividers with page numbers** — PPTX page numbers are not stable across editors. HTML pages don't have real page numbers. The TOC entries show recipe title + section name; that's the v1 contract.
- **Watch mode (auto-rebuild on file change)** — v1.x. Run `docbuilder build` manually.

## v1.x Seams (documented for future work, not implemented)

- `docbuilder pull` — Drive API re-export into the local folder, for when a recipe Doc was edited and the user wants to refresh the local `.docx`
- `python-pptx` upgrade to also produce an EPUB or MOBI (for e-readers)
- `docbuilder build --pdf` — local PDF via weasyprint or Chrome headless, for users who don't want the PowerPoint round-trip
- Watch mode (`docbuilder watch`) — rebuild on file change
- Localized CLI / error messages (French)
- Image optimization via Pillow
- Multi-folder source support (e.g., a `Bonus/` and an `Autres/` source both contributing to the same book)
- Per-folder cover images (different cover for each section)
- Table support in the IR (currently degraded to text)

## Open Questions (for the user to confirm before planning starts)

1. **Book page size** — A5 landscape? 6"x9" portrait (US trade paperback trim)? US Letter? Should be a config value; the default just needs to be picked.
2. **Default template** — `simple` (just text) seems safe, but a lot of the user's recipes have hero images, so the default might be better as `image-top`. Easy to flip later; just picking the right first-impression.
3. **`Recette Ancien Format/` handling** — include in the build (with a "this may be inconsistent" warning in the log), exclude by default, or include but render with a stripped-down `simple` template? Recommend: include with a warning, default template `simple`.
4. **Recipe ID stability** — derive from `.docx` filename (e.g., `data/Recettes/Desserts/tarte-au-citron.docx` → `recipe_id = "tarte-au-citron"`)? Filenames are user-controlled and could change; alternative is content hash. Filename is simpler and the user has 9 subfolders of stable filenames. Going with filename unless the user objects.

## Source Reference (what changed from the old plan)

- **PROJECT.md** "What This Is" — still mostly accurate (recipe Docs → book artifact) but the artifact is now a local `.pptx`, not a Google Slides deck. Will need a one-sentence update when we commit.
- **REQUIREMENTS.md** — 41 v1 requirements collapse to ~15. The surviving ones are listed in the "Requirements Covered" table above.
- **ROADMAP.md** — 5 phases → 1 phase. The whole Edit Engine, Slides integration, OAuth, PDF export, and image-upload-to-Drive pipeline are removed.
- **STATE.md** — current_phase changes from 1-Foundation (auth, sync) to 1-Build (local). Status remains `planning` until the new plan is approved.
- **research/STACK.md / ARCHITECTURE.md** — Slides API removed from the stack. `python-pptx` added. The image-upload-to-Drive pattern is gone. The asymmetric-API-driven "IR + manifest" architecture is gone (the IR is still there, but it lives in-memory only — no manifest, no state file beyond the build output dir).
- **.planning/phases/01-foundation/01-CONTEXT.md** — still describes the old OAuth/sync design. Will be rewritten when the pivot is committed.
- **.planning/phases/01-foundation/01-DISCUSSION-LOG.md** — audit trail of the old decisions. Will be preserved as-is (audit trails shouldn't be rewritten).

---

*Plan drafted: 2026-07-18, in response to user request for offline build with 3-5 templates + folder-hierarchy TOC + local .pptx output (no Google API in the tool).*
