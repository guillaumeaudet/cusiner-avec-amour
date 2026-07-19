# Architecture Research

**Domain:** Local document build pipeline (`.docx` → `.pptx` + HTML preview)
**Project:** DocBuilder
**Researched:** 2026-07-19
**Confidence:** HIGH (architecture validated against locked stack and the new local-only `01-PLAN.md` in `oldplan/`; technical capabilities verified against `python-pptx` 1.0.0 and `python-docx` 1.2.0 docs)

---

## 1. Standard Architecture (Recommended for DocBuilder v1)

### 1.1 System Overview

The canonical pattern for a "many-source-files → one-target-artifact" build pipeline is a **three-stage pipeline with a typed Intermediate Representation (IR) as the linchpin**. This is the same shape used by static site generators (Hugo, Jekyll), documentation toolchains (Sphinx, MkDocs), and document converters (Pandoc). The IR is what decouples "what does the source look like" from "what does the output look like" — without it, every renderer would have to re-parse the source, and adding a new output format would mean re-parsing N times.

For DocBuilder specifically, the pipeline is:

```
                        ┌───────────────────────────────────────────────┐
                        │                  CLI Layer                    │
                        │  (Typer: build | validate | clean)             │
                        └───────────────────────┬───────────────────────┘
                                                │ raw argv
                                                ▼
                        ┌───────────────────────────────────────────────┐
                        │               Config Layer                   │
                        │  docbuilder.toml → Config (pydantic)          │
                        │  (source, toc.order, templates.*, output.*)   │
                        └───────────────────────┬───────────────────────┘
                                                │ Config
                                                ▼
        ┌───────────────────────────────────────────────────────────────────┐
        │                         INGEST STAGE                                │
        │  FolderWalker                                                      │
        │  data/Recettes/<Section>/<slug>.docx  →  BookTree{Section, Recipe}  │
        │  (paths only, no parsing yet)                                      │
        └───────────────────────────────────┬───────────────────────────────┘
                                            │ BookTree
                                            ▼
        ┌───────────────────────────────────────────────────────────────────┐
        │                          PARSE STAGE                               │
        │  parse_recipe(path) → Recipe IR                                    │
        │  extract_images(doc) → Image (bytes → .build/book/images/)        │
        │  dedup by sha256 across all recipes                                │
        │                                                                     │
        │  Output:  List[Recipe] (in-memory)                                 │
        │           + image files written to disk                            │
        └───────────────────────────────────┬───────────────────────────────┘
                                            │ List[Recipe]
                                            ▼
        ┌───────────────────────────────────────────────────────────────────┐
        │                         ASSIGN STAGE                               │
        │  assign_recipe(recipe, config) → Template                          │
        │  lookup order:  recipe override → folder default → global default  │
        └───────────────────────────────────┬───────────────────────────────┘
                                            │ (Recipe, Template)
                ┌───────────────────────────┴───────────────────────────┐
                ▼                                                       ▼
┌─────────────────────────────────┐               ┌─────────────────────────────────┐
│         RENDER STAGE            │               │         RENDER STAGE            │
│  HTML Renderer                  │               │  PPTX Renderer                  │
│  template.render_html(...)      │               │  template.render_pptx(...)      │
│  → page HTML + index + TOC      │               │  → slides + hyperlinks          │
└────────────────┬────────────────┘               └────────────────┬────────────────┘
                 │ bytes                                                │ bytes
                 └────────────────────────┬──────────────────────────────┘
                                          ▼
                ┌─────────────────────────────────────────────────────────┐
                │                     OUTPUT STAGE                         │
                │  atomic write:   .build/book/.tmp/  →  .build/book/      │
                │  (rename on success; previous build untouched on fail)   │
                └─────────────────────────────────────────────────────────┘
```

**Key architectural property:** *the build is a pure function of three inputs on disk* — `data/Recettes/`, `templates/`, and `docbuilder.toml`. No hidden state, no incremental manifest, no caches between runs. Each `docbuilder build` is a complete rebuild from scratch. This is what makes the build cheap (~seconds for a 100-recipe book) and what makes `docbuilder watch` and `docbuilder validate` trivial to add.

### 1.2 Component Responsibilities

| Component | Owns | Talks To | Pure? |
|-----------|------|----------|-------|
| `cli` | Subcommand routing, exit codes, Rich output | `config`, `ingest`, `parse`, `render`, `output` | No (side-effects at the entrypoint only) |
| `config` | `docbuilder.toml` parse, validation, defaults | stdlib `tomllib`, `pydantic` | Yes (input → Config) |
| `ingest.folder_walker` | Recursive walk, `Section`/`Recipe` discovery, skip rules, legacy-folder warnings | stdlib `pathlib` | Yes (paths → BookTree) |
| `ir.models` | Pydantic v2 schema (`Recipe`, `Section`, `Block`, `TextRun`, `Image`, `StyleHint`) | `pydantic` | Yes (data definitions) |
| `ir.parser` | `.docx` → `Recipe` (paragraphs, runs, headings, lists, images) | `python-docx`, `ir.models`, `ir.images` | Yes (no I/O beyond reading the input `.docx`) |
| `ir.images` | Inline image extraction, sha256 dedup, write to `.build/book/images/` | `python-docx`, `hashlib` | Mostly (writes images to disk as a side-effect) |
| `templates.loader` | Discover built-in + user templates, load `template.json`, import `render_html.py` + `render_pptx.py` | `importlib`, `pathlib` | Yes (templates/ → Template objects) |
| `templates.assign` | Resolve which template applies to each recipe | `config`, `templates.loader` | Yes (Recipe + Config → Template) |
| `render.html` | Generate `index.html`, section dividers, per-recipe pages, TOC links | templates, `jinja2` (for chrome only) | Mostly (writes HTML files as a side-effect) |
| `render.pptx` | Generate `book.pptx`: TOC slide, section dividers, recipe slides, internal hyperlinks | `python-pptx`, templates | Mostly (writes `.pptx` as a side-effect) |
| `output.writer` | Atomic build (`mkdir .tmp/` → write → rename to target) | stdlib `os`, `pathlib` | Yes (target dir → populated dir) |

**Boundary discipline:** every layer is a pure function over its inputs except the three "writers" (`ir.images`, `render.html`, `render.pptx`) which write to a *staging* directory (`.build/book/.tmp/`). The atomic rename is the only side-effect that touches the final output. This means a partial failure never corrupts a previous successful build.

### 1.3 Recommended Project Structure

```
docbuilder/
├── pyproject.toml                  # uv-managed deps; python>=3.11
├── docbuilder.toml                 # user config (source, toc, templates, output)
├── README.md
├── data/
│   └── Recettes/                   # source folder (user-owned, not committed recipe content)
│       ├── Desserts/
│       │   └── tarte-au-citron.docx
│       └── …
├── templates/                      # user-extensible templates
│   ├── simple/
│   │   ├── template.json           # {name, description, fields, html_renderer, pptx_renderer}
│   │   ├── render_html.py          # def render(recipe, ctx) -> str
│   │   └── render_pptx.py          # def render(recipe, ctx, slide) -> None
│   ├── image-top/…
│   ├── image-left/…
│   ├── two-column/…
│   └── cover/…
├── src/
│   └── docbuilder/
│       ├── __init__.py
│       ├── __main__.py             # python -m docbuilder
│       ├── cli.py                  # Typer app: build / validate / clean
│       ├── config.py               # Config model (pydantic); load_docbuilder_toml()
│       ├── logging.py              # Rich handler, default level
│       ├── ingest/
│       │   ├── __init__.py
│       │   ├── folder_walker.py    # walk → BookTree
│       │   └── book_tree.py        # BookTree, Section, RecipeStub dataclasses
│       ├── ir/
│       │   ├── __init__.py
│       │   ├── models.py           # Recipe, Section, Block, TextRun, Image, StyleHint
│       │   ├── parser.py           # parse_recipe(path) -> Recipe
│       │   ├── images.py           # extract_images(doc, build_dir) -> list[Image]
│       │   └── section_role.py     # heading-match heuristic
│       ├── templates/
│       │   ├── __init__.py
│       │   ├── loader.py           # discover + load templates
│       │   ├── assign.py           # assign_recipe(recipe, config) -> Template
│       │   └── _builtins/          # 5 default templates ship here as package data
│       │       ├── simple/
│       │       ├── image-top/
│       │       ├── image-left/
│       │       ├── two-column/
│       │       └── cover/
│       ├── render/
│       │   ├── __init__.py
│       │   ├── html.py             # write HTML book
│       │   ├── pptx.py             # write .pptx book
│       │   ├── toc.py              # build TOC tree from BookTree
│       │   └── chrome/             # Jinja2 wrappers for page chrome
│       │       ├── _layout.html.j2
│       │       ├── _section_divider.html.j2
│       │       └── _toc.html.j2
│       └── output/
│           ├── __init__.py
│           ├── writer.py           # atomic_write(target_dir, populate_fn)
│           └── paths.py            # build_paths(config) -> BuildPaths
└── tests/
    ├── fixtures/                   # 5+ golden .docx (see §3.2)
    │   ├── pure_text.docx
    │   ├── standard_recipe.docx
    │   ├── hero_image_recipe.docx
    │   ├── tables_recipe.docx
    │   ├── accented_french.docx
    │   └── shared_image_source/    # 2 .docx files referencing the same image bytes
    ├── unit/
    │   ├── test_parser.py
    │   ├── test_section_role.py
    │   ├── test_images.py
    │   ├── test_config.py
    │   ├── test_assign.py
    │   └── test_loader.py
    ├── integration/
    │   ├── test_build_html.py      # parse + render → assert HTML structure
    │   ├── test_build_pptx.py      # parse + render → re-parse .pptx, assert slides
    │   ├── test_toc_integrity.py
    │   ├── test_atomic_write.py
    │   └── test_idempotency.py
    └── snapshots/                  # golden HTML strings per template
```

**Structure rationale:**
- **`ingest`/`ir`/`templates`/`render`/`output`** maps 1:1 to the pipeline stages. Anyone reading the folder structure can describe the data flow without opening a file.
- **Templates are split into `_builtins/` (shipped as package data) and `templates/` (user-extensible on disk).** Same interface, different resolution path.
- **`render/chrome/` holds Jinja2 templates; the rest of rendering is Python.** This makes the "what is a template, what is a renderer" boundary obvious in the file tree.
- **`output/paths.py` returns a `BuildPaths` value object** so writers never hard-code `.build/book/`.

---

## 2. Architectural Patterns

### 2.1 Pattern: Pipeline with Typed IR as the Linchpin (HIGH value, mandatory)

**What:** Source files → IR (in-memory, fully typed) → Renderers → Output files. The IR is the single source of truth that all renderers consume.

**When to use:** Always, for any pipeline that takes N inputs and produces M outputs. This is the standard pattern in compilers, static site generators, document converters, and data pipelines.

**Trade-offs:**
- ✅ Adding a new output format (e.g., PDF, EPUB) does not require re-parsing — just add another renderer that consumes the IR.
- ✅ The IR is fully testable without any output format (PARSE-05 in the requirements).
- ✅ Pydantic v2 makes the IR self-documenting, validatable, and serializable for debug dumps (`recipe.model_dump_json()`).
- ⚠️ One extra layer of indirection; small projects may not need it. *For DocBuilder, it's justified because (a) 3-5 templates each produce 2 outputs, (b) the IR doubles as a `docbuilder validate` debug artifact.*

**Example:**
```python
# ir/parser.py
def parse_recipe(path: Path) -> Recipe:
    doc = Document(path)
    images = extract_images(doc, build_dir=...)
    sections = [parse_section(p, role_heuristic) for p in doc.paragraphs]
    return Recipe(
        recipe_id=path.stem,
        source_path=path,
        title=sections[0].heading or path.stem,
        sections=sections,
        images=images,
    )

# render/html.py and render/pptx.py both consume Recipe
def render(recipe: Recipe, template: Template, ctx: BuildContext) -> None: ...
```

### 2.2 Pattern: Per-Template Python Renderers (HIGH value for this domain)

**What:** Each template is a folder containing `template.json` (declaration) + `render_html.py` + `render_pptx.py` (Python functions). The build calls into the template's Python; the template does NOT just produce a string the host then places in the output.

**When to use:** Whenever the output format is non-trivial (PPTX, PDF, EPUB) and the renderer needs imperative control over the output. Not appropriate for plain text/HTML output where Jinja2 alone suffices.

**Trade-offs:**
- ✅ PPTX rendering *requires* imperative `python-pptx` calls (slide creation, shape placement, image insertion, hyperlinks). Pure Jinja2 is a non-starter.
- ✅ Each template has full control over both HTML and PPTX output, can declare which `Image`/block types it consumes, and can opt out of unsupported constructs (e.g., a template can refuse `Block.kind == "table"` and fall back to text).
- ✅ Adding a template is just dropping a folder in `templates/` — no host code change.
- ⚠️ Templates import `docbuilder.ir.models`, so they're coupled to the IR schema. A breaking change to the IR is a breaking change for templates. *Mitigation: keep the IR minimal (PARSE-02), document it as the public schema, and version it if it ever needs to change.*

**Template contract (the interface every template implements):**
```python
# templates/<name>/render_html.py
def render(recipe: Recipe, ctx: BuildContext) -> str:
    """Return the HTML for this recipe (no <html>/<body> wrapper — the chrome adds that)."""
    ...

# templates/<name>/render_pptx.py
def render(recipe: Recipe, ctx: BuildContext, slide: Slide) -> None:
    """Mutate `slide` in place: add text frames, images, etc."""
    ...
```

### 2.3 Pattern: Atomic Build via `.tmp/` Rename (HIGH value, mandatory)

**What:** Every output write goes to a staging directory (`.build/book/.tmp/`). On full success, atomically rename `.tmp/` → target. On any error, the staging dir is removed and the previous target is untouched.

**When to use:** Always, for any build that produces multiple files and must remain runnable during/after partial failures.

**Trade-offs:**
- ✅ "Failed build" never leaves the user with a half-written `.pptx` they can't open in PowerPoint.
- ✅ Idempotent: re-running after a failure produces the same result.
- ⚠️ Costs one extra directory move on success. Trivial on local filesystems.
- ⚠️ `.pptx` itself is a zip; partial writes would also be un-openable. The atomic rename is a defense-in-depth, not a substitute for robust error handling inside the renderer.

**Example:**
```python
# output/writer.py
def atomic_build(target: Path, populate: Callable[[Path], None]) -> None:
    tmp = target.with_suffix(target.suffix + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        populate(tmp)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    if target.exists():
        shutil.rmtree(target)
    tmp.rename(target)
```

### 2.4 Pattern: Image Dedup by sha256 (MEDIUM value, justified here)

**What:** All images are hashed on first extraction. The bytes are written to `.build/book/images/<sha256>.<ext>` once, and every `Image` IR record references that file. Multiple recipes can share the same image bytes; only one file lives on disk.

**When to use:** Any pipeline that ingests images from multiple sources and outputs to a single artifact.

**Trade-offs:**
- ✅ A recipe book that reuses the same hero image across 5 sections produces 1 file on disk, not 5.
- ✅ `book.pptx` size stays bounded.
- ⚠️ Two semantically different images that happen to have the same bytes will be shared. For recipes this is a non-issue (no one ships the same image under different alt texts); for adversarial inputs, document the assumption.

**Example:**
```python
# ir/images.py
def extract_images(doc: Document, images_dir: Path) -> list[Image]:
    images_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, Path] = {}
    out: list[Image] = []
    for shape in doc.inline_shapes:
        part = shape.image_part
        blob = part.blob
        h = hashlib.sha256(blob).hexdigest()
        ext = part.partname.ext  # e.g., "png"
        local = images_dir / f"{h}{ext}"
        if h not in seen:
            local.write_bytes(blob)
            seen[h] = local
        out.append(Image(local_path=seen[h], sha256=h,
                         width_emu=shape.width, height_emu=shape.height,
                         content_type=part.content_type, alt_text=...))
    return out
```

### 2.5 Pattern: Pydantic v2 IR with Strict Optionals (HIGH value, justified here)

**What:** The IR is defined entirely in pydantic v2 with `Literal` types for enums and explicit `None` defaults for optional fields. Every recipe-parsing decision becomes a type signature.

**When to use:** Any time the IR is the contract between layers (parser ↔ renderers ↔ templates).

**Trade-offs:**
- ✅ Type-checker-friendly, IDE autocomplete works in templates that import `Recipe`.
- ✅ `model_dump_json()` gives a free debug artifact for `docbuilder validate`.
- ✅ Validation errors point at the exact field, which is invaluable when `.docx` files are dirty.
- ⚠️ Validation cost is non-zero. For ~100-recipe books, irrelevant. For ~10k, profile.

### 2.6 Pattern: Per-BuildContext Object (MEDIUM value, recommended)

**What:** Every renderer signature is `(recipe, ctx)` (or `(recipe, ctx, slide)` for PPTX). `ctx` carries the `Config`, image-cache paths, the `BookTree`, and a logger handle. Renderers never close over module-level state.

**When to use:** Any pipeline where the renderer needs access to cross-cutting concerns (config, paths, logger, count of recipes for "X of N" progress).

**Trade-offs:**
- ✅ Adding "the book title" or "the output paths" to renderers is a `ctx` field, not a function-signature change.
- ✅ Templates can read `ctx.config` to opt into config-driven behavior (e.g., a `image-top` template that checks `config.templates.folders` for a per-folder image).
- ⚠️ One extra argument to pass. Negligible.

```python
@dataclass
class BuildContext:
    config: Config
    paths: BuildPaths            # .build/book, .build/book/.tmp, .build/book/images
    tree: BookTree               # for TOC and section lookups
    logger: logging.Logger
    started_at: datetime
```

### 2.7 Pattern: Fail-the-Whole-Build on Parse Error (explicit policy)

**What:** If any `.docx` fails to parse, the build aborts with a Rich-formatted error pointing at the offending file, and no output is written.

**When to use:** Personal tools where the user *is* the operator and partial success is more confusing than a clean failure.

**Trade-offs:**
- ✅ User sees the exact broken file immediately.
- ✅ "Build succeeded but the new recipe is missing" failures are impossible.
- ⚠️ A single bad file blocks the whole book. For v1 this is correct; if v1.x needs CI use, add `--keep-going` to skip-and-warn.

**This is not a pattern in most build systems** (Make, Sphinx, Hugo all keep going by default), but for a personal tool the noise-to-signal ratio favors hard fail.

---

## 3. Data Flow

### 3.1 `docbuilder build` — the main flow

```
argv: ["build"]
   ↓
cli.build()
   ↓
config = load_docbuilder_toml()                  # src/docbuilder/config.py
   ↓
tree = walk_source_folder(config.source.path)    # src/docbuilder/ingest/folder_walker.py
                                                #   → BookTree{Section{name, slug, recipes: [RecipeStub{path, slug}]}}
   ↓
ctx = BuildContext(config, paths=build_paths(), tree=tree, logger=...)
   ↓
# Stage 1: parse all recipes (in-memory IRs + images written to staging)
recipes: list[Recipe] = []
images_dir = ctx.paths.tmp / "images"
for section in tree.sections:
    for stub in section.recipes:
        recipe = parse_recipe(stub.path)        # src/docbuilder/ir/parser.py
        recipe.images = extract_images(recipe._doc, images_dir)  # src/docbuilder/ir/images.py
        recipe.template = assign_recipe(recipe, config)  # src/docbuilder/templates/assign.py
        recipes.append(recipe)
   ↓
# Stage 2: render HTML into staging
html_root = ctx.paths.tmp
write_index(html_root, tree, recipes)           # src/docbuilder/render/html.py
for section in tree.sections:
    write_section_divider(html_root / "pages" / section.slug, section)
    for recipe in section.recipes:
        html = recipe.template.render_html(recipe, ctx)
        (html_root / "pages" / section.slug / f"{recipe.recipe_id}.html").write_text(html)
   ↓
# Stage 3: render PPTX into staging
prs = Presentation()                            # python-pptx
prs.slide_width, prs.slide_height = book_page_size(config.output)
add_toc_slide(prs, tree, recipes, ctx)          # text frame + target_slide hyperlinks
for section in tree.sections:
    add_section_divider_slide(prs, section, ctx) # uses 'cover' template
    for recipe in section.recipes:
        slide = add_blank_slide(prs)
        recipe.template.render_pptx(recipe, ctx, slide)
prs.save(ctx.paths.tmp / "book.pptx")
   ↓
# Stage 4: atomic rename
atomic_rename(ctx.paths.tmp, ctx.paths.target)   # src/docbuilder/output/writer.py
   ↓
print("✓ Built .build/book/ in 3.2s")
```

### 3.2 `docbuilder validate <path>` — single-recipe IR dump

```
argv: ["validate", "data/Recettes/Desserts/tarte-au-citron.docx"]
   ↓
recipe = parse_recipe(Path(argv[1]))
   ↓
print_rich_tree(recipe.model_dump())             # Rich Tree view of the IR
   ↓
exit 0
```

No staging, no output, no atomic rename. Pure parser test. Useful for "what does the parser see in this file?" debugging. Lives in 01-02 per the new `01-PLAN.md`.

### 3.3 `docbuilder clean` — output teardown

```
argv: ["clean", "--keep-images"]
   ↓
shutil.rmtree(".build/book") unless --keep-images else preserve .build/book/images/
   ↓
exit 0
```

### 3.4 Internal data shapes (the contracts between stages)

```python
# Stage 1 → Stage 2: BookTree
@dataclass
class BookTree:
    root: Path
    sections: list[Section]                     # ordered per config.toc.order

@dataclass
class Section:
    name: str                                    # "Desserts"
    slug: str                                    # "desserts" (URL-safe)
    path: Path                                   # data/Recettes/Desserts
    recipes: list[RecipeStub]
    template_override: str | None                # from config.templates.folders
    is_legacy: bool                              # True if "Recette Ancien Format"

@dataclass
class RecipeStub:
    path: Path                                   # tarte-au-citron.docx
    slug: str                                    # "tarte-au-citron"
    template_override: str | None                # from config.templates.recipes

# Stage 2 → Stage 3: Recipe IR (pydantic v2)
class Recipe(BaseModel):
    recipe_id: str
    source_path: Path
    title: str
    sections: list[Section]
    images: list[Image]                          # by-reference; bytes on disk
    template_name: str                           # resolved in assign step

# Stage 3: BuildContext (carried through all renderers)
@dataclass
class BuildContext:
    config: Config
    paths: BuildPaths
    tree: BookTree
    logger: logging.Logger
    started_at: datetime
```

---

## 4. Build Order & Dependencies

### 4.1 The proposed 3-sub-plan order (validated)

The new `oldplan/.planning/phases/01-foundation/01-PLAN.md` proposes:

| Sub-plan | Deliverable | Depends on |
|----------|-------------|------------|
| **01-01** Scaffold + config + folder walker | `cli` runs, `docbuilder.toml` loads, `BookTree` returned from `data/Recettes/` | (nothing) |
| **01-02** Parser + IR + image extraction | `parse_recipe(path) -> Recipe` works on all 5 fixtures, image dedup verified | 01-01 (for `Config` types and the paths the parser will live in `src/`) |
| **01-03** Template engine + render | `docbuilder build` produces both outputs; templates load; assignment resolves; atomic write works | 01-01 (config + tree), 01-02 (IR) |

**Verdict: this order is correct.** The dependency chain is linear (01-01 → 01-02 → 01-03) and each sub-plan has a clear, demoable end state. 01-01 produces a runnable CLI that can already list sections. 01-02 produces a parser that can be exercised via `docbuilder validate`. 01-03 produces the full book. The "validate early, demo often" property holds.

### 4.2 Critical path within each sub-plan

**01-01 (scaffold):**
1. `pyproject.toml` + `uv sync` (Day 0)
2. `cli.py` Typer shell with the three subcommands (stubs)
3. `config.py` + Config model — `docbuilder.toml` loads
4. `ingest/folder_walker.py` — produces a `BookTree` from `data/Recettes/`
5. README

`validate` and `clean` are stubs in 01-01; `validate` becomes real in 01-02, `clean` becomes real in 01-03.

**01-02 (parser + IR):**
1. `ir/models.py` (Pydantic schemas)
2. `ir/section_role.py` (heading-match heuristic) — pure function, testable in isolation
3. `ir/parser.py` (paragraphs → IR blocks)
4. `ir/images.py` (extract + dedup) — needs staging dir, so depends on `output/paths.py`
5. Wire `docbuilder validate <path>` to print the IR via Rich

The order within 01-02 is "models → heuristic → parser → images" so each step has a smaller blast radius when it breaks.

**01-03 (templates + render):**
1. `templates/loader.py` (discovery)
2. `templates/_builtins/{simple,image-top,image-left,two-column,cover}/` (ship the 5 defaults)
3. `templates/assign.py` (resolution chain)
4. `render/chrome/*.j2` (Jinja2 page wrappers)
5. `render/html.py` (per-recipe pages + index)
6. `render/pptx.py` (presentation + slides + hyperlinks)
7. `output/writer.py` (atomic build)
8. `docbuilder clean` (real implementation)

The 5 default templates are the longest single sub-task; consider landing `simple` and `cover` first, then the other 3 in a follow-on.

### 4.3 What depends on what (graph view)

```
cli ──→ config ──→ ingest ──→ tree
                       │
                       └────→ ir/parser ──→ Recipe
                                          │
ir/models ◄───────────────────────────────┘
   │
   └─→ templates/assign ◄──── config
                       │
                       └────→ render/html ──→ output/writer
                                          │
                       └────→ render/pptx ─┘

templates/_builtins/* ──→ templates/loader
user templates/    ─────┘
```

The `ir/models` module is a foundation: parser, renderers, and templates all import it. Locking its shape early in 01-02 prevents cascades.

### 4.4 Suggested improvements to the 3-sub-plan structure

| # | Suggestion | Where | Why |
|---|-----------|-------|-----|
| 1 | **Add a `BookTree` IR (in `ingest/book_tree.py`)** as a first-class type | 01-01 | Today the plan describes "tree of `Section` → `Recipe`" informally. Naming it makes 01-03 cleaner — renderers iterate over `BookTree.sections`, not a raw folder walk. |
| 2 | **Define `BuildContext` and `BuildPaths` in 01-03** (or as a tiny 01-01 add-on) | 01-01 or 01-03 | Renderers in 01-03 will need both. Putting them in 01-01 with stubs prevents 01-03 from retrofitting. |
| 3 | **Make `output/paths.py` real in 01-01** | 01-01 | `ir/images.py` in 01-02 needs to write to `.build/book/.tmp/images/`. If `BuildPaths` doesn't exist in 01-02, the parser will hard-code a path. |
| 4 | **Treat `docbuilder validate` as a 01-02 deliverable** (not 01-03) | 01-02 | Validate is "parser output" — it should be live as soon as the parser is live, not after renderers exist. |
| 5 | **Document the "fail-the-whole-build" policy in 01-01** (README, error message) | 01-01 | A user-facing policy decision. Better stated up-front than discovered mid-build. |
| 6 | **Ship a `template.json` schema as a Pydantic model in 01-03** | 01-03 | Templates are user-extensible; a `TemplateManifest` model lets the loader fail loudly on malformed templates instead of at render time. |
| 7 | **Add a `recipes.fixtures` task in 01-02** to synthesize the 5+ golden `.docx` fixtures | 01-02 | The plan calls for fixtures but not for *how* they're produced. A small `tests/fixtures/build_fixtures.py` script (using `python-docx` itself) is reproducible and keeps the repo small. |

None of these change the 3-sub-plan structure — they're tightening seams within the existing scope.

---

## 5. Validation of the Proposed Architecture

### 5.1 What the new `01-PLAN.md` gets right

- **The 3-stage ingest → parse+IR → render split** is the canonical pipeline shape. (See §1.1.)
- **IR as the linchpin** — single source of truth, fully testable, decoupling parser from renderers. (See §2.1.)
- **Per-template Python renderers** — correct for PPTX (which needs imperative calls) and for letting templates declare capability. (See §2.2.)
- **Atomic build via `.tmp/` rename** — correct defense-in-depth. (See §2.3.)
- **Image dedup by sha256** — correct for a recipe book with shared hero images. (See §2.4.)
- **Folder hierarchy IS the TOC** — exploits a known-clean source structure. Avoids a heuristic the user already has data for. (Captured in `01-PLAN.md` "Goal" section.)
- **No manifest / no incremental state** — each build is a pure function of disk state. This is *the* load-bearing property that makes the architecture simple.

### 5.2 What's missing or implicit (the seams I had to infer)

| Implicit assumption | Made explicit in this doc at |
|---------------------|------------------------------|
| `BookTree` exists as a type | §1.2, §3.4 |
| `BuildContext` / `BuildPaths` | §2.6, §3.4 |
| Image dedup is a *cross-recipe* pre-pass, not per-recipe | §1.1, §2.4 |
| Template discovery has a fallback (user `templates/` → builtins) | §1.3, §2.2 |
| PPTX hyperlinks use `shape.target_slide = other_slide` (verified API) | §6.1 |
| Error policy: fail-the-whole-build | §2.7 |
| Template assignment lives in `templates/assign.py` (not in config, not in parser) | §1.2 |

### 5.3 What is genuinely missing (recommend adding)

| # | Missing piece | Where it belongs | Effort |
|---|---------------|------------------|--------|
| 1 | **Static assets for HTML preview** (CSS, maybe a tiny bit of JS for keyboard nav) | 01-03, `render/chrome/static/` | Small — one stylesheet is enough for v1 |
| 2 | **Image extraction order** (cross-recipe pre-pass) | 01-02, called out in `ir/images.py` docstring | Already implicit; just document it |
| 3 | **`--keep-going` flag** (skip-and-warn instead of fail) | 01-01 or 01-03 | Trivial; nice-to-have for v1 |
| 4 | **Test fixture generator** (`tests/fixtures/build_fixtures.py`) | 01-02 | Small; reproducibility win |
| 5 | **`docbuilder.toml` schema validation error messages** | 01-01 | Pydantic gives this for free, just style the output |
| 6 | **Build summary / report** (count of sections, recipes, images, total time) | 01-03 | Rich table at the end; high user value |
| 7 | **`docbuilder.toml` `[toc].order` resolution** (config → alphabetical fallback, with `Recette Ancien Format` last if not listed) | 01-01 | Edge case; worth a unit test |

None of these are blockers. They're tighteners.

---

## 6. Key Seams for v1.x Deferred Features

The architecture is designed so these features attach without rewriting existing code.

### 6.1 PDF export (`docbuilder build --pdf`)

**Seam:** the renderer interface. Today, every template implements `render_html(recipe, ctx) -> str` and `render_pptx(recipe, ctx, slide) -> None`. Add a third method: `render_pdf(recipe, ctx) -> Renderable` (or just have the PDF renderer call `render_html` and hand the result to WeasyPrint / Chrome headless).

**Attachment points:**
- `render/pdf.py` — new module; reads each recipe's HTML (or calls `render_html` and wraps in PDF chrome); emits `<output>/book.pdf`.
- `cli.py` — `--pdf` flag on the `build` subcommand.
- Optional: each template can override `render_pdf` for custom PDF layout (e.g., `cover` template wants a full-bleed first page).

**What does NOT change:** the IR, the parser, the image extraction, the template assignment, the BookTree. The PDF renderer is a *third* consumer of the same IR, exactly as the IR-as-linchpin pattern promises.

### 6.2 Drive re-sync (`docbuilder pull`)

**Seam:** the `IngestSource` interface. Today there is one implementation: `FolderWalker(data/Recettes/)`. Add a second: `DriveFolderWalker(folder_id, credentials)` (would require reintroducing `google-api-python-client` as an optional dep behind an `extras_require`).

**Attachment points:**
- `ingest/folder_walker.py` → renamed `ingest/local.py`; new `ingest/drive.py` (or kept in `folder_walker.py` with a `--source local|drive` flag for simplicity in v1.x).
- `cli.py` — new `pull` subcommand.
- Optional: `ingest/__init__.py` exports a `get_source(name, config) -> IngestSource` factory.

**What does NOT change:** parser, IR, renderers, templates, output. The parser doesn't care where the `.docx` bytes came from; it only cares that they look like a `.docx`. (Strictly, `DriveFolderWalker` would download to a local temp dir, then call the same `FolderWalker` over it.)

### 6.3 Watch mode (`docbuilder watch`)

**Seam:** wrapping the `build` flow. No internal change required. `docbuilder watch` is a new CLI subcommand that:
1. Uses `watchfiles` or `watchdog` to watch `data/Recettes/`, `templates/`, and `docbuilder.toml`.
2. On any change, calls `build()`.
3. Throttles to avoid rebuilds on burst writes (e.g., 300ms quiet period).

**What does NOT change:** the entire pipeline. The build is already a pure function of disk state, so re-running it is correct.

**Effort:** very small. About 30 lines in `cli.py` + a `watchfiles` dep.

### 6.4 Image optimization (Pillow)

**Seam:** the `ir/images.py` extract step. Today, `extract_images(doc, images_dir)` writes bytes verbatim. Add a `postprocess(image_bytes, hint) -> bytes` hook in the middle:

```python
for shape in doc.inline_shapes:
    blob = shape.image_part.blob
    blob = postprocess_image(blob, hint="recipe_hero")    # <— new seam
    ...
```

The `postprocess_image` function is a no-op unless `Pillow` is installed *and* a `[images] optimize = true` config flag is set. Falls back to pass-through otherwise.

**What does NOT change:** the IR, the renderers, the template API. The `Image.sha256` changes (because the bytes are re-encoded), but every `Image` record still points at the same on-disk path.

### 6.5 Multi-folder source

**Seam:** `FolderWalker` becomes `MultiFolderWalker([root1, root2, ...])`. Each root contributes its own tree; section name collisions are resolved by prefixing (e.g., `Bonus (Source A)` / `Bonus (Source B)`) or by failing loudly if the config doesn't specify a disambiguation rule.

**Attachment points:**
- `config.py` — `[source].paths` (list) instead of `[source].path` (single string).
- `ingest/folder_walker.py` — single → multi.

**What does NOT change:** parser, IR, renderers, templates, output.

### 6.6 Table support in IR

**Seam:** add `kind: Literal["text", "image", "list", "page_break", "table"]` to `Block`. Add `table: Table | None` to `Block`. Today, tables are degraded to text in the parser (per the plan's PARSE-02). v1.x changes the parser to preserve them, and templates can opt in to `render_table` (with a fallback to text for templates that don't implement it).

**What does NOT change:** the IR's other kinds, the rest of the pipeline. Templates that don't declare a `table` renderer keep working (text degradation is the safe default).

### 6.7 EPUB / MOBI export

Same seam as PDF (§6.1): another renderer module consuming the same IR.

### 6.8 Per-folder cover images

**Seam:** `Section.cover_image: Path | None` field, populated by `FolderWalker` from `<folder>/cover.{jpg,png}` if present. The `cover` template uses it if set, else falls back to a default.

**What does NOT change:** parser, IR schema for `Recipe`, other templates.

### 6.9 Per-recipe meta sidecar

**Seam:** `<recipe>.toml` sidecar next to `<recipe>.docx` carries `title`, `hidden`, `cover_template`, etc. `FolderWalker` reads the sidecar and overrides fields on the `RecipeStub` before parsing.

**What does NOT change:** parser (operates on `.docx` only), IR (just gets pre-populated fields), renderers, templates.

### 6.10 Localized CLI / French error messages

Not architectural; just a string-extraction pass. Trivial.

### 6.11 Summary table

| v1.x feature | Seam location | Lines changed in existing code | New files |
|--------------|---------------|-------------------------------|-----------|
| PDF export | `render/pdf.py` (new) + `--pdf` flag | 0 | 1-2 |
| Drive re-sync | `ingest/drive.py` (new) | 0 in core, ~5 in `ingest/__init__.py` | 1 |
| Watch mode | `cli.py` (new subcommand) | 0 | 1 (uses external `watchfiles`) |
| Image optimization | `ir/images.py` (`postprocess` hook) | ~10 | 0 (new function inside `images.py`) |
| Multi-folder source | `config.py` + `ingest/folder_walker.py` | ~10 | 0 |
| Tables in IR | `ir/models.py` + `ir/parser.py` | ~20 | 0 |
| EPUB/MOBI | `render/epub.py` (new) | 0 | 1 |
| Per-folder cover | `ingest/folder_walker.py` + `cover` template | ~5 | 0 |
| Per-recipe meta | `ingest/folder_walker.py` | ~15 | 0 |
| French CLI | string extraction | 0 (no logic change) | 0 (just locale files) |

The total "rewrite cost" of all 10 v1.x features combined is well under 100 lines of existing code. That's the property the architecture is buying.

---

## 7. Scaling Considerations

DocBuilder is a personal tool with a known upper bound (~100 recipes today, ~500 in a year). The architecture is well within comfortable limits at that scale. Below is what would break first if the user ever did grow.

| Scale | Recipes | Wall time | Bottleneck | Mitigation |
|-------|---------|-----------|------------|------------|
| Today | ~50 | ~3s | `python-pptx` slide creation | none needed |
| 10× | ~500 | ~30s | Image extraction (sha256 + write) | Parallelize per-recipe parse with `concurrent.futures.ProcessPoolExecutor` |
| 100× | ~5,000 | ~5min | `python-pptx` slide creation is the new bottleneck | Cache the empty `Presentation` skeleton; only mutate slides; consider `aspose-slides` for raw speed (commercial) |
| 1000× | ~50,000 | ~1h | Memory (all IRs in memory at once) | Stream recipes: parse-render-discard per recipe; only keep image dedup table |

**The architecture is correct for the stated scale (≤500 recipes).** Beyond that, the first move is parallelism, not redesign.

### Build-time breakdown (estimated for 100 recipes)

| Stage | Time | % | Notes |
|-------|------|---|-------|
| `walk_source_folder` | ~50ms | 2% | Pure filesystem walk |
| `parse_recipe` (100×) | ~1.5s | 50% | `python-docx` is the slow part |
| `extract_images` | ~200ms | 7% | I/O bound; trivial |
| `render_html` (100×) | ~200ms | 7% | String concat + Jinja2 |
| `render_pptx` (100×) | ~900ms | 30% | `python-pptx` slide/shape creation |
| `atomic_rename` | ~50ms | 2% | One `rename(2)` |
| **Total** | **~3s** | | dominated by `python-docx` parse |

**First bottleneck:** `python-docx` parsing. Mitigate by parsing recipes in parallel (4-8 workers) — that single change takes a 100-recipe build from 3s to ~1s.

**Second bottleneck:** `python-pptx` slide creation. Mitigate by reusing an empty `Presentation` skeleton (avoid re-creating masters per build) and by deferring `prs.save()` until the end (already the plan).

---

## 8. Anti-Patterns (don't do these)

### 8.1 Couple the parser to `python-pptx`

**What people do:** Have the parser return `python-pptx` objects directly (e.g., `parse_recipe` returns a `pptx.Slide` already populated).

**Why it's wrong:** Forces a re-parse for every new output format. The whole point of the IR is decoupling.

**Do this instead:** Parser returns a Pydantic `Recipe`. Renderers (which import `python-pptx`) take a `Recipe` and a blank `Slide` and populate the slide.

### 8.2 Stateful build / incremental state

**What people do:** Add a "manifest" or "cache" that tracks "this recipe hasn't changed since last build, skip it."

**Why it's wrong:** Adds hidden state. Two consecutive builds can produce different outputs for the same inputs (because the cache might be stale, or a dep changed). The whole "this is a pure function of disk state" property collapses. For a 3-second build, caching buys nothing.

**Do this instead:** Full rebuild every time. If the user ever hits 1000+ recipes, consider per-recipe content-hash cache for parsing only — but only if profiling proves it's needed.

### 8.3 Global mutable state in templates

**What people do:** Template module does `import docbuilder; docbuilder._last_rendered = recipe` (or some such).

**Why it's wrong:** Makes parallel rendering impossible. Makes tests order-dependent. Hides data flow.

**Do this instead:** Everything the template needs is in its function arguments (`recipe`, `ctx`, `slide`). Nothing reaches back into module-level state.

### 8.4 Hard-code template-specific logic in the render loop

**What people do:** `if recipe.template.name == "image-top": do X; elif recipe.template.name == "image-left": do Y; ...` in `render/pptx.py`.

**Why it's wrong:** Adding a template means editing the host. The whole point of per-template Python renderers is that the host doesn't know which templates exist.

**Do this instead:** `slide = template.render_pptx(recipe, ctx, slide)`. The host is a dispatcher; the template owns its behavior.

### 8.5 PPTX-output-first design

**What people do:** Build the IR around PPTX's shape model (slides, shapes, text frames) because PPTX is the deliverable.

**Why it's wrong:** Forces HTML rendering to fight the IR. Locks out PDF, EPUB, etc.

**Do this instead:** The IR models *content* (a recipe has sections, sections have blocks, blocks are text/image/list), not *layout*. Each renderer interprets the content for its format.

### 8.6 Putting recipe-specific config inside the `.docx`

**What people do:** Encourage users to set custom doc properties (e.g., "Template: image-top") inside the `.docx` file.

**Why it's wrong:** `.docx` files are user-content; the tool should not depend on or mutate them. Configuration lives in `docbuilder.toml` (file the user controls in git) and in `templates/` (file the user controls in git).

**Do this instead:** All config in `docbuilder.toml`. Per-recipe override via `[templates].recipes.<slug>`. Per-folder override via `[templates].folders.<section>`. (The `Recette Ancien Format` exception is *only* a folder-name convention, not a `.docx` mutation.)

### 8.7 Treating "build failed" as "no output"

**What people do:** On error, `sys.exit(1)` without writing anything. The user has a half-broken `book.pptx` from the previous successful build, plus no idea what went wrong.

**Why it's wrong:** Erodes trust. User can't tell if "the same command worked yesterday" because they don't know if `.build/book/book.pptx` is from yesterday or today.

**Do this instead:** Atomic build (§2.3). On any error: remove `.tmp/`, leave the previous build untouched, print a Rich-formatted error pointing at the offending file/line. The previous successful build remains the user's `book.pptx` until they fix the problem and re-run.

---

## 9. Internal Boundaries (module communication)

| Boundary | Direction | Data passed | Style |
|----------|-----------|-------------|-------|
| `cli` → `config` | one-shot | path to `docbuilder.toml` | function call |
| `config` → `ingest` | one-shot | `Config` (with `source.path`) | function call, returns `BookTree` |
| `ingest` → `parse` | per-recipe | `Path` to `.docx` | function call, returns `Recipe` |
| `parse` → `images` | per-recipe | `Document` (python-docx) | function call, returns `list[Image]`, *writes image files to staging* |
| `parse` → `assign` | per-recipe | `Recipe` | function call, mutates `Recipe.template_name` |
| `assign` → `templates/loader` | once at startup | name of template | function call, returns `Template` (preloaded) |
| `render/html` → templates | per-recipe | `Recipe`, `ctx` | `template.render_html(recipe, ctx) -> str` |
| `render/pptx` → templates | per-recipe | `Recipe`, `ctx`, `Slide` | `template.render_pptx(recipe, ctx, slide) -> None` (mutates slide) |
| `render/*` → `output/writer` | one-shot | staging dir contents | `atomic_rename(staging, target)` |

**No layer reaches back upstream.** No layer imports `python-pptx` *except* `render/pptx.py` and the `render_pptx.py` inside each template. No layer imports `python-docx` *except* `ir/parser.py` and `ir/images.py`. This isolation is what makes the architecture testable and what makes the v1.x seams (§6) cheap.

**One exception:** `render/pptx.py` creates the `Presentation` and the slides, then *hands the slide to the template*. The template never creates slides itself. The host owns slide order; the template owns slide content. (The same shape as React: parent owns the list, child owns the markup.)

---

## 10. Risks and Watch-Outs

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| `python-pptx` does not preserve all `.pptx` features when round-tripping | Low | Medium (PPTX looks wrong in PowerPoint) | Verify with a smoke test: build → open in PowerPoint → assert shape count and positions. Add to 01-03 verification. |
| `python-docx` mishandles a `.docx` with unusual structure (nested tables, embedded objects) | Medium | Low (those recipes degrade to text) | Document the degraded-behavior list; warn the user in build log when degradation happens. |
| Image dedup hashes slow on huge images (10MB+ JPEGs) | Low | Low | sha256 is fast (gigabytes/s). Only risk is if user has 100s of 10MB images; not the current dataset. |
| French accented characters break in TOML, paths, or hyperlinks | Low | Medium (the user has 9 accented French folder names) | Smoke test with `Déjeuners et collations` end-to-end. Add to 01-01 verification. |
| `Recette Ancien Format` recipes fail to parse (legacy Word format) | Medium | Low (it's a known legacy folder) | Log warning, fall back to `simple` template with text-only extraction. |
| Two-pass build (HTML then PPTX) doubles wall time | Low | Low | Total is ~3s for 100 recipes. Not worth optimizing. |

---

## 11. Sources & Verification

| Claim | Source | Confidence |
|-------|--------|------------|
| `python-pptx` supports internal slide-to-slide hyperlinks via `shape.target_slide = other_slide` | [python-pptx ActionSetting docs](https://python-pptx.readthedocs.io/en/latest/api/action.html) — verified directly: *"A slide object may be assigned to this property, which makes the shape an 'internal hyperlink' to the assigned slide"* | HIGH |
| `python-docx` `InlineShape.width` / `.height` returns `Emu` (English Metric Units) | [python-docx Shape docs](https://python-docx.readthedocs.io/en/latest/api/shape.html) — verified directly: *"The display width of this inline shape as an Emu instance"* | HIGH |
| `python-docx` `Document.inline_shapes` exposes all inline pictures | [python-docx Document docs](https://python-docx.readthedocs.io/en/latest/api/document.html) — verified: *"The InlineShapes collection for this document"* | HIGH |
| `Document.image_part` gives access to image bytes via `part.blob` | python-docx source (consistent across versions) | MEDIUM (verified via public API; not explicitly listed in the rendered docs) |
| Static site generators (Hugo, Jekyll, Sphinx, Pandoc) use the ingest → IR → render pattern | Architecture of those tools, well-documented in their respective docs; the "AST as IR" pattern is the textbook compiler frontend/backend split (Aho/Sethi/Ullman) | HIGH |
| Atomic build via `.tmp/` rename is the standard pattern for build systems | Used by `make`, Cargo, npm, Sphinx, Hugo; trivially correct on POSIX and Windows `os.rename` | HIGH |
| Pydantic v2 `model_dump_json()` is the right tool for the `docbuilder validate` IR dump | Pydantic v2 docs (stdlib since 2.0) | HIGH |
| The 3-sub-plan structure (scaffold / parse+IR / render) is the canonical phasing for this kind of pipeline | Standard software-engineering practice for any "ingest-many, render-one" pipeline | HIGH |

**No external research needed beyond what the existing `01-PLAN.md` already covers.** The architecture is constrained by locked-in library capabilities, all of which are verified above.

---

*Architecture research for: DocBuilder (local document build pipeline)*
*Researched: 2026-07-19*
*Author: GSD project-researcher*
*Input: `.planning/PROJECT.md` + `oldplan/.planning/phases/01-foundation/01-PLAN.md`*
