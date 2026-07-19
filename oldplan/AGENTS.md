<!-- GSD:project-start source:PROJECT.md -->

## Project

**DocBuilder**

DocBuilder is a tool that converts a collection of recipe Google Docs into a single, print-ready Google Slides deck designed to be exported as a book. It ingests many individual Docs (each containing a recipe with text, images, and formatting), then transforms them into a unified Slides presentation with an automatically generated table of contents, consistent layout, and global-edit-friendly structure. The output is intended to be exported from Slides to a printable book format (PDF/print).

**Core Value:** A user with N recipe Google Docs can run DocBuilder and get back a book-shaped Google Slides deck — with TOC, consistent layout, and clean source separation — that they can finalize, print, or further edit as a single artifact.

### Constraints

- **Tech stack**: Python 3.11+ with `google-api-python-client` 2.198.0, Typer 0.27.0 (vendored Click), Pydantic v2.13.x, `uv` 0.11.x for project/dependency management. Picked because Google publishes Python-first Workspace SDK samples and the discovery-based client has first-class Docs + Slides + Drive support. (Locked in research phase — see `.planning/research/STACK.md`.)
- **Runtime**: Local CLI / script. No server to host, no cloud deployment.
- **Auth**: Google account with access to the source Docs folder and permission to create Slides in the target Drive.
- **Data**: User's recipe content stays in their own Google account. No third-party storage of recipe text/images.
- **Cost**: Free or near-free. No paid SaaS dependencies beyond Google API quotas (which are generous for personal use).

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Executive Summary

## Recommended Stack

### Language & Runtime

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **Python** | 3.11+ (3.12 recommended) | Primary language | First-party `google-api-python-client` SDK; Google Workspace publishes Python-first samples; the discoverable SDK is in active maintenance; runs on macOS/Linux/Windows with no toolchain. 3.11+ is required by `google-auth` and `pydantic` 2.x. |
| **uv** | 0.11.29 (Jul 2026) | Project + dependency manager | Replaces `pip` + `venv` + `pip-tools` + `pyenv`; 10-100x faster than `pip`; built-in lockfile, scripts, and tool management. Published by Astral (same maintainers as Ruff). |

### Google APIs (the core)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **google-api-python-client** | 2.198.0 (Jun 2026) | Discovery-based client for Docs, Slides, and Drive APIs | Official Google-maintained Python SDK. Even though Google describes it as "in maintenance mode" (no new features, just security/critical bugs), it is still officially supported and is the package Google's own Workspace Python quickstart installs (`pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib`). The 2.x line has a large baked-in discovery document cache which is faster and offline-capable. |
| **google-auth** | 2.56.0 (Jul 2026) | Credential / token-refresh plumbing | Official Google auth library. Handles refresh-token storage and the OAuth lifecycle once you hand it a `Credentials` object. |
| **google-auth-oauthlib** | 1.4.0 (May 2026) | `InstalledAppFlow` for Desktop OAuth | Official Google library providing the `run_local_server(port=0)` flow that opens a browser, captures the auth code, and writes a token. This is the right shape for a local personal CLI. |
| **google-auth-httplib2** | (transitive) | HTTP backend for `google-api-python-client` | Required by the discovery client. Installed automatically as a transitive dep of `google-api-python-client`. |

### CLI & UX

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **typer** | 0.27.0 (Jul 2026) | CLI framework | Modern type-hint-based API (same author as FastAPI). Auto `--help`, auto shell completion (bash/zsh/fish/powershell), nested subcommands. **Since typer 0.26.0, Click is vendored** so we do not declare `click` as a separate dep — this is an important recent change to the ecosystem. |
| **rich** | 15.0.0 (Apr 2026) | Terminal output (progress bars, tables, errors) | Beautiful progress bars for "downloading 47 docs…", pretty tables for the build report, colorized tracebacks. Comes in via typer by default but we use it directly for custom progress and the final build summary. |
| **shellingham** | (transitive via typer) | Detect current shell for completion install | Pulled in by typer. |

### Data & Validation

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **pydantic** | 2.13.4 (May 2026) | Typed intermediate representation (IR) for parsed recipes | Define `Recipe`, `RecipeSection`, `InlineImage`, `SlideLayout` as `BaseModel`s; Pydantic gives validation, JSON serialization for caching, and editor/type-checker support. The IR is the linchpin of the architecture — it decouples parsing from layout so we can re-render without re-fetching. |
| **pydantic-settings** | (compatible with pydantic 2.13) | Config loading from `.env` + TOML/YAML | Optional. Use only if config grows beyond a couple of files; `python-dotenv` is enough for credentials. |

### Configuration & Files

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **python-dotenv** | 1.2.2 (Mar 2026) | Load `.env` for credentials/paths | Standard 12-factor local-CLI pattern. `token.json` is still Google's responsibility (don't move it); `.env` is for the user's `BOOK_FOLDER_ID`, `OUTPUT_FOLDER_ID`, `TEMPLATE_PRESENTATION_ID`, etc. |
| **tomllib** (stdlib, 3.11+) | n/a | Book-level config (cover, fonts, categories) | Use stdlib `tomllib` (3.11+) for the book config. Avoids an extra dep, no TOML serialization needed since we don't write config back. |
| **pathlib** (stdlib) | n/a | Filesystem paths | Use `Path` everywhere; one less dep. |

### Image Handling

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **Pillow** | 12.3.0 (Jul 2026) | Optional: local image optimization | Only needed if we want to resize/optimize images before re-uploading to Drive (e.g., cap at 1600px for print). Optional — most recipes can just pass through the original. |
| **google-api-python-client** `MediaFileUpload` | (included) | Upload image bytes to Drive | The Drive API accepts image bytes via `MediaFileUpload` and returns a Drive file ID; that file ID is then referenced in the Slides `createImage` request. |

### Templating

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **jinja2** | 3.1.6 (Mar 2025) | Configurable slide-layout templates (cover, recipe, TOC) | Allows the user to override the default layout strings in a `templates/` directory without touching code. Slow release cadence (last release March 2025) reflects that it is feature-complete, not abandoned. Python f-strings are fine for the default templates shipped in the package. |

### Testing & Quality

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| **pytest** | 8.x | Test runner | Standard. |
| **pytest-mock** / `unittest.mock` | latest | Stub the Google API clients in tests | Never hit real APIs in unit tests. Use a small set of golden JSON fixtures (recorded Docs API responses) instead. |
| **respx** or **vcrpy** | latest | Optional: record/replay HTTP | If we want true integration tests without touching the network. Optional. |
| **ruff** | latest | Lint + format | Replaces flake8 + isort + black. Single tool, Rust-fast. From the same maintainer as `uv`. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `uv init` | Scaffold the project | `uv` handles pyproject.toml, lockfile, venv. |
| `uv run` | Run the CLI in the project venv | Always use `uv run docbuilder …` in docs. |
| `uvx` | Run tools without installing (e.g., `uvx ruff check`) | Built into `uv`. |
| `mise` (optional) | Manage Python versions | If user has multiple Python versions; otherwise `uv python install 3.12` is enough. |
| `direnv` (optional) | Auto-activate venv per directory | Optional convenience. |

## Installation (the canonical first-run)

# 1. Install uv (one-time)

# 2. Scaffold project

# requires-python = ">=3.11" in pyproject.toml

# 3. Pin the runtime deps

## Authentication: Why OAuth User, Not Service Account

### Recommended: OAuth User (Desktop app)

- The user runs `docbuilder auth login` once.
- A browser window opens via `InstalledAppFlow.run_local_server(port=0)`.
- User signs in to their own Google account, grants access to their own Drive.
- `google-auth` writes `~/.config/docbuilder/token.json` (or equivalent) and refreshes it automatically on subsequent runs.
- The recipe Docs and the output Slides all live in the user's own Drive — no sharing, no delegation, no special project setup beyond "Enable the Google Docs API, Google Slides API, and Google Drive API on a Cloud project and create a Desktop OAuth client."

### Rejected: Service Account

- **Domain-wide delegation** in a Google Workspace org — not applicable to a personal Gmail account.
- **Manually share every source Doc and the target Drive folder with the service account email** as a Viewer/Editor — every new recipe Doc would need a share step before the build can read it. This kills the "one-command" goal.

### Rejected: Workload Identity Federation / ADC for a personal CLI

## Image Workflow (the load-bearing technical decision)

- The URI must be a URL the Slides service can fetch.
- Drive-hosted images work because Drive is on the same auth trust boundary as Slides.
- Public HTTPS URLs also work but are a worse default because: (a) the user has to host the image somewhere; (b) the link is fragile (a recipe image link can break years later).
- The link is granted at create-time, but Slides will fetch a copy and store it on the user's Drive under the hood — so the image survives even if the source Drive file is later deleted.

## Alternatives Considered (single-language is mandated by the question)

| Choice | Recommended | Alternative | When the alternative wins |
|--------|-------------|-------------|---------------------------|
| **Language** | Python | Node.js + TypeScript (`googleapis` 169.x) | The Node SDK is real and works. Choose it only if the user already has a TypeScript-heavy environment and prefers one language everywhere. The Python SDK is more discoverable via Google samples, and `typer`+`pydantic` give a tighter end-to-end Python experience. |
| **Language** | Python | Go (`google.golang.org/api`) | Choose Go if distribution as a single static binary matters (e.g., shipping the CLI to other users). DocBuilder is single-user, so `uv run` is fine. |
| **CLI framework** | Typer | Click directly | Click is vendored by Typer since 0.26.0, so we get Click under the hood anyway. Use Typer for the type-hint-driven DX. |
| **CLI framework** | Typer | `argparse` (stdlib) | Argparse is fine for ≤2 flags. DocBuilder will have subcommands (`build`, `auth`, `validate`, `add-footer`, `export-pdf`), so a real CLI framework pays off. |
| **Data model** | Pydantic v2 | `dataclasses` (stdlib) | Dataclasses are fine for the IR. Choose Pydantic if you want JSON-schema export, validation, and free `model_dump_json()` for caching. The two are not mutually exclusive — Pydantic v2 *is* built on dataclasses-like internals. |
| **Config format** | TOML (stdlib `tomllib`) | YAML (`PyYAML` 6.0.3) | TOML is fine for our small config (cover, fonts, categories). YAML is more human-friendly for nested structures if the user is hand-editing complex book configs. We suggest TOML by default and YAML optional. |
| **Templating** | Jinja2 + f-strings | Mustache/Handlebars (via `chevron` or `pybars3`) | Jinja2 is the de facto standard in Python. Mustache/Handlebars are leaner. For a personal tool with three or four layout templates, Jinja2 is overkill but harmless. Use f-strings for the default templates to keep the dep tree small. |
| **Image processing** | Pillow (optional) | No image processing | Skip Pillow if you trust the source image quality. Add it only if you observe oversized originals (>2 MB per photo is a sign to resize). |
| **Test fixtures** | `vcrpy` recorded HTTP | `respx` mocked | `vcrpy` records real `google-api-python-client` calls and replays them — higher fidelity, slower tests. `respx` mocks the HTTP layer directly — faster, more brittle. Default to `vcrpy` for Docs/Slides; use `respx` only for unit-level tests. |

## What NOT to Use

| Avoid | Why | Use instead |
|-------|-----|-------------|
| `google-cloud-docs` / `google-cloud-slides` (Cloud client libraries) | These Cloud client libraries do not exist — Google has no first-party Cloud client for Docs or Slides. `google-api-python-client` is the only official Python option. | `google-api-python-client` 2.198.x. |
| `python-pptx` for the Slides output | `python-pptx` produces `.pptx` files but does not push them to Google Slides, and `.pptx` → Google Slides → Slides API round-tripping loses formatting and re-introduces the same problem. | The Slides API directly. |
| Service account for a personal Drive | Requires either Workspace org delegation or per-Doc sharing — both break the one-command workflow. | OAuth user (Desktop app flow) via `google-auth-oauthlib`. |
| `httpx` / `requests` for Google API calls | The discovery-based client handles batching, retries, auth, and pagination. Hand-rolling it is a project by itself. | `googleapiclient.discovery.build("docs"/"slides"/"drive", "v1", credentials=creds)`. |
| Pinning an exact version like `==2.198.0` | The library releases weekly. Pinning loses you the auto-cached discovery updates. | Use `>=2.198,<3` in `pyproject.toml`; let `uv.lock` lock the exact resolved version. |
| `click` as a direct dep | Since typer 0.26.0, Click is vendored into typer. Declaring `click` separately risks version drift between the vendored copy and the installed one. | Just `uv add typer`. typer handles the rest. |
| `pydantic` v1 (1.10.x) | v1 is in security-only maintenance; v2 is 5-50x faster and is where new features land. | pydantic 2.13.x. |
| `python-docx` | Different format family (`docx` is Word). Recipe Google Docs are Google-native, not Word files. | Docs API only. |
| `gcloud` CLI / Cloud SDK | Adds a 300 MB+ binary dependency for no gain over the Python SDK. | Direct `google-api-python-client` calls. |
| `pip` + `requirements.txt` | Works, but `uv` is faster, locks reproducibly, and replaces `pip` + `venv` + `pip-tools` + `pyenv`. | `uv` with `uv.lock`. |
| `setup.py` (legacy) | `setup.py` is replaced by `pyproject.toml` in PEP 517/518/621. | `pyproject.toml` only. |
| `pickle` for caching the IR | Pickle is unsafe across versions, not human-readable, and not language-portable. | `model.model_dump_json()` (Pydantic) — version-tolerant and diffable. |
| `selenium` / browser automation for auth | `InstalledAppFlow.run_local_server()` does the browser dance natively. | `InstalledAppFlow` from `google-auth-oauthlib`. |

## Stack Patterns by Variant

- Drop Pillow. Pass through whatever the Docs API gives you. Drive will re-encode on display anyway.
- Add Pillow to the pipeline between "fetch contentUri" and "upload to Drive" for resize, format conversion (JPG/PNG/WebP), and EXIF strip.
- Switch language to Go (`google.golang.org/api` + `cobra`) and compile. Python with PyInstaller is a worse answer — large binaries, slow startup, dependency surprises.
- Stay on Python, add FastAPI for a thin wrapper, expose `docbuilder build` as an HTTP endpoint. The same Typer commands become API handlers with `typer.main.get_command(app)`.
- Add a Docling / unstructured / pypdf branch in front of the IR. The Slides output stays the same. The Pydantic IR is the contract that makes this possible.

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `google-api-python-client>=2.198,<3` | `google-auth>=2.56`, `google-auth-oauthlib>=1.4`, `google-auth-httplib2` (transitive) | The 2.x major is stable and required for the offline-cached discovery docs. v1.x is end-of-life. |
| `typer>=0.27,<0.28` | `rich>=13`, `shellingham>=1.5` | Vendored `click` since 0.26.0 — do **not** pin `click` separately or you'll get a duplicate. |
| `pydantic>=2.13,<3` | `pydantic-core` (transitive) | Pydantic v3 dev line was rolled back into 2.x (the 3.0.0.dev0 release was yanked). Stay on 2.x. |
| `uv` (project tool) | All of the above | `uv` resolves transitives from `pyproject.toml` + `uv.lock`. |
| `python>=3.11` | All of the above | Required by `google-auth`, `pydantic` 2.x, `typer` 0.27. Python 3.12 is the current sweet spot. |
| `pillow>=12.0` (optional) | `python>=3.10` | Only needed if you opt into image resizing. |
| `jinja2>=3.1` | `python>=3.7` | Mature; slow release cadence = feature-complete, not stale. |

## OAuth Scope Selection (for the OAuth consent screen)

| Scope | Purpose |
|-------|---------|
| `https://www.googleapis.com/auth/documents.readonly` | Read recipe Google Docs |
| `https://www.googleapis.com/auth/presentations` | Create and write the output Slides deck |
| `https://www.googleapis.com/auth/drive.file` | Create image files in the user's own Drive (scoped to files the app creates, not full Drive access) |

## Sources

| Library | Source | Confidence |
|---------|--------|------------|
| `google-api-python-client` 2.198.0 | [pypi.org/project/google-api-python-client](https://pypi.org/project/google-api-python-client/) — release date 2026-06-25; "in maintenance mode, but still officially supported" wording quoted from the package description | HIGH |
| `google-auth` 2.56.0 | [pypi.org/project/google-auth](https://pypi.org/project/google-auth/) — release date 2026-07-13 | HIGH |
| `google-auth-oauthlib` 1.4.0 | [pypi.org/project/google-auth-oauthlib](https://pypi.org/project/google-auth-oauthlib/) — release date 2026-05-07 | HIGH |
| `typer` 0.27.0 + vendored Click note | [pypi.org/project/typer](https://pypi.org/project/typer/) — release date 2026-07-15; "Since version 0.26.0, Typer has vendored Click" quoted from the package description | HIGH |
| `click` 8.4.2 | [pypi.org/project/click](https://pypi.org/project/click/) — release date 2026-06-24 | HIGH |
| `pydantic` 2.13.4 | [pypi.org/project/pydantic](https://pypi.org/project/pydantic/) — release date 2026-05-06 | HIGH |
| `uv` 0.11.29 | [pypi.org/project/uv](https://pypi.org/project/uv/) — release date 2026-07-15 | HIGH |
| `python-dotenv` 1.2.2 | [pypi.org/project/python-dotenv](https://pypi.org/project/python-dotenv/) — release date 2026-03-01 | HIGH |
| `pillow` 12.3.0 | [pypi.org/project/pillow](https://pypi.org/project/pillow/) — release date 2026-07-01 | HIGH |
| `rich` 15.0.0 | [pypi.org/project/rich](https://pypi.org/project/rich/) — release date 2026-04-12 | HIGH |
| `jinja2` 3.1.6 | [pypi.org/project/Jinja2](https://pypi.org/project/Jinja2/) — release date 2025-03-05 | HIGH |
| `PyYAML` 6.0.3 | [pypi.org/project/PyYAML](https://pypi.org/project/PyYAML/) — release date 2025-09-25 | HIGH |
| OAuth Desktop flow pattern | [developers.google.com/docs/api/quickstart/python](https://developers.google.com/docs/api/quickstart/python) and `…/slides/api/quickstart/python` — both last updated 2026-06-30; use `InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)` + `flow.run_local_server(port=0)` | HIGH |
| Image workflow (createImage) | [developers.google.com/slides/api/guides/add-image](https://developers.google.com/slides/api/guides/add-image) (referenced via official quickstart) | HIGH |
| `googleapis` Node SDK and `google.golang.org/api` versions | Not verified (npm registry returned anti-bot 403s in this environment). Default position: the Google-supported Python SDK is the primary path; Node/Go are documented alternatives, not recommendations. | LOW (version numbers unverified; existence and ecosystem position HIGH from training data) |

- The exact rate limits and quota costs of the Slides `batchUpdate` API for a presentation with N pages (Slides API does not officially publish a per-presentation cap, but practical limits are observed in community discussion). Recommend running a stress test in the ingestion phase if the user's recipe book is large (>100 recipes).
- Whether Drive-hosted images in `createImage` are *copied* into the Slides presentation (so deleting the source Drive file later does not break the deck) or *referenced* (so deleting does break it). Google's docs say "copied" but the behavior was observed to vary historically; verify in the build phase.
- Whether the user needs to enable billing on their Google Cloud project for the Slides API. The Slides API has a free quota, but enabling it on a project that has billing disabled sometimes shows confusing errors. Phase-specific research: small test project first.

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
