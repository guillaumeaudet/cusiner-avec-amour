---
phase: 01
plan: 01
subsystem: scaffold
requirements-completed: [OPS-01, OPS-02, OPS-03, INGEST-01, INGEST-02, INGEST-03]
key-files-created:
  - pyproject.toml
  - uv.lock
  - docbuilder.toml
  - README.md
  - src/docbuilder/cli.py
  - src/docbuilder/config.py
  - src/docbuilder/logging.py
  - src/docbuilder/ingest/book_tree.py
  - src/docbuilder/ingest/folder_walker.py
  - src/docbuilder/output/paths.py
  - tests/unit/test_config.py
  - tests/unit/test_walker.py
  - tests/unit/test_zero_google_deps.py
key-decisions:
  - "Walking Skeleton first: docbuilder build exits 0 and writes .build/book/index.html before parser/render breadth."
  - "BuildPaths exposes target/staging/images for downstream atomic write and image extraction."
  - "TOML folder keys are NFC-normalized at load time; quoted non-ASCII keys in the example file."
  - "Folder walker skips . / ~$ / ._ prefixes and non-.docx extensions; empty sections are kept."
  - "Recette Ancien Format is flagged is_legacy and emits exactly one WARNING per build."
duration: 15 min
completed: 2026-07-19
---

# Phase 01 Plan 01: Scaffold + Config + Folder Walker — Summary

## Accomplishments

1. **Project scaffold** — `uv`-managed Python project with the locked runtime deps (`python-docx`, `python-pptx`, `pydantic`, `typer`, `rich`, `jinja2`) and dev extras (`pytest`, `pytest-cov`, `mypy`, `ruff`). `docbuilder` console script wired to the Typer app.
2. **Walking Skeleton** — `uv run docbuilder build` exits 0 and creates `.build/book/index.html` (placeholder). The Typer CLI exposes `build`, `validate`, and `clean` subcommands.
3. **Typed config loader** — `docbuilder.toml` parses into a Pydantic `Config` using stdlib `tomllib`. Missing `[source]` and malformed TOML raise `ConfigError` → CLI exit 2. Folder/template keys are NFC-normalized at load time.
4. **Folder walker** — `walk_source_folder` returns a `BookTree` with sections sorted by `[toc].order` then NFC-alpha. It skips hidden files, Word lock files (`~$`), macOS metadata (`._`), and non-`.docx` files. The `Recette Ancien Format` folder is kept with `is_legacy=True` and emits exactly one WARNING per build.
5. **README handoff** — documents install, first run, the fail-the-whole-build policy, the Google Slides import caveat, and how to add templates.
6. **Zero-google-deps test** — `test_zero_google_deps.py` asserts no forbidden Google/network/OAuth/dotenv imports exist in `src/`.

## Verification

- `uv sync --extra dev` succeeds; `uv run docbuilder --help` lists `build`, `validate`, `clean`.
- `rm -rf .build && uv run docbuilder build` exits 0 and `.build/book/index.html` exists.
- `uv run pytest tests/unit -v` passes 12 tests (config + walker + zero-google-deps).
- `grep -rE 'googleapiclient|google\.auth|google_auth_oauthlib|google-api-python-client|python-dotenv|^(import|from) click'` returns zero matches in `src/`.

## Deviations from Plan

None - plan executed exactly as written.

## Next Up

Ready for **01-02: Parse + IR + Images**.
