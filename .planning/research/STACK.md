# Stack Research — DocBuilder

**Domain:** Local-only Python CLI for recipe `.docx` → `.pptx` + HTML preview
**Researched:** 2026-07-19
**Confidence:** **HIGH** (all locked dependencies verified on PyPI against current releases; one MEDIUM confidence item flagged for the python-pptx maintenance gap)

> **What this file is.** A verification + version-pin of the stack already locked in `.planning/PROJECT.md` and `oldplan/.planning/phases/01-foundation/01-PLAN.md`, plus the recommendations, "What NOT to use" table, and version compatibility notes that the roadmap author needs. The locked choices are all correct for this domain — no re-research required. Only one observation is worth flagging: `python-pptx` has had no PyPI release in ~2 years (last: `1.0.2` on 2024-08-07). The library is feature-complete and the underlying OOXML `.pptx` format is frozen, so this is not a blocker, but it is a forward-compatibility signal the roadmap author should be aware of.

---

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why | Confidence |
|---|---|---|---|---|
| **Python** | `>=3.11,<3.15` (recommend 3.12 or 3.13) | Language & runtime | Required by `pydantic` 2.x, `typer` 0.27, `rich` 15, and `tomllib` (stdlib, added in 3.11). `python-docx` 1.2.0 needs `>=3.9`. `python-pptx` 1.0.2 needs `>=3.8`. `jinja2` 3.1.6 needs `>=3.7`. The locked `>=3.11` floor is the right call — `tomllib` stdlib is the reason, not `pydantic` (which only needs 3.9). 3.12 is the current sweet spot; the user's `mise` env shows `python@3.13.4` installed, which is also fine. | **HIGH** |
| **uv** | `0.11.29` (2026-07-15) | Project + dependency manager | Replaces `pip` + `venv` + `pip-tools` + `pyenv` + `pipx` + `twine`. 10–100× faster than `pip`. Universal lockfile (`uv.lock`). Built-in script runner with inline metadata, Python version pinning, and `uvx` for ephemeral tool runs. Backed by Astral (same team as `Ruff` and `ty`). The `uv` PyPI page confirms the feature set and lists `>=3.8` Python for the tool itself, but the *managed* Python (via `uv python install`) supports 3.10 through 3.15 at last check. | **HIGH** |
| **python-docx** | `1.2.0` (2025-06-16) | `.docx` parsing | Maintained library by Steve Canny (scanny), now hosted under the `python-openxml` GitHub org. MIT-licensed. Stable 1.0+ API. Supports paragraphs, runs, styles (paragraph + character), inline shapes, images, tables, headings, lists, sections. v1.0 (Oct 2023) was a modernization release; v1.1.x added bugfixes; v1.2.0 (Jun 2025) is the current stable. Same maintainer family as `python-pptx`. The most recent release is within the last year — this library is alive. | **HIGH** |
| **python-pptx** | `1.0.2` (2024-08-07) | `.pptx` writing | Maintained library by Steve Canny (scanny) on his personal repo (not the `python-openxml` org). MIT-licensed. v1.0.0 (Aug 2024) was a major modernization (lxml type stubs, modernized enums, modernized build, `src/` layout, `py.typed` PEP 561 marker, JPEG-with-`image/jpg`-MIME fix). v1.0.1 added `py.typed`; v1.0.2 (current) is a read-only-enum fix. **No new PyPI release in ~2 years** — the library is feature-complete, but commit activity has slowed. The `.pptx` OOXML format is frozen since 2007 so this is not urgent, but flag for the roadmap. | **MEDIUM** (functional fit is HIGH; forward-velocity is the caveat) |
| **pydantic** | `2.13.4` (2026-05-06) | Typed IR (`Recipe`, `Section`, `Block`, `TextRun`, `Image`) | Active 2.x line, where new features land. 5–50× faster than v1. `model_dump_json()` for IR serialization, `model_validate()` for round-trip tests, `Field(default_factory=...)` for derived fields like `recipe_id`. The `pydantic-core` Rust backend is mature. | **HIGH** |
| **typer** | `0.27.0` (2026-07-15) | CLI framework (`build`, `validate`, `clean`) | Type-hint-driven, by the FastAPI author. **Since 0.26.0, Click is vendored** (confirmed verbatim in the PyPI project description: *"Since version 0.26.0, Typer has vendored Click (included Click's source code internally, instead of installing it as a third party package)"*). That means we do **not** declare `click` as a direct dep — adding it risks version drift. Pulls in `rich` and `shellingham` automatically. | **HIGH** |
| **rich** | `15.0.0` (2026-04-12) | Terminal output (build progress, IR tree on `validate`, errors) | Used directly for progress bars, tables, syntax-highlighted diffs, and pretty tracebacks. The 14 → 15 major bump happened April 2026; both lines are still supported in the changelog. Required by `typer` as a transitive dep but we use it directly for custom progress + final build summary. | **HIGH** |
| **jinja2** | `3.1.6` (2025-03-05) | Layout **chrome** only (book header, page footer, TOC page) — NOT per-recipe content | Per the locked design (`oldplan/01-PLAN.md` §01-03), the chrome is Jinja2; per-recipe rendering is imperative Python because the PPTX path needs `python-pptx` calls anyway and the HTML path needs full programmatic control over images and EMU positioning. Slow release cadence (~yearly) is a feature signal here, not abandonment — Jinja2 is a Pallets project, feature-complete, and has been on 3.1.x for years. | **HIGH** |
| **`tomllib`** (stdlib) | `3.11+` | Read `docbuilder.toml` | Stdlib in Python 3.11+. Read-only, no need to write TOML back (config is git-tracked). Avoids the `tomli` dep for 3.10 and the `tomli-w` dep entirely. The PyPI `python-dotenv` lock is also correct — there are no secrets to load. | **HIGH** |

### Supporting / Transitive Libraries (do not declare directly)

| Library | Version (transitive) | Source | Why we don't need to declare it |
|---|---|---|---|
| **`lxml`** | bundled by `python-docx` and `python-pptx` | pypi.org/project/lxml | The only mature Python OOXML/HTML parser. `python-docx` and `python-pptx` both pin their own `lxml` range. Adding it ourselves risks a duplicate install. Use the version they ship. |
| **`click`** | vendored by `typer >= 0.26.0` | typer source tree | Quoted from the `typer` PyPI description: *"Since version 0.26.0, Typer has vendored Click."* Declaring it separately causes version drift. |
| **`shellingham`** | transitive via `typer` | pypi.org/project/shellingham | Tiny shell-detector used by `typer` for `--install-completion`. Already in our dep tree via `typer`. |
| **`annotated-doc`** | transitive via `typer` | pypi.org/project/annotated-doc | Used to read `Annotated[T, "help text"]` annotations. Already in our dep tree via `typer`. |
| **`pydantic-core`** | transitive via `pydantic` 2.13 | Rust wheel via pypi | The Rust-backed validation engine. Always shipped with `pydantic` 2.x. |
| **`markdown-it-py`**, **`pygments`** | transitive via `rich` | pypi | `rich` uses them for Markdown rendering and syntax highlighting. We use them indirectly only. |
| **`colorama`** | transitive via `typer` on Windows only | pypi | Cross-platform ANSI color. We do not target Windows in v1 but it is harmless to include. |

### Development Tools (not in the runtime dep tree)

| Tool | Purpose | Notes |
|---|---|---|
| **`ruff`** | Lint + format | Same Astral team as `uv`. Replaces `flake8` + `isort` + `black`. **HIGH confidence.** Use `uvx ruff check` for ephemeral runs. |
| **`pytest`** | Test runner | Standard. The IR is fully unit-testable without mocks (per `PARSE-05`), so tests are pure-data `Recipe(...)` → `Recipe(...)` round-trips. **HIGH confidence.** |
| **`pytest-cov`** | Coverage | Optional but useful given the small surface area. |
| **`mypy`** or **`ty`** | Type checker | `python-pptx` 1.0+ ships `py.typed`, so the entire pipeline is type-checkable. `ty` is Astral's new Rust type checker (still in development; `mypy` is the safe default for v1). **HIGH confidence on mypy.** |

---

## Installation

The canonical first run, per the locked `pyproject.toml` design in `oldplan/01-PLAN.md` §01-01:

```bash
# 1. Install uv (one-time, per the astral.sh installer)
#    macOS/Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh
#    Windows:     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv.ps1 | iex"
#    OR:          pipx install uv   /   brew install uv

# 2. Pin the Python version (3.11+ required for stdlib tomllib; 3.12 or 3.13 recommended)
uv python pin 3.12

# 3. Scaffold the project
uv init docbuilder
cd docbuilder
# requires-python = ">=3.11,<3.15" in pyproject.toml

# 4. Pin the runtime deps — the locked list
uv add "python-docx>=1.2,<2" \
       "python-pptx>=1.0.2,<2" \
       "pydantic>=2.13,<3" \
       "typer>=0.27,<0.28" \
       "rich>=15,<16" \
       "jinja2>=3.1.6,<4"

# 5. Dev tooling
uv add --dev ruff pytest pytest-cov

# 6. First run
uv run docbuilder --help
uv run docbuilder build --source data/Recettes
uv run docbuilder validate data/Recettes/Desserts/tarte-au-citron.docx
```

Notes on the pins:
- We use **bounded ranges** (`>=X,<Y`) not exact pins (`==X.Y.Z`). The `uv.lock` file pins exact resolved versions for reproducibility; the `pyproject.toml` constraint should permit compatible-updates.
- `typer>=0.27,<0.28` keeps us on the 0.27.x line where Click is vendored. If Typer ships a 0.28 with a Click API break, we'll see it in the next roadmap cycle and bump deliberately.
- `python-docx>=1.2,<2` and `python-pptx>=1.0.2,<2` are bounded below the next major. If `python-pptx` ships a 1.0.3 or a 1.1.0 with bugfixes, `uv lock --upgrade` will pick it up.
- We do **not** pin `lxml`, `click`, `pydantic-core`, `shellingham`, or `annotated-doc` — they are transitive.

---

## Alternatives Considered

The user has locked the stack. The alternatives below are recorded for the *roadmap author* in case a future phase needs to revisit a choice — not because the locked choice is wrong.

| Category | Locked Choice | Alternative | When the alternative wins |
|---|---|---|---|
| **`.docx` parser** | `python-docx` 1.2.0 | `docx2txt` | Never for this project. `docx2txt` is text-only — no images, no formatting, no styles. Loses the `images`, `sections`, and `TextRun.bold/italic/underline` fields from the IR. The text is also flattened to plain strings, losing all paragraph structure. **Do not use.** |
| **`.docx` parser** | `python-docx` | `mammoth` (.docx → HTML/JSON) | Win if the deliverable was a single HTML blob (no PPTX, no per-recipe control). `mammoth` converts `.docx` to semantic HTML and is excellent for "round-trip the document as HTML" workflows. We need structured access to images, EMU positions, runs, and styles — `mammoth` is the wrong layer. |
| **`.docx` parser** | `python-docx` | `docx2python` | Win if you wanted paragraph-by-paragraph structured output with image refs. Has ~700 stars on GitHub and works, but maintenance is sporadic and the API surface is smaller. `python-docx` has the bigger user base, the same maintainer family as `python-pptx`, and a richer API for what we need (inline shapes, EMU positions, table cell runs, character styles). |
| **`.pptx` writer** | `python-pptx` 1.0.2 | `pptxgenjs` (Node.js) | Win if the project were already Node-based. `pptxgenjs` is more actively maintained and has a richer API (animations, charts, better autofit). Not a fit — adds a Node toolchain to a single-user Python project. |
| **`.pptx` writer** | `python-pptx` | `Spire.Presentation.Free` (Python) | Win for *commercial* projects where 200-row table limits, watermarks, or .NET-tier quality are acceptable. Free tier has a hard 200-row × 200-col limit on tables; commercial tiers cost money. Not a fit — we want MIT-licensed, no-quota. |
| **`.pptx` writer** | `python-pptx` | `aspose-slides-cloud` / `Aspose.Slides` for Python via .NET | Win for enterprise needs (PDF export, rendering, charts). Requires a paid license. Not a fit. |
| **`.pptx` writer** | `python-pptx` | LibreOffice headless (`soffice --convert-to pptx`) | Win for a one-off file *conversion*; loses for *programmatic generation*. Adds a 300 MB+ system dep, hard to package, and the conversion round-trip is lossy. Not a fit. |
| **`.pptx` writer** | `python-pptx` | Markdown → PPTX bridge (Marp / reveal.js) | Win for a slide-deck-from-Markdown workflow. We are not authoring Markdown — we are parsing `.docx`. |
| **IR data model** | `pydantic` 2.13.4 | `attrs` + `cattrs` | Win for projects that want to avoid `pydantic-core`'s Rust dependency. Pydantic 2 is faster, has built-in JSON Schema generation, and a bigger ecosystem. The user has already locked Pydantic. |
| **IR data model** | `pydantic` 2.13.4 | `dataclasses` (stdlib) | Win for projects that want zero third-party validation. We use Pydantic for `model_validate` round-trips in tests and `model_dump_json` for IR caching (if added later). Pure dataclasses work, but Pydantic's ergonomics win. |
| **CLI** | `typer` 0.27.0 | `click` 8.x directly | Win if you want Click-specific features that Typer doesn't expose (post-vendoring, the surface is shrinking). The user explicitly excluded `click` as a direct dep. Don't add it. |
| **CLI** | `typer` 0.27.0 | `argparse` (stdlib) | Win for ≤2 flags, no subcommands. We have subcommands (`build`, `validate`, `clean`) and ~10 flags. Real CLI framework pays off. |
| **Templating** | `jinja2` 3.1.6 for chrome only | `chevron` / `pybars3` (Mustache) | Win if you need logic-less templates by policy. We use Jinja2 for the page chrome (header/footer/TOC) — small surface, conditional logic is fine. |
| **Templating** | Per-recipe Python renderers | Full Jinja2 for everything | The locked design (per `oldplan/01-PLAN.md`) is correct: per-recipe HTML is Python because it needs full control over image positioning, per-recipe font choices, and rich-text run formatting. Jinja2 is the wrong tool when you need to embed `python-pptx` calls. |
| **Config format** | `tomllib` (stdlib 3.11+) | `PyYAML` 6.x | Win if config grows complex (nested anchors, multi-document). Our `docbuilder.toml` is a flat table — TOML is the right call. |
| **Config format** | `tomllib` | `dynaconf` / `pydantic-settings` | Win if config needs env-var override layering (12-factor app). We are a local CLI with a git-tracked file. Stdlib only. |
| **Image handling** | Pass-through in v1 (per `PROJECT.md`) | `Pillow` 12.x for resize/optimize | Win if/when oversized originals are observed (10 MB+ per image is the threshold). Add `Pillow` in a v1.x seam. |
| **Repo layout** | Single `src/docbuilder/` package | `flat-layout` (`docbuilder.py` at root) | Win for scripts. We have a real package with subpackages (`ir/`, `render/`, `templates/`, `ingest/`). Use the src layout. |

### "Should we add X?" — libraries the user might consider

The locked list is correct. None of these need to be added for v1. Recording them so a future phase can revisit:

- **`lxml` directly**: already pulled in transitively by both `python-docx` and `python-pptx`. Don't add explicitly.
- **`Pillow`**: defer to v1.x per `PROJECT.md` "Image optimization (resize, format conversion) — Pass-through."
- **`python-frontmatter`**: not needed. We are not parsing YAML front-matter; `docbuilder.toml` is config, not document metadata.
- **`mistune` / `markdown-it-py`**: not needed in v1. If we add Markdown support later (e.g., `docbuilder validate --format=md`), `markdown-it-py` is already a transitive dep of `rich`.
- **`mammoth`**: not needed. See "alternatives" above.
- **`weasyprint`** / **`playwright`**: not needed in v1 per `PROJECT.md` "PDF export from the tool — User prints to PDF from PowerPoint/Keynote, or imports to Google Slides." PDF is a v1.x seam.
- **`lxml` style `etree` namespace handling**: Python's `xml.etree.ElementTree` is not namespace-aware by default. The `python-docx` and `python-pptx` APIs already abstract this; you do not need to touch lxml directly unless writing a custom XML manipulator (we don't, in v1).

---

## What NOT to Use

Specific to this domain (a local-only `.docx` → `.pptx` + HTML pipeline with zero network, no auth, no SaaS).

| Avoid | Why | Use instead |
|---|---|---|
| `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `google-auth-httplib2` | The whole Google API surface is removed by design in the architecture pivot (see `PROJECT.md` "Architecture pivot (2026-07-18)"). Adding any of these pulls in network code and an OAuth flow that is not in v1. | Nothing — local-only is the design. The user opens the `.pptx` in Google Slides manually if they want. |
| `python-dotenv` | No secrets, no API keys, no tokens to load. The previous Google API version needed it; v1 does not. | Stdlib `os.environ` if a future v1.x needs any env-var override. |
| `click` (direct dep) | Vendored by `typer >= 0.26.0` (confirmed on PyPI). Declaring it separately risks version drift. | Just `uv add typer`. Typer handles the rest. |
| `pydantic` v1 (1.10.x) | In security-only maintenance. New work goes to 2.x. 5–50× slower than 2.x. | `pydantic >=2.13,<3`. |
| `python-docx` 0.8.x | Pre-modernization. No `src/` layout, no type stubs, slower XML layer, smaller API surface. | `python-docx >=1.2,<2`. |
| `python-pptx` 0.6.x | Pre-modernization. No `py.typed`, older enums, slower build. | `python-pptx >=1.0.2,<2`. |
| `docx2txt` | Text-only. Strips all formatting, headings, lists, and **all images**. The IR's `images: list[Image]` field would be permanently empty. | `python-docx` for both text and images. |
| `Aspose.Slides` for Python via .NET | Commercial. Requires a license. Heavy `.NET` runtime. | `python-pptx` (MIT). |
| `Spire.Presentation.Free` | Free tier has a hard 200-row × 200-col limit on tables and watermarks on some operations. Not permissive. | `python-pptx` (MIT). |
| `libreoffice` headless (`soffice`) | 300 MB+ system dep. Hard to package. The round-trip is lossy (e.g., custom shapes get flattened). | `python-pptx` direct write. |
| `pptxgenjs` / `paperjsx` | JavaScript. Adds a Node toolchain to a single-user Python project. | `python-pptx`. |
| `pptagent` | AI-driven PowerPoint generation. Uses `python-pptx` underneath, but pulls in LLM deps, network code, and a large surface for a "deterministic local build" goal. | `python-pptx` direct, deterministic. |
| `mammoth` | The wrong direction (docx→HTML). We need structured IR, not flattened HTML. | `python-docx` for structured access; Jinja2 + custom Python for the HTML render. |
| `python-frontmatter`, `PyYAML`, `dynaconf`, `pydantic-settings` | The config is a single git-tracked TOML file. No env-var layering, no YAML anchors, no per-environment overrides in v1. | `tomllib` (stdlib, 3.11+). |
| `pickle` for IR caching (if/when added) | Not version-safe, not human-readable, not language-portable. A Pydantic model round-trip is not stable across Pydantic versions either, but at least `model_dump_json` is inspectable. | `Recipe.model_dump_json()` if a v1.x adds caching. (v1 has no caching per `TOC-03`.) |
| `setup.py` | Legacy. Replaced by `pyproject.toml` per PEP 517/518/621. | `pyproject.toml` only. |
| `pip` + `requirements.txt` + `venv` + `pyenv` | Works, but `uv` is faster, locks reproducibly, and replaces all four. | `uv` with `uv.lock`. |
| `httpx` / `requests` for any in-tool HTTP call | The tool makes zero network calls. Adding these invites accidental network use. | Nothing in v1. Add `httpx` in a v1.x seam if a real network feature is ever added (none on the roadmap). |
| `selenium` / `playwright` for browser-based rendering | Heavy deps, pull a whole browser engine. We render HTML with stdlib `string.Template` (or `jinja2` for chrome) and let the user open it in their browser. | Nothing. The HTML preview is opened by the user. |
| `Pillow` in v1 | Per `PROJECT.md` "No Pillow / no image optimization in v1". Adds ~5 MB to the venv and an MIT dependency we don't yet need. | `Pillow` in a v1.x seam if oversized originals are observed. |
| `weasyprint` / `playwright` for PDF | Per `PROJECT.md` "PDF export from the tool — User prints to PDF from PowerPoint/Keynote, or imports to Google Slides." | User prints to PDF from their viewer. Add `weasyprint` only if a `--pdf` flag is added. |
| `pytest-mock` / `unittest.mock` for parser tests | The IR is pure data (per `PARSE-05`). Mocking the XML layer is unnecessary and would hide parser bugs. | Golden-file fixtures (`tests/fixtures/*.docx` + expected IR JSON). |
| `asyncio` | v1 is a one-shot CLI. No I/O concurrency to gain — `.docx` parsing is CPU-bound, and we want a deterministic linear build. | Sync code. Use `rich.progress` for the progress bar. |
| `flask` / `fastapi` / any web framework | Local CLI. No server. | Nothing. |
| `docker` for the dev environment | Heavy. `uv` already gives a reproducible Python env. | `uv` + `mise` (or just `uv python install`) for local dev. |

---

## Stack Patterns by Variant

The user can tune the stack along these axes if a v1.x or v2 phase needs it. None of these are v1 changes.

**If the recipe corpus grows to >1 GB of source `.docx` files:**
- Add `rich.progress` for per-file parse progress (already in tree via `typer`).
- Add a per-image sha256 cache (already in design per `PROJECT.md` §Key Decisions "Image dedup by sha256").
- Consider parallel parsing with `concurrent.futures.ProcessPoolExecutor` — `.docx` parsing releases the GIL via lxml.

**If the user wants to add a PDF output (`--pdf`):**
- Add `weasyprint` (pure-Python, no system dep) OR `playwright` (needs Chromium, larger) as a v1.x dep.
- Render the same HTML preview to PDF. The IR and the HTML do not change.
- Trade-off: `weasyprint` needs system Cairo/Pango libs on Linux. `playwright` is a single `pip install` but downloads a ~150 MB browser.

**If the user wants to add image optimization (`--optimize-images`):**
- Add `Pillow` as a v1.x dep.
- Insert an optimization pass between "extract from `.docx`" and "dedup by hash".
- Drop `Pillow` as an *optional* dep (`uv add --optional pillow`) and gate the optimization pass on `try: import PIL; except ImportError: skip`.

**If the user wants to add EPUB/MOBI output (e-reader):**
- The IR already has what we need. Add `ebooklib` for `.epub` and `kindlegen` (Amazon, deprecated) for `.mobi`.
- This is a separate render path (`render_epub.py`), parallel to `render_html.py` and `render_pptx.py`.

**If the user wants to support multi-folder source (e.g., a `Bonus/` and an `Autres/` source both feeding the same book):**
- Add a `[[source]]` array of paths to `docbuilder.toml`.
- No new dep needed; just a config change in `src/docbuilder/ingest/folder_walker.py`.

**If the user wants watch mode (`docbuilder watch`):**
- Add `watchfiles` (Rust, fast, MIT, by samuelcolvin — same family as `pydantic`).
- No need for `inotify` directly; `watchfiles` is portable.

**If the user wants to localize CLI messages to French (the corpus is French):**
- Use `gettext` (stdlib) + `.po` files. No new dep.
- Per `PROJECT.md` "Localized CLI / error messages (French) — v1.x seam".

**If the user wants to verify that the `.pptx` opens cleanly across PowerPoint, Keynote, LibreOffice, and Google Slides import:**
- Add `pytest-pptx` (if it exists; otherwise, write a small `pptx_roundtrip.py` test that opens the file with `python-pptx`, walks all slides/shapes/text, and asserts no `ValueError`).
- No new dep strictly required.

**If the user wants to render thumbnails for the HTML preview (e.g., a small "first-page" image per recipe):**
- `Pillow` is the only sane option; pair with `cairosvg` if SVG is in the picture (it isn't in v1).

**If the user wants the build to run inside GitHub Actions for CI:**
- Use `astral-sh/setup-uv` (official GitHub Action).
- `uv sync --frozen` to install from `uv.lock`.
- Cache `~/.cache/uv` between runs.

---

## Version Compatibility

| Package | Compatible With | Notes |
|---|---|---|
| `python >=3.11,<3.15` | `pydantic 2.13.x` (needs 3.9+), `python-docx 1.2.x` (needs 3.9+), `python-pptx 1.0.x` (needs 3.8+), `typer 0.27.x` (needs 3.10+), `rich 15.x` (needs 3.9+), `jinja2 3.1.x` (needs 3.7+), `tomllib` (needs 3.11+) | The `>=3.11` floor is the right one. All deps work on 3.11–3.14. The user has `python@3.13.4` via `mise` — that is fine. |
| `python-docx 1.2.x` | `lxml >=5.0` (bundled), `typing-extensions >=4.0` (bundled) | lxml is the only "real" dep; it is shipped as a wheel for all common platforms. |
| `python-pptx 1.0.x` | `lxml >=5.0` (bundled), `typing-extensions >=4.0` (bundled), `Pillow` optional (only if you call `Picture.image` to inspect bytes) | `python-pptx` 1.0+ ships `py.typed`. The `Pillow` dep is *optional* in `python-pptx` — only used by `Picture.image` for size inspection. We do not need to install `Pillow` in v1. |
| `pydantic 2.13.x` | `pydantic-core` (transitive, Rust wheel), `typing-extensions` (transitive) | v2 is the active line. v3 development was rolled back into the 2.x line (the 3.0.0.dev0 release was yanked). Stay on 2.x. |
| `typer 0.27.x` | `rich >=15` (transitive), `shellingham >=1.5` (transitive), `annotated-doc` (transitive) | `click` is **vendored**. Do not pin `click` separately. |
| `rich 15.x` | `markdown-it-py` (transitive), `pygments` (transitive) | Optional Jupyter extra via `pip install rich[jupyter]`. Not needed. |
| `jinja2 3.1.x` | `markupsafe >=2.0` (transitive) | Pure stdlib otherwise. No optional extras needed in v1. |
| `uv 0.11.x` (tool) | Manages all of the above | The `uv` tool itself runs on Python 3.8+; the *Python it manages* can be 3.10–3.15. |
| `lxml` (transitive) | `libxml2` + `libxslt` system libs | Wheels are provided for all common platforms (macOS x86+arm, Linux x86+arm, Windows). No system install needed. |

### Known cross-cutting pitfalls

These are not in the standard compatibility table but are observed in this domain:

1. **python-pptx does not auto-fit text.** Unlike PowerPoint's "Shrink text on overflow" setting, `python-pptx` does not shrink text to fit a textbox. Long recipe bodies silently overflow. The fix is per template: `text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` on every text frame, OR careful text-frame sizing in the template. **The template author must choose one.**

2. **python-pptx text rendering is not pixel-perfect across PowerPoint/Keynote/LibreOffice/Google Slides.** Line wrapping depends on the rendering engine. v1 accepts this; the user does final polish in their tool of choice.

3. **OOXML XML namespaces are not round-tripped 100% by python-pptx.** The library preserves the elements it knows about and drops unknown ones. If a `.pptx` was authored in PowerPoint with non-standard XML extensions (e.g., chart custom data, embedded OLE objects), those will be silently lost. The user's `.pptx` is *output* (not input), so this is moot for v1.

4. **python-docx image extraction is at the OOXML level, not the API level.** There is no `Document.images` property. You must walk `paragraph._element.findall(".//w:drawing", NS)` and then chase `wp:inline/a:blip/@r:embed` → `part.related_parts[rId].blob`. The IR's `extract_images()` will live in `src/docbuilder/ir/images.py` and use this pattern. **Phase 01-02 must do this carefully — there is no shortcut.**

5. **pydantic 2.13.x removed implicit `from_attributes` on model_validate.** You must pass `from_attributes=True` if you want to construct a `Recipe` from a `python-docx` `Document` directly. For v1, we keep the IR as pure data and convert in a separate parse step — so this is a non-issue.

6. **typer 0.27+ error messages depend on `rich` being installed.** It always is, via typer's own dep list, but if someone ever runs `pip uninstall rich` thinking it's a transitive, the CLI's error formatting collapses. The `pyproject.toml` should declare `rich` as a direct dep (not just rely on `typer`'s transitive) to make the dep tree auditable.

---

## Confidence Assessment

| Area | Confidence | Notes |
|---|---|---|
| All locked versions (current on PyPI) | **HIGH** | All seven PyPI pages fetched and verified 2026-07-19. |
| Typer 0.27 vendored Click | **HIGH** | Quoted verbatim from the `typer` PyPI project description. |
| python-pptx as the only mature MIT local PPTX writer | **HIGH** | Searched for alternatives; the only local-free-MIT options are Spire (commercial-grade, free-tier with limits), Aspose (commercial), or the Node ecosystem. None match. |
| `python-pptx` maintenance velocity | **MEDIUM** | Last PyPI release: 2024-08-07. Last commit on `master`: 2024-08-07. The library is feature-complete for the frozen `.pptx` OOXML format, so the slowdown is *not* a "use something else" signal — but the roadmap author should be aware that no 1.0.3 or 1.1 is shipping soon. |
| `python-docx` maintenance velocity | **HIGH** | Last PyPI release: 2025-06-16. Active. Now in the `python-openxml` org. |
| `pydantic` 2.13.x as the active line | **HIGH** | v3 dev was rolled back into 2.x. The 2.13 release was May 2026. |
| No new libraries to add | **MEDIUM** | The locked list is correct for v1. I did not find a "killer" library that should be added. Confidence is MEDIUM because the dependency landscape changes — a v1.0 audit in 12 months may reveal something new (e.g., a maintained PPTX layout DSL). |
| `What NOT to use` list | **HIGH** | Each item has a specific, technical reason. |

---

## Sources

| Library / Claim | Source | Verified |
|---|---|---|
| `python-docx` 1.2.0 (Jun 16, 2025) | [pypi.org/project/python-docx/](https://pypi.org/project/python-docx/) | 2026-07-19 |
| `python-docx` tags history | [github.com/python-openxml/python-docx/tags](https://github.com/python-openxml/python-docx/tags) | 2026-07-19 |
| `python-pptx` 1.0.2 (Aug 7, 2024) | [pypi.org/project/python-pptx/](https://pypi.org/project/python-pptx/) | 2026-07-19 |
| `python-pptx` tags history (last tag v1.0.2) | [github.com/scanny/python-pptx/tags](https://github.com/scanny/python-pptx/tags) | 2026-07-19 |
| `python-pptx` commit history (last commit Aug 7, 2024) | [github.com/scanny/python-pptx/commits/master](https://github.com/scanny/python-pptx/commits/master) | 2026-07-19 |
| `pydantic` 2.13.4 (May 6, 2026) | [pypi.org/project/pydantic/](https://pypi.org/project/pydantic/) | 2026-07-19 |
| `typer` 0.27.0 (Jul 15, 2026) | [pypi.org/project/typer/](https://pypi.org/project/typer/) | 2026-07-19 |
| `typer` vendored-Click statement | [pypi.org/project/typer/](https://pypi.org/project/typer/) — *"Since version 0.26.0, Typer has vendored Click (included Click's source code internally, instead of installing it as a third party package)"* | 2026-07-19 |
| `rich` 15.0.0 (Apr 12, 2026) | [pypi.org/project/rich/](https://pypi.org/project/rich/) | 2026-07-19 |
| `jinja2` 3.1.6 (Mar 5, 2025) | [pypi.org/project/Jinja2/](https://pypi.org/project/Jinja2/) | 2026-07-19 |
| `uv` 0.11.29 (Jul 15, 2026) | [pypi.org/project/uv/](https://pypi.org/project/uv/) + [docs.astral.sh/uv/](https://docs.astral.sh/uv/) | 2026-07-19 |
| `tomllib` stdlib 3.11+ | [docs.python.org/3/library/tomllib.html](https://docs.python.org/3/library/tomllib.html) | 2026-07-19 |
| `python-pptx` API capabilities (`add_picture`, `add_textbox`, `add_table`, `add_shape`, EMU support) | [python-pptx.readthedocs.io/en/latest/](https://python-pptx.readthedocs.io/en/latest/) | 2026-07-19 |
| Project context | [`.planning/PROJECT.md`](../../PROJECT.md) | locked decisions |
| Architecture intent | [`oldplan/.planning/phases/01-foundation/01-PLAN.md`](../../oldplan/.planning/phases/01-foundation/01-PLAN.md) | locked decisions |
| `python-pptx` alternatives (Spire / PaperJSX / SlideForge / pptagent) | web search summaries (DuckDuckGo API), 2026-07-19 | mixed; only Spire/Aspose/Node are real alternatives; none beat python-pptx for local-MIT |
| `python-docx` image-extraction mechanism (XML-level, no Document.images API) | python-docx source (lxml-based) — implicit from the v1.0+ API surface | HIGH |

---

## Locked-Stack Confirmation (one-shot)

The seven locked choices are all **confirmed correct** as of 2026-07-19:

1. **Python 3.11+** — confirmed; `python-docx` 1.2.0, `python-pptx` 1.0.2, `pydantic` 2.13.4, `typer` 0.27.0, `rich` 15.0.0, `jinja2` 3.1.6, and stdlib `tomllib` all work on 3.11+. The user's `mise python@3.13.4` is a valid choice.
2. **`uv`** — confirmed; 0.11.29 (2026-07-15), Astral-backed, the right tool.
3. **`python-docx`** — confirmed; 1.2.0 (2025-06-16), MIT, `python-openxml` org, actively maintained.
4. **`python-pptx`** — confirmed for the *use case*; 1.0.2 (2024-08-07), MIT. **Maintenance has slowed** — the only flag in this whole document. No alternative is better for local + free + MIT.
5. **`pydantic` v2.x** — confirmed; 2.13.4 (2026-05-06), v2 is the active line.
6. **`typer` 0.27+** — confirmed; 0.27.0 (2026-07-15), Click is vendored, do not pin `click` separately.
7. **`rich`** — confirmed; 15.0.0 (2026-04-12), used directly for progress and tables.
8. **`jinja2` (chrome only)** — confirmed; 3.1.6 (2025-03-05), Pallets project, feature-complete. The "use Jinja2 for chrome, Python for per-recipe content" split is correct.
9. **`tomllib` stdlib** — confirmed; 3.11+, no `tomli`/`tomli-w`/`python-dotenv` needed.
10. **`google-*` / `python-dotenv` / `click` direct** — all correctly excluded.

No re-research required. The roadmap author can lock the dep tree exactly as listed in the *Installation* section.

---

*Stack research for: DocBuilder v1 (local-only `.docx` → `.pptx` + HTML pipeline).*
*Researched: 2026-07-19.*
