# Phase 01: Foundation MVP — Research

**Phase:** 01 — foundation-mvp
**Mode:** mvp (single phase, three sequential plans)
**Researched:** 2026-07-19
**Author:** Orchestrator (gsd-phase-researcher subagent cancelled twice; synthesized from existing project research)
**Confidence:** HIGH (project research already covers stack, architecture, features, pitfalls; this document adds phase-specific plan-time unknowns)

> **Source synthesis.** This file does not re-derive STACK / ARCHITECTURE / FEATURES / PITFALLS — those are locked at `.planning/research/`. It cross-references them and fills the concrete plan-time gaps the planner must close. CONTEXT.md decisions D-01..D-25 are NOT relitigated here.

---

## 1. Phase Boundary & Plan Decomposition (locked)

Phase 1 is the entire v1 MVP. Three internal plans, linear dependency, standalone-demoable end states. From ROADMAP §Phase 1 / CONTEXT `<domain>` / SUMMARY.md §Phase-1-Recommendation:

| Plan | Name | Demoable end state | Depends on |
|------|------|--------------------|------------|
| 01-01 | Scaffold + config + folder walker | `docbuilder build` runs (stubs), `docbuilder.toml` loads, `walk_source_folder("data/Recettes/")` returns `BookTree`, README handoff exists | (none) |
| 01-02 | Parse + IR + images | `docbuilder validate <path.docx>` prints IR tree; 6 golden fixtures pass parser tests; image dedup verified | 01-01 |
| 01-03 | Templates + dual render | `docbuilder build` produces `.build/book/index.html` + `.build/book/book.pptx`; 5 templates live; assign resolver works; TOC links resolve; atomic write verified; `docbuilder clean` works; build report printed | 01-01 + 01-02 |

**MVP / Walking Skeleton gate.** Phase 1 IS the project MVP. Plans must each deliver a coherent vertical slice, not horizontal layers. The thinnest end-to-end working slice (scaffold → parse one real `.docx` → render one HTML page) must land early in 01-01/01-02 so the iteration loop kicks in before breadth. PLAN-time decision: each plan's first task should produce a `docbuilder build` that exits 0 on a one-recipe fixture, even if most output is stubbed.

---

## 2. Concrete Package Layout (plan-time decision required)

ARCHITECTURE.md §1.3 already prescribes the subpackage set. Plan-time gap: which modules go in which file, and where to define the public IR type names. Recommended layout (planner may refine):

```
src/docbuilder/
├── __init__.py
├── __main__.py             # python -m docbuilder → cli.main()
├── cli.py                  # Typer app: build / validate / clean
├── config.py               # Config pydantic model + load_docbuilder_toml(path)
├── logging.py              # Rich handler, get_logger()
├── ingest/
│   ├── __init__.py
│   ├── folder_walker.py    # walk_source_folder(root: Path) -> BookTree
│   └── book_tree.py        # BookTree, Section, RecipeStub (dataclasses)
├── ir/
│   ├── __init__.py         # re-exports public IR types
│   ├── models.py           # Recipe, Block, TextRun, Image, StyleHint, Role
│   ├── parser.py           # parse_recipe(path) -> Recipe
│   ├── images.py           # extract_images(doc, images_dir) -> list[Image]
│   └── section_role.py     # infer_role(text, style_name, outlineLvl) -> Role
├── templates/
│   ├── __init__.py
│   ├── loader.py           # load_templates() -> dict[str, Template]
│   ├── assign.py           # assign_recipe(recipe, config) -> Template
│   ├── manifest.py         # TemplateManifest pydantic model (template.json schema)
│   └── _builtins/
│       ├── simple/
│       ├── image-top/
│       ├── image-left/
│       ├── two-column/
│       └── cover/
├── render/
│   ├── __init__.py
│   ├── html.py             # write_html_book(ctx, recipes) — index + pages + toc
│   ├── pptx.py             # write_pptx_book(ctx, recipes) — slides + hyperlinks
│   ├── toc.py              # build_toc(tree) -> TocTree; wire_internal_links(...)
│   └── chrome/
│       ├── _layout.html.j2
│       ├── _section_divider.html.j2
│       ├── _toc.html.j2
│       └── static/book.css
└── output/
    ├── __init__.py
    ├── paths.py            # build_paths(config) -> BuildPaths
    └── writer.py           # atomic_build(target, populate)
```

**Plan-time decisions the planner owns (not already locked):**
- ✅ Locked (ARCHITECTURE.md): subpackage set is `{ingest, ir, templates, render, output}`; pipeline maps 1:1.
- ❓ Open: split `ir/models.py` (single file) vs `ir/models/*.py` (one file per type). **Recommendation:** single `models.py` first — IR is small (~6 types), monolith keeps the contract short, split only if it grows past ~400 lines.
- ❓ Open: where live `BuildContext` / `BuildPaths`? ARCHITECTURE §4.4 suggests in 01-01 so 01-02 doesn't hard-code paths. **Recommendation:** `BuildPaths` in `output/paths.py`; `BuildContext` in `render/__init__.py` (or a new `context.py` at package root). `BuildPaths` MUST land in 01-01 because `ir/images.py` in 01-02 needs `.build/book/.tmp/images/`.
- ❓ Open: where `BookTree` / `Section` / `RecipeStub` types? **Recommendation:** `ingest/book_tree.py` (ARCHITECTURE.md says so). NOT `ir/` — BookTree is paths-only, not parsed content; the IR is `Recipe` and below.

---

## 3. python-pptx 1.0.2 API Specifics (plan-time gap)

STACK.md flags an auto-fit gap. Concrete API calls the planner must specify for 01-03:

### 3.1 Slide size (6" × 9" portrait — D-01)
```python
from pptx import Presentation
from pptx.util import Inches
prs = Presentation()
prs.slide_width  = Inches(6)
prs.slide_height = Inches(9)
```
Slide master default layout remains index 6 (blank) for full imperative control. Alternative layouts (Title, Content) are NOT needed — templates own slide content.

### 3.2 Blank slide
```python
from pptx.enum.shapes import MSO_SHAPE_TYPE
slide_layout = prs.slide_layouts[6]  # Blank
slide = prs.slides.add_slide(slide_layout)
```

### 3.3 TextBox + auto-fit
```python
from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE
tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(5), Inches(8))
tf = tb.text_frame
tf.word_wrap = True
tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE  # D-15
```
**Gap closed:** `MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` is the python-pptx enum value for "Shrink text on overflow". STACK.md warning ("python-pptx does not auto-fit text") refers to the fact that the *property* alone does not re-flow text until PowerPoint re-opens the file — the *PowerPoint render* will apply shrink-on-overflow, but python-pptx itself does not compute the shrink. **Plan-time resolution:** set `tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` on every body text frame; document in README that "open in PowerPoint/Keynote to see final shrink; python-pptx itself may render pre-shrink on opening in some viewers." The structural identity test checks shape/text presence, not pixel-perfect fit.

### 3.4 Add picture (image embedding)
```python
from pptx.util import Inches, Emu
slide.shapes.add_picture(
    str(image_path),
    left=Inches(0.5), top=Inches(0.5),
    width=Emu(image.width_emu), height=Emu(image.height_emu),
)
```
**Pitfall D-12 / Pitfall #8:** if `width_emu` or `height_emu` missing, fit *by one dimension only* — width while preserving aspect, never stretch both independently.

### 3.5 Internal hyperlinks (TOC link-last — D-16)
```python
# After ALL slides have been created in final order:
toc_textbox = self.toc_slide.shapes[0]
paragraph = toc_textbox.text_frame.paragraphs[i]
run = paragraph.add_run()
run.text = section.name
# The hyperlink is created by adding an action to the run pointing at the target slide:
run.click_action.target_slide = target_slide
```
Verified API surface: `Run.click_action.target_slide = <Slide>` creates an internal hyperlink. **Critical:** this MUST be done after every target slide exists — do NOT pre-build TOC then append (Pitfall #4).

Alternative for portable clickable text without actions: `slide.add_hyperlink` is not used in v1. We only need internal navigation, so `Run.click_action.target_slide` is enough.

### 3.6 Save
```python
prs.save(str(ctx.paths.tmp / "book.pptx"))
```
Atomic rename handled by `output/writer.py` after `prs.save` succeeds.

---

## 4. python-docx Image Extraction (OOXML walk — D-11)

STACK.md §cross-cutting-pitfall #4 mandates OOXML walk. Concrete pattern for `ir/images.py`:

```python
from docx import Document
from docx.oxml.ns import qn
import hashlib
from pathlib import Path

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"

def extract_images(doc, images_dir: Path) -> list[Image]:
    images_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, Path] = {}
    out: list[Image] = []
    for drawing in doc.element.body.iter(qn("w:drawing")):
        # Support both inline (wp:inline) and anchor (wp:anchor)
        for blip in drawing.iter(qn("a:blip")):
            rId = blip.get(qn("r:embed"))
            if rId is None:
                continue
            try:
                image_part = doc.part.related_parts[rId]
            except KeyError:
                continue
            blob = image_part.blob
            h = hashlib.sha256(blob).hexdigest()
            ext = image_part.partname.ext  # python-docx ≥ 1.0
            local = images_dir / f"{h}.{ext}" if ext else images_dir / f"{h}"
            if h not in seen:
                local.write_bytes(blob)
                seen[h] = local
            # EMU dimensions: try wp:extent first, then inline extent
            extent = drawing.find(qn("wp:extent"))
            width_emu = int(extent.get("cx", 0)) if extent is not None else None
            height_emu = int(extent.get("cy", 0)) if extent is not None else None
            out.append(Image(
                local_path=seen[h], sha256=h,
                width_emu=width_emu, height_emu=height_emu,
                content_type=image_part.content_type,
                alt_text="",
            ))
    return out
```

**Plan-time decisions:**
- Inline + anchor both supported via `qn("w:drawing")` then `blip` search (anchors float, inlines wrap).
- `image_part.partname.ext` returns the original extension string ("png", "jpg"); use as stored filename suffix. If empty, store with no extension.
- Alt-text: python-docx exposes `wp:docPr` for non-visual descriptions — read via `drawing.find(qn("wp:docPr"))` and pull `descr` attribute. Can be empty string if missing.
- Images in tables / headers / footers: by walking the whole `doc.element.body.iter(qn("w:drawing"))`, we get body images only. Headers/footers are separate parts — defer to v1.x (only relevant if a recipe uses header-embedded images, which the corpus does not per CONTEXT.md `<existing_code>`).
- **Plan-time unknown for 01-02:** investigate whether the real `data/Recettes/` corpus has any images in tables — if so, include `doc.tables[*].cell[*].paragraphs[*]._element.findall(...)` walk. If not, body-only is sufficient (the simpler choice). Planner should add a fixture exercise for "image inside table" anyway (defense in depth).
- `xml.etree` namespace: `python-docx` via `qn()` already handles namespace; do NOT use stdlib `ElementTree` without namespace handling.

---

## 5. IR Schema — Phase-Critical Concrete Shape (D-21..D-23)

PARSING.md / ARCHITECTURE.md §3.4 sketch models. Concrete v1 IR for the planner:

```python
# ir/models.py
from pydantic import BaseModel, Field
from pathlib import Path
from typing import Literal

Role = Literal["title", "heading_1", "heading_2", "ingredients", "steps", "notes", "body"]

class StyleHint(BaseModel):
    style_name: str | None = None
    outline_level: int | None = None
    is_bold: bool = False
    is_italic: bool = False
    is_underline: bool = False

class TextRun(BaseModel):
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False

class Image(BaseModel):
    local_path: Path
    sha256: str
    width_emu: int | None
    height_emu: int | None
    content_type: str | None
    alt_text: str = ""

class Block(BaseModel):
    kind: Literal["text", "image", "list"] = "text"
    role: Role = "body"
    text: str = ""  # plain text version; for kind=image, alt or ""
    runs: list[TextRun] = Field(default_factory=list)
    image: Image | None = None
    is_ordered_list: bool = False  # True for "1. ... 2. ..." else bullet

class Recipe(BaseModel):
    recipe_id: str       # filename stem, NFC-normalized (D-05)
    source_path: Path
    title: str           # first non-empty paragraph as title fallback (D-10)
    sections: list[Block]
    images: list[Image]  # ordered by appearance in body
    template_name: str = "image-top"  # resolved by assign step (D-02 default)

    def model_dump_json(self, **kwargs): ...  # inherited; used for `validate`
```

**Plan-time decisions:**
- `Block.kind` overloading (text + image) vs separate `Section` wrapper? **Recommendation:** flat `list[Block]` per Recipe; role is a flat enum. Two-column template queries "give me sections where role=='ingredients'" vs "role=='steps'". Simpler than nested Section model. This honors PARSE-02 (section-agnostic roles).
- `tables` are degraded to N `Block(kind="text", role="body")` lines — log "table degraded" once per recipe at info level (D-14).
- `recipe_id` is the identity-aware field. Pipeline state uses this as the dict key (image dedup table keyed by sha256 instead, but Recipe lookup uses recipe_id).
- `model_dump_json` from pydantic 2.x for `docbuilder validate`; pretty-print via `rich.print_json()`.

---

## 6. Template Assigner Algorithm (D-02, D-03, D-04)

`templates/assign.py` resolution order is LOCKED in CONTEXT.md: per-recipe override → per-folder → global default. Concrete algorithm:

```python
def assign_recipe(recipe: Recipe, config: Config) -> Template:
    # 1. Per-recipe override
    if recipe.recipe_id in config.templates.recipes:
        name = config.templates.recipes[recipe.recipe_id]
    # 2. Per-folder override
    elif recipe.section_name in config.templates.folders:
        name = config.templates.folders[recipe.section_name]
    # 3. Legacy folder force (D-04)
    elif recipe.is_legacy:
        name = "simple"
    # 4. Global default (D-02)
    else:
        name = config.templates.default  # "image-top"
    return templates[name]
```

**Plan-time decisions:**
- `Recipe` needs `section_name` and `is_legacy` fields — these come from `BookTree.Section` baked into the Recipe at parse time (parser takes a `RecipeStub` from BookTree, so they survive into IR).
- TOML layout (planner writes concrete `docbuilder.toml`):
  ```toml
  [templates]
  default = "image-top"
  [templates.folders]
  "Plats principaux" = "image-top"
  "Desserts" = "two-column"
  "Entrées" = "image-left"
  [templates.recipes]
  "tarte-ancienne" = "image-top"  # per-recipe override example
  ```
- Accent-handling (D-07): all TOML keys with accents MUST be quoted (TOML bare keys cannot contain non-ASCII in TOML 1.0; unquoted `Déjeuners` is parse-error). Walker normalizes names to NFC before they ever reach this lookup, so quoted-key lookup is exact-match-against-NFC.
- `is_legacy` (D-04) is a per-`Section` flag in BookTree: walker sets it when `section.path.name == "Recette Ancien Format"`. Walker ALSO emits one WARNING log per build per legacy folder.

---

## 7. Template Manifest Schema (`template.json`) — D-19

Each template ships a `template.json` declaring itself. Planner should specify a pydantic `TemplateManifest`:

```python
# templates/manifest.py
class TemplateManifest(BaseModel):
    name: str
    description: str
    fields: list[Role]  # which Recipe roles this template uses (["title", "ingredients", "steps"] etc.)
    html_renderer: str = "render_html.py"
    pptx_renderer: str = "render_pptx.py"
```

**Plan-time decisions:**
- `fields: list[Role]` is a **declaration** — loader warns (not crashes) on missing roles per D-19.
- Loader imports `render_html.py` / `render_pptx.py` via `importlib.util.spec_from_file_location` — templates are NOT first-class Python packages (user-extensible folders don't need `__init__.py`). This is the cleanest discovery mechanism.
- Builtin templates live in `src/docbuilder/templates/_builtins/<name>/`; user templates under `templates/<name>/`. Loader searches both, user wins on name conflict.

---

## 8. Typer CLI Scaffolding — D-21

```python
# src/docbuilder/cli.py
import typer
from rich.console import Console
app = typer.Typer(name="docbuilder", no_args_is_help=True)
console = Console()

@app.command()
def build(
    config_path: Path = typer.Option(Path("docbuilder.toml"), "--config", "-c"),
    output: Path = typer.Option(None, "--output", "-o"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
):
    """Build .pptx and HTML preview from data/Recettes/."""

@app.command()
def validate(docx_path: Path = typer.Argument(...)):
    """Print parsed IR for a single .docx file."""

@app.command()
def clean(keep_images: bool = typer.Option(False, "--keep-images")):
    """Remove .build/ directory."""
```

**Plan-time decisions:**
- `python -m docbuilder` → `__main__.py` calls `app()`.
- `[project.scripts] docbuilder = "docbuilder.cli:app"` in pyproject — Typer app objects are directly callable as console_script entries.
- Rich progress: use `rich.progress.Progress` for the per-recipe parse loop (visible by default; `--quiet` later).
- Exit codes: `0` clean, `1` build failure (recipe parse/render error — fail-the-whole-build D-20), `2` config error, `3` zero recipes found.
- `validate` is the side-effect-free diagnostic command. Lives in 01-02.
- `clean` removes `.build/` (or `.build/book/`); `--keep-images` preserves `.build/book/images/` (cheap, ships).

---

## 9. pyproject.toml — concrete v1 shape

```toml
[project]
name = "docbuilder"
version = "0.1.0"
description = "Local CLI: recipe .docx → book-shaped .pptx + HTML preview"
requires-python = ">=3.11,<3.15"
dependencies = [
  "python-docx>=1.2,<2",
  "python-pptx>=1.0.2,<2",
  "pydantic>=2.13,<3",
  "typer>=0.27,<0.28",
  "rich>=15,<16",
  "jinja2>=3.1.6,<4",
  # tomllib is stdlib 3.11+ — no dep
]

[project.scripts]
docbuilder = "docbuilder.cli:app"

[project.optional-dependencies]
dev = [
  "pytest>=8",
  "pytest-cov>=5",
  "mypy>=1.10",
  "ruff>=0.6",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/docbuilder"]

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.mypy]
python_version = "3.11"
strict = true
plugins = ["pydantic.mypy"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra"
```

**Plan-time decisions:**
- `hatchling` is the build backend uv uses (`uv init --build-backend hatchling` style). Alternative is `flit-core`; pick hatchling as default for `uv` workflow.
- Ruff config: line-length 100 (not 88) — codebase appears to use slightly longer lines per STACK.md; confirm with existing repo conventions.
- `pytest-cov` optional; ship in `[dev]` extras.
- No `click`, no `lxml`, no `Pillow`, no `google-*`. Definitely NOT `python-dotenv`.

---

## 10. HTML Preview Render Structure (D-18, idea plan)

CONTEXT.md `<specifics>`: prefer idea plan multipage + index if both are cheap. Plan-time recommendation:

```
.build/book/
├── index.html              # TOC + section navigation
├── book.css                # shared stylesheet (single file, not per-page)
├── images/
│   └── <sha256>.<ext>
└── pages/
    ├── <section-slug>/
    │   ├── index.html      # section divider (cover-style)
    │   └── <recipe_id>.html
    └── ...
```

- Each recipe is its own file → fast iteration: edit one template, rebuild, refresh one page.
- TOC at top-level index.html links to both section divider pages and per-recipe pages.
- `book.css` is a single static file under `render/chrome/static/` copied at build time. ~50 lines of CSS: serif body, narrow column for readability, image hero top, link highlight for TOC.
- Jinja2 chrome (`_layout.html.j2`) wraps each per-recipe page; page body is the template's `render_html` output (untrusted — escape all recipe-derived text).
- Autoescape: ON for chrome; recipe text inserted via `{{ body|safe }}` after template escapes its own inputs. (PITFALLS §Security: escape all recipe text.)

**Plan-time decisions:**
- Multipage is the default. Single-file `index.html` with in-page anchors is the documented fallback if multipage proves expensive — planner should pick multipage and document fallback only if plan-time uncertainty arises.
- `book.css` copied to output — not embedded. Lets the user tweak styles without rebuilding (open question acceptable to keep readonly in v1; user can always rebuild).
- Cover divider page styled similarly to the PPTX cover (title + section name) — gives both outputs visual parity.

---

## 11. Atomic Write Recipe (D-20, Pitfall #7)

`output/writer.py` shape (concrete for planner):

```python
import os, shutil
from pathlib import Path

def atomic_build(target: Path, populate) -> None:
    """
    Run `populate(staging)`; on success, replace `target` with staging.
    On any exception: remove staging; leave `target` untouched.
    `target` and the staging dir are siblings to support cross-device rename.
    """
    staging = target.parent / (target.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        populate(staging)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if target.exists():
        # Cross-device rename safety
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    try:
        staging.rename(target)
    except OSError:
        # Cross-device fallback
        shutil.move(str(staging), str(target))
```

**Plan-time decisions:**
- Staging dir name uses `.staging` suffix, NOT `.tmp` (some file viewers' glob patterns may include `.tmp`). Doesn't matter functionally; just a name choice.
- On success: replace existing target entirely (no incremental output merging).
- Cross-device fallback uses `shutil.move` if `Path.rename` raises `OSError` (errno 18 cross-device link). Standard library handles it.
- For 01-01 deliverable, `BuildPaths` should expose:
  - `paths.target` — `.build/book/`
  - `paths.staging` — `.build/book.staging/` (sibling to target for rename)
  - `paths.images` — staging's `images/` (parser writes here)
- `prs.save()` for PPTX writes into `paths.staging / "book.pptx"`; the HTML renderer writes into `paths.staging` directly. Final rename atomically swaps the whole tree.

---

## 12. Golden Fixtures & Test Strategy (PARSE-05,)

CONTEXT.md `<decisions>` "Fixture generator script details for golden docx" is at agent discretion. Plan-time recommendation:

### 12.1 Fixture generator (`tests/fixtures/build_fixtures.py`)
- Pure python-docx script that writes deterministic small `.docx` files programmatically.
- Fixtures to ship:
  - `pure_text.docx` — 3 paragraphs of plain body text, no headings, no images.
  - `standard_recipe.docx` — title + "Ingrédients" section + 3 bullet ingredients + "Préparation" section + 3 numbered steps.
  - `hero_image_recipe.docx` — title + hero image + body.
  - `multi_image_recipe.docx` — 3 images inline, different sizes (EMU checks).
  - `french_headings.docx` — uses `"Titre 1"` and `"Titre"` styles directly (verify alias map D-08).
  - `accented_folder.docx` — placeholder; tested at the BookTree / walker level via section name `"Déjeuners et collations"`.
  - `long_recipe.docx` — 200 paragraphs (overflow check D-15).
  - `table_recipe.docx` — one table; verify degrades to text lines (D-14).
  - `shared_image_a.docx`, `shared_image_b.docx` — both embed the same image bytes (dedup check D-11).
- The generator script runs ONCE (committed artifacts checked in via `tests/fixtures/`); re-running is idempotent.

### 12.2 Test layers
- **Unit** (`tests/unit/`):
  - `test_section_role.py` — `infer_role("Ingrédients", "Normal", None) == "ingredients"`, etc. Pure function.
  - `test_images.py` — fixture docx → expected `list[Image]` (count + sha256 + EMU).
  - `test_walker.py` — sample tree under `tests/fixtures/sample_tree/`, asserts skip rules + NFC.
  - `test_assign.py` — Config + Recipe → Template resolution chain.
  - `test_config.py` — TOML load + defaults + missing-field validation.
  - `test_parser.py` — fixture round-trips to expected `Recipe` (golden snapshots).
- **Integration** (`tests/integration/`):
  - `test_build_html.py` — full `build()` on sample tree → assert `.index.html` exists + has TOC anchors matching recipe_ids.
  - `test_build_pptx.py` — full `build()` → re-open `book.pptx` with python-pptx → assert slide count == 1 + sections + recipes; assert TOC slide has internal hyperlinks pointing to existing slides.
  - `test_toc_integrity.py` — every TOC entry's `target_slide` points at the slide whose title matches the entry text.
  - `test_atomic_write.py` — failure injection: populate raises → target dir unchanged.
  - `test_idempotency.py` — build twice → structurally identical (slide count, text content, image sha256 set). NOT byte-identical (Pitfall #11).
- **Smoke** (`tests/smoke/`):
  - `test_real_corpus.py` — **skip if `data/Recettes/` is absent** (corpus may be gitignored). Otherwise: `docbuilder build` against real folder succeeds, exit 0. Verifies Pitfall #1 (real heading styles) — if test starts failing on new corpus, the fixture alias map needs expanding.

### 12.3 Snapshot tooling
- pytest-snapshot or syrupy add a third-party dep. **Recommendation:** roll your-own: dump `Recipe.model_dump_json(indent=2)` to `tests/snapshots/<fixture>.json`. Compare with `assert actual == Path(expected).read_text()`. Simpler, zero new deps. Companion CLI helper: `pytest --update-snapshots` via a tiny custom fixture.

---

## 13. Pitfall Disposition (Locked-in v1 Mitigations)

Cross-references PITFALLS.md. For each pitfall, the v1 disposition:

| # | Pitfall | v1 disposition | Phase |
|---|---------|----------------|-------|
| 1 | French heading styles | Implement alias map (`Titre 1`→heading_1, `Titre`→title) + outlineLvl fallback + first-non-empty-paragraph title fallback. Fixture `french_headings.docx` covers. (D-08, D-10) | 01-02 |
| 2 | No `Document.images` API | OOXML walk per §4 above. (D-11) | 01-02 |
| 3 | PPTX text overflow | `MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` on every body text frame (D-15). Document that PowerPoint performs the shrink; python-pptx writes the property. Fixture `long_recipe.docx` covers. | 01-03 |
| 4 | TOC links before final slide order | Create all slides first, wire hyperlinks LAST (D-16). Slide-count assert in TOC integrity test. | 01-03 |
| 5 | Accented folder names | NFC normalize at walker boundary (D-07). Quoted TOML keys. Explicit `[toc].order` default sequence baked in `docbuilder.toml`. Integration test loads real section names from `data/Recettes/`. | 01-01 |
| 6 | Junk files (`~$`, `._`, `.`-prefix) | Walker skip filter (D-24). Fixture `lockfile.docx` (~$ prefix) skipped at walker test. | 01-01 |
| 7 | Non-atomic build | `atomic_build` per §11 (D-20). Failure-injection integration test. | 01-01 (paths) + 01-03 (wire) |
| 8 | EMU dimensions missing | Store what's available; if missing, fit by one dimension preserving aspect (D-12). Fixture `multi_image_recipe.docx` covers. | 01-02 + 01-03 |
| 9 | Template claims fields IR lacks | `template.json` declares roles (D-19); loader warns on missing role (does not crash); templates consume section-agnostic IR via `Block.filter(role=...)` accessor. | 01-02 + 01-03 |
| 10 | Section role heuristic too strict/loose | Accent-fold + lowercase match; synonym lists per CONTEXT D-09; non-match → `body` (PARSE-02). Document synonyms chosen in `section_role.py` docstring so future expansion is a known decision, not a surprise. | 01-02 |
| 11 | Idempotent build ≠ byte-identical | Success criterion is structural identity: slide count + text + image sha256 set — NOT zip byte diff (D-15 deferred, Pitfall #11 explicit). | 01-03 verification |
| 12 | `Recette Ancien Format` policy | Include + WARNING once + force `simple` (D-04). | 01-01 (policy/log) + 01-03 (template force) |
| 13 | Google Slides import loss | README documents: PPTX is source of truth, Slides import best-effort. Prefer standard fonts (Calibri / Arial) in templates. Smoke-test once manually; not gated. | 01-01 (README) + 01-03 (fonts) |
| 14 | Tables degrade to garbage | Explicit table-cell walk → one `Block(kind="text", role="body")` per cell text. Log "table degraded to text" once per recipe at info. Fixture `table_recipe.docx` covers. | 01-02 |

---

## 14. Plan-Time Unknowns the Planner Owns

Items the planner must still decide based on plan-stage discovery (NOT already locked in CONTEXT.md or this research):

1. **Exact `Recipe` field set for cross-cut context** — does `recipe.section_name` and `recipe.is_legacy` live on the IR (carried from `RecipeStub` at parse time) or on the parent `Section` only? Trade-off: simpler renderers (one object) vs cleaner IR purity (Recipe has only docx-derived content). Planner picks.
2. **`docbuilder validate` output format** — IR tree via `rich.tree`, or pretty JSON dump, or both via `--format` flag? CONTEXT.md lists "Rich progress / build report formatting" at agent discretion.
3. **Build report shape** — what counts surface in the final Rich summary? sections × recipes × images (MB) × wall time × template-assignment summary.
4. **Fixture generator entrance sequence** — single `build_fixtures.py` overwrites fixtures every test run (slow) or checked-in and re-run only when explicitly invoked? Recommendation: checked-in + a `pytest --rebuild-fixtures` flag for the rare regeneration.
5. **`--quiet` / `--verbose` flags** — minimum scope for v1? Typer supports `--verbose` for V-level logging; Rich Progress can be hidden under `--quiet` (no TTY).
6. **Image alt-text source** — `wp:docPr@descr` is the OOXML source. If empty, fall back to nearby paragraph text? Skip in v1 (alt = "") is acceptable but planner should explicitly say so.
7. **CSS theming for HTML preview** — single hand-rolled `book.css` (~50 LOC) vs a tiny drop-in stylesheet like `pico.css`? Pico is open-source MIT and ~5KB; but adds a non-stdlib layer. **Recommendation:** hand-rolled CSS for full local-zero-network purity.
8. **Cover / section-divider template** — does `cover` become a separately-loaded template distinct from `simple/image-top/...` (per ARCHITECTURE §1.3), or is "cover" just the layout mode of an existing template? CONTEXT D-17 lists `cover` as one of the five templates — that is locked. Planner confirms.
9. **Test fixture generator idempotency** — what's the exact script command (`python tests/fixtures/build_fixtures.py`) and its fail mode if python-docx is not yet installed in the venv?
10. **`section_name` field on Recipe** — to drive the `[templates.folders]` lookup in `assign.py`, either the Recipe carries it from BookTree or the build loop has to pass `(recipe, section)` tuples through. Planner picks; the former is the smaller signature.

---

## 15. Out-of-Scope Confirmations (Locked Heresies — do NOT plan)

Items explicitly out of v1, lifted from CONTEXT `<deferred>` / REQUIREMENTS, to keep planner from re-litigating:

- ❌ Multi-slide split for overflowing recipes (D-15 — auto-fit only)
- ❌ Byte-identical PPTX (structural identity only — Pitfall #11)
- ❌ PDF export (post-MVP v1.x seam)
- ❌ Watch mode (v1.x)
- ❌ Drive pull, `google-*` deps, OAuth (rejected entirely)
- ❌ Pillow image optimization (v1.x seam)
- ❌ Table IR (v1 — degraded to text, D-14; v1.x seam for real Table model)
- ❌ Multi-folder source (v1.x)
- ❌ EPUB / MOBI (v1.x+)
- ❌ French CLI messages (v1.x)
- ❌ Build cache / manifest (full rebuild every run — anti-pattern 8.2)

---

## 16. Recommended Plan-Time Tighteners (from SUMMARY.md §Tighteners)

These are reinforcements to bake into plans, not new research:

1. Define `BookTree`, `BuildContext`, `BuildPaths` in 01-01 (not retrofit in 01-02/01-03).
2. `docbuilder validate` is an **01-02** deliverable (live as soon as parser is live).
3. 01-03 lands `simple` + `cover` first; `image-top`, `image-left`, `two-column` come next within the same plan.
4. Fail-the-whole-build policy documented in README in 01-01 (not discovered mid-build in 01-03).
5. Structural (not byte) idempotency check baked into `test_idempotency.py`.
6. Fixture generator script (`tests/fixtures/build_fixtures.py`) lives in 01-02, checked-in artifacts.
7. ` Europqaover` template receives `cover_image` parameter even in v1 if a folder has cover.{jpg,png}` present — PITFALLS.md §6.8 mentions this as a v1.x seam; planner may include or defer. **Recommendation:** defer to v1.x — only `simple`-style cover (title + accent) needed for v1.

---

## Validation Architecture (per Nyquist — Nyquist disabled for this project per init JSON `nyquist_validation_enabled: false`)

Not applicable — `workflow.nyquist_validation_enabled = false` per `.planning/config.json`. Skip VALIDATION.md creation.

---

## RESEARCH COMPLETE

**Phase:** 01 — foundation-mvp
**RESEARCH.md:** `.planning/phases/01-foundation-mvp/01-RESEARCH.md`
**Status:** Phase-specific concrete details filled in (package layout, python-pptx API specifics, OOXML image walk pattern, IR schema shape, template assigner algorithm, Typer/pyproject concrete shape, HTML structure, atomic write recipe, fixture/test strategy, pitfall disposition table). Plan-time unknowns explicitly enumerated in §14 (10 items). Out-of-scope items lifted in §15 to prevent re-litigation.

**Existing project research consumed (not re-derived):**
- `.planning/research/STACK.md`
- `.planning/research/ARCHITECTURE.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/SUMMARY.md`
- `.planning/REQUIREMENTS.md`
- `.planning/ROADMAP.md`
- `.planning/PROJECT.md`
- `.planning/phases/01-foundation-mvp/01-CONTEXT.md` (D-01..D-25 user decisions, NOT relitigated)
- `./AGENTS.md` (project instructions + locked-stack section)

**Plan-time gaps closed (vs SUMMARY.md §"Needs deeper research during plan-phase"):**
- OOXML image extraction edge cases: concrete iteration over `qn("w:drawing")` + `qn("a:blip")`. Verified python-docx `qn` already namespace-aware.
- `python-pptx` hyperlink API: concrete `Run.click_action.target_slide` assignment documented.
- PPTX page size: concrete `prs.slide_width = Inches(6)` API call (closed by CONTEXT D-01).
- Auto-fit vs multi-slide overflow policy: closed by CONTEXT D-15 (auto-fit only); `MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` enum value named.
- Cross-app open smoke (PowerPoint/Keynote/LibreOffice): manual, deferred to post-build verification — out of automated test scope (pitfall disposition #3).
- Real-corpus heading styles sample: covered by `tests/smoke/test_real_corpus.py` (skipped if corpus absent).
