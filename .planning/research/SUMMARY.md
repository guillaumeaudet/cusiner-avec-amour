# Project Research Summary

**Project:** DocBuilder
**Domain:** Local-only Python CLI — recipe `.docx` → book-shaped `.pptx` + HTML preview
**Researched:** 2026-07-19
**Confidence:** HIGH

## Executive Summary

DocBuilder is a personal, local-only document build pipeline: many recipe `.docx` files under a folder hierarchy become one print-ready `.pptx` plus a browser-viewable HTML preview. Experts build this class of tool as a **three-stage pipeline with a typed Intermediate Representation (IR)** — the same shape as static site generators and Pandoc — so parsers and renderers stay decoupled. The locked stack (Python 3.11+, `uv`, `python-docx`, `python-pptx`, Pydantic v2, Typer, Rich, Jinja2 for chrome only) is confirmed correct; no Google API, no network, no secrets.

**Recommended approach:** Ship v1 as **one coarse MVP phase with three sequential plans** — (1) scaffold + config + folder walker, (2) parse + IR + images, (3) templates + dual render + atomic write. The IR is the linchpin; each template owns imperative HTML and PPTX renderers; the build is a pure function of `data/Recettes/`, `templates/`, and `docbuilder.toml`. Differentiator vs pandoc/Quarto/docx2pdf is **recipe-book structure** (cover → TOC → section dividers → one page/slide per recipe) with per-folder/per-recipe template assignment — not generic conversion.

**Key risks:** French Word heading styles (`Titre 1` vs `Heading 1`), OOXML-level image extraction (no `Document.images`), silent PPTX text overflow, TOC hyperlinks wired before final slide order, and Unicode folder names (`Déjeuners et collations`). Mitigate with French-aware fixtures, explicit XML image walk, auto-fit or documented overflow policy, create-all-slides-then-link, NFC normalization + quoted TOML keys, and atomic `.tmp/` → rename so failures never corrupt the last good build.

## Key Findings

### Recommended Stack

All locked dependencies verified on PyPI (2026-07-19). No re-research needed. One forward-compat flag: `python-pptx` 1.0.2 has had no release since 2024-08-07 — still the right MIT local writer; OOXML format is frozen.

**Core technologies:**
- **Python `>=3.11,<3.15`** (prefer 3.12/3.13) — runtime; floor driven by stdlib `tomllib`
- **uv** — project + lockfile manager; replaces pip/venv/pip-tools
- **python-docx `>=1.2,<2`** — `.docx` parse (paragraphs, runs, styles, images via OOXML)
- **python-pptx `>=1.0.2,<2`** — `.pptx` write (slides, pictures, text frames, hyperlinks)
- **pydantic `>=2.13,<3`** — typed Recipe IR; `model_dump_json` for `validate`
- **typer `>=0.27,<0.28`** — CLI (`build` / `validate` / `clean`); Click vendored — do not pin `click`
- **rich `>=15,<16`** — progress, IR tree, errors (declare direct, not only transitive)
- **jinja2 `>=3.1.6,<4`** — page chrome only (header/footer/TOC wrapper), not per-recipe body
- **tomllib (stdlib)** — `docbuilder.toml`; no dotenv/YAML

**Do not add in v1:** `google-*`, `Pillow`, `weasyprint`/`playwright`, `httpx`/`requests`, `click` direct, `lxml` direct, watch mode deps.

Details: [STACK.md](./STACK.md)

### Expected Features

**Must have (table stakes — P1):**
- `docbuilder build` → HTML preview + `.pptx` (atomic write under `.build/book/`)
- `docbuilder validate <file.docx>` → print IR (side-effect-free)
- `docbuilder clean` → remove build output
- `docbuilder.toml` (source, output, toc.order, templates.*)
- Recursive walk of `data/Recettes/`; section = parent folder; `recipeId` from filename
- Pydantic Recipe IR: headings, lists, bold/italic/underline, images (bytes + EMU + alt), section-agnostic roles
- 5 default templates: `simple`, `image-top`, `image-left`, `two-column`, `cover`
- TOC from folder hierarchy with HTML + PPTX links; cover + section dividers
- Build progress + final report (Rich); unit + snapshot tests

**Should have (differentiators — still P1):**
- Offline browser-portable HTML (no CDN) — iteration loop: edit template → build → refresh
- Per-folder + per-recipe template assignment via TOML
- Image dedup by sha256
- Per-template Python renderers (HTML + PPTX pair)
- `Recette Ancien Format/` → warning + force `simple`

**Defer (v1.x / v2+):**
- PDF export, watch mode, multi-folder source, tables in IR, Pillow optimize, French CLI, EPUB/MOBI
- Recipe-NLP, PPTX page numbers in TOC, alphabetical index, build cache, WYSIWYG editor
- **Rejected:** OAuth/Google API, Drive re-sync, edit engine

Details: [FEATURES.md](./FEATURES.md)

### Architecture Approach

Canonical pipeline: **CLI → Config → Ingest (BookTree) → Parse (Recipe IR + image files) → Assign template → Render HTML ∥ Render PPTX → Atomic output.** IR is pure content (not PPTX shapes). Host owns slide order; templates own slide content. Full rebuild every run — no cache/manifest. v1.x features (PDF, watch, Pillow, Drive pull) attach as new modules at documented seams with &lt;100 lines of existing-code churn combined.

**Major components:**
1. **cli / config** — Typer entrypoints; TOML → Config
2. **ingest** — FolderWalker → BookTree (paths only)
3. **ir** — models, parser, section_role heuristic, images (sha256 dedup)
4. **templates** — loader, assign (recipe → folder → global), builtins + user `templates/`
5. **render** — html, pptx, toc, Jinja2 chrome
6. **output** — BuildPaths + atomic writer

**Build order (validated):** 01-01 scaffold → 01-02 parse/IR → 01-03 templates/render. Linear dependencies; each plan is demoable.

Details: [ARCHITECTURE.md](./ARCHITECTURE.md)

### Critical Pitfalls

1. **Heading detection by English `style.name` only** — Add French aliases (`Titre 1`), outlineLvl fallback, first-paragraph title fallback; French golden fixtures (01-02).
2. **No `Document.images` API** — Explicit OOXML walk for drawings/blips; multi-image fixtures (01-02).
3. **Silent PPTX text overflow** — `TEXT_TO_FIT_SHAPE` or documented multi-slide policy; long-recipe fixture (01-03).
4. **TOC links before final slide order** — Create all slides first, wire hyperlinks last; slide-count integrity assert (01-03).
5. **Accented folders break TOML/sort** — NFC normalize at walker; quoted TOML keys; explicit `[toc].order` (01-01).
6. **Non-atomic build** — Stage under `.tmp/`, rename on success only (01-01 paths, 01-03 finalize).
7. **Junk files (`~$*`, `._*`)** — Skip locks/hidden/non-docx (01-01).
8. **Template/IR field mismatch** — Templates consume section-agnostic IR only; warn on missing role, don't crash (01-02/01-03).
9. **Byte-identical PPTX myth** — Assert structural identity (slides, text, image hashes), not zip bytes (01-03).
10. **Google Slides import lossiness** — Document handoff as best-effort; success = PowerPoint/Keynote/LibreOffice (README).

Details: [PITFALLS.md](./PITFALLS.md)

## Implications for Roadmap

### Recommended structure: single MVP phase, three plans

Research **validates** the locked design. Do **not** split into multiple roadmap phases for v1 — one phase keeps the vertical slice coherent and matches the linear dependency chain. Use three plans inside Phase 1:

| Plan | Name | Delivers |
|------|------|----------|
| **01-01** | Scaffold + config + ingest | Runnable CLI stubs, `docbuilder.toml`, BookTree from `data/Recettes/`, paths, README handoff |
| **01-02** | Parse + IR + images | `parse_recipe` → Recipe; image extract/dedup; `validate` live; golden fixtures |
| **01-03** | Templates + dual render | 5 templates, assign resolver, HTML + PPTX + TOC links, atomic write, `clean`, build report |

### Phase 1: Foundation MVP (single phase)

**Rationale:** Every P1 requirement depends on IR before render, and render depends on BookTree + config. Splitting into separate roadmap phases would block end-to-end demos and inflate process overhead for a ~one-milestone personal CLI.

**Delivers:**
- One-command `docbuilder build` over `data/Recettes/` → `.build/book/index.html` + `book.pptx`
- Cover, TOC (linked), section dividers, one slide/page per recipe
- Template iteration loop without network
- Tests: parser goldens, walker, assign, TOC integrity, structural PPTX asserts

**Addresses (from FEATURES):** OPS-01..03, INGEST-01, PARSE-01..05, OUT-01..03, OUT-07, TOC-01..03, image dedup, 5 templates, assignment, atomic build

**Avoids (from PITFALLS):** Locale headings, missing images, overflow, TOC order, Unicode config, junk files, non-atomic corrupt output, template/IR wishful schema

**Tighteners to bake into plans (from ARCHITECTURE §4.4):**
- Name `BookTree` / `BuildPaths` early (01-01) so 01-02 does not hard-code paths
- `docbuilder validate` is an **01-02** deliverable (not 01-03)
- Ship `simple` + `cover` first in 01-03, then remaining three layouts
- Fail-the-whole-build policy documented in 01-01
- Structural (not byte) idempotency criterion for PPTX
- Fixture generator script for reproducible golden `.docx` files

### Phase ordering rationale

- **Ingest before parse:** Parser needs stable paths, section names, and `recipeId` stubs from the walker.
- **Parse before render:** IR schema is the public contract for templates; lock models early to avoid cascade edits.
- **Templates last:** PPTX/HTML need full Recipe + assignment + staging paths; atomic write closes the loop.
- **Single phase:** Matches “pure function of disk” architecture — value only appears when all three plans land together.
- **No Phase 0 Google/OAuth:** Explicitly rejected; do not resurrect from `oldplan/`.

### Post-MVP (not Phase 1)

Track as v1.x seams after MVP ships — do not schedule as parallel phases now:
- `--pdf`, `watch`, tables in IR, Pillow, multi-folder source, French messages, EPUB

### Research Flags

**Needs deeper research during plan-phase:**
- **Plan 01-02 (parser/images):** OOXML image extraction edge cases (floating anchors, tables); French style alias map against real `data/Recettes/` samples; table-degrade-to-text behavior on real files
- **Plan 01-03 (PPTX):** `python-pptx` hyperlink API (`target_slide`) verification; page size (book trim vs 16:9) decision if still open; auto-fit vs multi-slide overflow policy; cross-app open smoke (PowerPoint/Keynote/LibreOffice)

**Standard patterns (skip extra research-phase):**
- **Plan 01-01:** Typer CLI, uv/`pyproject.toml`, tomllib config, pathlib walker — well-documented
- Atomic rename, Pydantic models, Rich progress, Jinja2 chrome wrappers

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All versions verified on PyPI 2026-07-19; locked choices confirmed |
| Features | HIGH | Table stakes/anti-features locked in PROJECT.md + 01-PLAN; differentiators MEDIUM only on competitor novelty |
| Architecture | HIGH | Pipeline pattern standard; 3-plan order validated; seams for v1.x explicit |
| Pitfalls | HIGH | Cross-checked against stack/arch/features and library OOXML realities |

**Overall confidence:** HIGH

### Gaps to Address

- **Real corpus heading styles:** Confirm whether `data/Recettes/` uses `Heading *`, `Titre *`, or bold-Normal — sample during 01-02 planning before finalizing alias map.
- **PPTX page size:** Open question in old plan (6×9 / A5 / Letter) — decide in 01-03 discuss/plan; default a book-ish size, not 16:9.
- **Overflow policy:** Auto-fit vs multi-slide for long recipes — pick one in 01-03; document in template contract.
- **python-pptx maintenance:** No alternative better for local MIT; accept slow release cadence; pin range and smoke-test opens.
- **Google Slides parity:** Do not gate v1; one manual import note in README only.
- **Idempotency wording:** Drop “byte-identical PPTX” from success criteria; use structural identity.

## Sources

### Primary (HIGH confidence)

- `.planning/PROJECT.md` — locked requirements, pivot, key decisions, out of scope
- `.planning/research/STACK.md` — PyPI-verified versions, what not to use
- `.planning/research/FEATURES.md` — TS/DIFF/ANTI matrix, MVP definition
- `.planning/research/ARCHITECTURE.md` — pipeline, components, 3-plan validation, v1.x seams
- `.planning/research/PITFALLS.md` — critical pitfalls + phase mapping
- `oldplan/.planning/phases/01-foundation/01-PLAN.md` — locked MVP scope and plan split
- PyPI / official docs: python-docx 1.2.0, python-pptx 1.0.2, pydantic 2.13.4, typer 0.27.0, rich 15.0.0, jinja2 3.1.6, uv 0.11.x (verified 2026-07-19)

### Secondary (MEDIUM confidence)

- Competitor parallels (pandoc, Quarto, Marp) — approximate; no true recipe-book-from-docx peer
- python-pptx maintenance velocity caveat (last release 2024-08-07)

### Tertiary (LOW confidence)

- None material for roadmap structure; remaining gaps are implementation sampling (real folder styles, page size preference)

---
*Research completed: 2026-07-19*
*Ready for roadmap: yes*
