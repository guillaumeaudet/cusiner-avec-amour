## Project

**DocBuilder**

DocBuilder is a local-only CLI that converts a folder of recipe `.docx` files into a single, print-ready `.pptx` (plus an HTML preview) — using one of 3–5 layout templates, with a Table of Contents inferred from the folder hierarchy. The user opens the `.pptx` in PowerPoint/Keynote/LibreOffice, or imports it to Google Slides manually if they want a Slides URL. There is no network, no OAuth, and no Google API in the tool itself.

**Core Value:** A user with N recipe `.docx` files in a local folder can run `docbuilder build` and get back a book-shaped `.pptx` (and an HTML preview they can iterate against) — with TOC, section dividers, and consistent per-recipe layout — that they can finalize, print, or further edit as a single artifact.

### Constraints

- **Tech stack**: Python 3.11+ with `python-docx`, `python-pptx`, `jinja2` (for layout chrome only), `pydantic` v2.x, `typer` 0.27.x, `rich`, managed by `uv`. No `google-*` packages, no `python-dotenv`, no `click` (vendored by typer), no `Pillow` in v1. Full research detail: `.planning/research/STACK.md`.
- **Runtime**: Local CLI. No server, no cloud deployment.
- **Auth**: None. The tool does not authenticate to anything.
- **Network**: Zero outbound network calls during a build. *Why: Privacy + offline-ability + determinism.*
- **Data locality**: User's recipe content stays on disk. The tool never uploads anywhere.
- **Cost**: Free. All deps are open-source PyPI packages; no SaaS.
- **Python version**: `>=3.11` (required by `pydantic` 2.x, stdlib `tomllib`).
- **Package manager**: `uv` (lockfile, fast, replaces `pip`+`venv`+`pip-tools`).

### Library ground rules

- Do **not** declare directly: `lxml`, `click`, `shellingham`, `annotated-doc`, `pydantic-core` — all transitive (via `python-docx`/`python-pptx`/`typer`/`pydantic`).
- Do **not** reach for: `docx2txt`/`mammoth` (wrong abstraction layer for the IR), `docx2python` (sporadic maintenance), LibreOffice headless (lossy round-trip), any Google API, `httpx`/`requests` (zero network calls by design), `Pillow` (v1.x seam only).
- Bounded version ranges in `pyproject.toml` (`>=X,<Y`); `uv.lock` pins exacts for reproducibility.
- Dev tools: `ruff` (lint+format), `pytest`, `mypy`. Tests are golden-file / pure-data — no `unittest.mock` for parser tests.
- Image edits made in Word (crop/rotate/flip/resize) are stored non-destructively as OOXML metadata (`wp:extent`, `a:srcRect`, `a:xfrm`); preserve them by reading the metadata, never by re-encoding image bytes.

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
