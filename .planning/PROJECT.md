# DocBuilder

## What This Is

DocBuilder is a local-only CLI that converts a folder of recipe `.docx` files into a single, print-ready `.pptx` (plus an HTML preview) — using one of 3–5 layout templates, with a Table of Contents inferred from the folder hierarchy. The user opens the `.pptx` in PowerPoint/Keynote/LibreOffice, or imports it to Google Slides manually if they want a Slides URL. There is no network, no OAuth, and no Google API in the tool itself.

## Core Value

A user with N recipe `.docx` files in a local folder can run `docbuilder build` and get back a book-shaped `.pptx` (and an HTML preview they can iterate against) — with TOC, section dividers, and consistent per-recipe layout — that they can finalize, print, or further edit as a single artifact.

## Business Context

- **Customer**: Self (recipe book author/editor) — internal creator tool
- **Revenue model**: Not monetized — personal/passion project
- **Success metric**: One-command end-to-end conversion of `data/Recettes/` into a print-ready `.pptx` with correct TOC and no manual cleanup of structure
- **Strategy notes**: The template is the iteration surface (edited in git), the `.pptx` is the deliverable. The user is the publisher; the user does any final layout polish in their tool of choice.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] **OPS-01**: Tool runs as a local CLI built on Typer with subcommands (`build`, `validate`, `clean`)
- [ ] **OPS-02**: Configuration is file-based (`docbuilder.toml` via stdlib `tomllib`)
- [ ] **OPS-03**: README covers install, first run, adding recipes/templates, and the "open `.pptx` in Google Slides" handoff
- [ ] **INGEST-01**: Tool reads `.docx` files from a local source folder (default `data/Recettes`)
- [ ] **PARSE-01**: Parser converts a single `.docx` into a typed Recipe IR (Pydantic v2)
- [ ] **PARSE-02**: IR is section-agnostic (no hard-coded "Ingredients" / "Steps" detection beyond a simple heading match)
- [ ] **PARSE-03**: Inline images are extracted with bytes + alt text + position (EMUs)
- [ ] **PARSE-04**: Parser preserves basic formatting (headings, lists, bold/italic/underline) and paragraph style hints
- [ ] **PARSE-05**: IR is fully unit-testable without mocks (pure data, no I/O beyond reading the `.docx`)
- [ ] **OUT-01**: Tool produces a book-shaped artifact (HTML preview + `.pptx`)
- [ ] **OUT-02**: One consistent slide/page per recipe (template-driven)
- [ ] **OUT-03**: Layout is consistent across all recipes (template-driven)
- [ ] **OUT-07**: Each recipe has a stable `recipeId` (derived from filename)
- [ ] **TOC-01**: Generated book includes a Table of Contents (folder hierarchy)
- [ ] **TOC-02**: TOC entries link to their recipe page (HTML hyperlinks + PPTX slide-link objects)
- [ ] **TOC-03**: TOC is regenerated on every build (cheap, no caching)

### Out of Scope

- **OAuth / Google API** — Not in v1. User opens the `.pptx` in Google Slides manually if they want. *Why: Architecture pivoted to fully local; no auth/quota/network to manage.*
- **Re-syncing from Drive** — Local folder IS the source. *Why: v1.x seam; defer until proven need.*
- **Edit engine / global edits via API** — Replaced by template editing in git + `docbuilder build`. *Why: User is the Edit Engine now; one-command re-build is the iteration loop.*
- **PDF export from the tool** — User prints to PDF from PowerPoint/Keynote, or imports to Google Slides. *Why: v1.x seam (`--pdf` via weasyprint/Chrome headless).*
- **Image optimization (resize, format conversion)** — Pass-through. *Why: Adds Pillow dep; defer until oversized originals observed.*
- **Recipe-specific parsing beyond simple heading match** — v1 only matches `^ingredients?$`, `^steps?$`, `^method$`, `^notes?$` exactly. *Why: Heuristic complexity; v2 if proven need.*
- **Section dividers with real page numbers** — PPTX page numbers are not stable across editors. *Why: TOC shows recipe title + section name; that's the v1 contract.*
- **Watch mode (auto-rebuild on file change)** — User runs `docbuilder build` manually. *Why: v1.x seam.*
- **Table support in the IR** — Tables degraded to text. *Why: v1.x seam.*
- **Multi-folder source support** — Single `data/Recettes/` root. *Why: v1.x seam.*

## Context

- **Input format**: `.docx` (Word) — one per recipe. Each contains the recipe's text, headings, lists, inline images, and basic rich-text formatting. Stored under `data/Recettes/<Section>/<recipe-slug>.docx`.
- **Output format**: `.build/book/index.html` (browser-previewable) + `.build/book/book.pptx` (the deliverable). Built atomically (write to `.tmp/`, rename on success).
- **Source data**: `data/Recettes/` has 9 subfolders: `Bonus/`, `Desserts/`, `Déjeuners et collations/`, `Entrées/`, `Légumes et condiments/`, `Plats principaux/`, `Recette Ancien Format/`, `Salades/`, `Soupes/`. Folder hierarchy IS the section structure (no heuristic category detection).
- **Iteration loop**: Edit a template under `templates/` → `docbuilder build` → open HTML preview in browser → repeat. Zero network.
- **Final handoff**: `.pptx` is opened in PowerPoint/Keynote/LibreOffice, or imported to Google Slides via "Upload to Drive → right-click → Open with → Google Slides" for users who want a Slides URL.
- **User is technical** (chooses to build a tool) — CLI ergonomics matter; HTML preview lets them see iteration results instantly.
- **Architecture pivot (2026-07-18)**: Previous 5-phase design targeted Google Slides as a live, mutable artifact (OAuth, Drive sync, `batchUpdate` reconciliation, semantic `objectId`s, edit engine). The new design treats the **template** as the iteration surface and the **output file** as the deliverable. The whole Google API surface is removed.
- **Audit trail**: The old 5-phase planning artifacts are preserved at `oldplan/.planning/` for historical reference; the old `01-PLAN.md` draft at `oldplan/.planning/phases/01-foundation/01-PLAN.md` is the idea document for this new v1.

## Constraints

- **Tech stack**: Python 3.11+ with `python-docx`, `python-pptx`, `jinja2` (for layout chrome only), `pydantic` v2.x, `typer` 0.27.x, `rich`, managed by `uv`. No `google-*` packages, no `python-dotenv`, no `click` (vendored by typer). *(Locked in research phase — see `.planning/research/STACK.md`.)*
- **Runtime**: Local CLI. No server, no cloud deployment.
- **Auth**: None. The tool does not authenticate to anything. (Previous design used Google OAuth Desktop flow; that whole surface is removed.)
- **Network**: Zero outbound network calls during a build. *Why: Privacy + offline-ability + determinism.*
- **Data locality**: User's recipe content stays on disk. The tool never uploads anywhere.
- **Cost**: Free. All deps are open-source PyPI packages; no SaaS.
- **Python version**: `>=3.11` (required by `pydantic` 2.x, stdlib `tomllib`).
- **Package manager**: `uv` (lockfile, fast, replaces `pip`+`venv`+`pip-tools`).

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|--------|
| Local-only build (no Google API in tool) | Removes OAuth, quota, network failure modes; user opens `.pptx` manually in Google Slides if needed | ✓ Good — captured in old plan, locked here |
| Output: `.pptx` (not Google Slides) | `.pptx` is a real, portable, single-file artifact; user can import to any tool | ✓ Good |
| HTML preview alongside `.pptx` | Lets user iterate on templates in a browser without round-tripping through PowerPoint | ✓ Good |
| Folder hierarchy IS the TOC structure | 9 well-defined subfolders in `data/Recettes/`; no heuristic category detection needed | ✓ Good |
| Per-template Python renderers (not pure Jinja2) | Each template has full control over both HTML and PPTX output (PPTX needs imperative python-pptx calls anyway) | ✓ Good |
| `recipeId` derived from `.docx` filename | Filenames are user-controlled and stable in this dataset; simpler than content hash | ✓ Good |
| IR is section-agnostic | Single heading-match heuristic (`ingredients`/`steps`/`method`/`notes`); everything else is `body` | ✓ Good |
| Atomic build (`.tmp/` → rename) | Partial failures don't corrupt the previous successful build | ✓ Good |
| Image dedup by sha256 | Multiple recipes can share images; one file on disk, many `Image` records | ✓ Good |
| No Pillow / no image optimization in v1 | Pass-through; add Pillow in v1.x if oversized originals observed | ✓ Good |
| No PDF export in v1 | User prints to PDF from PowerPoint/Keynote; `--pdf` is a v1.x seam | ✓ Good |
| 3–5 templates shipped by default (`simple`, `image-top`, `image-left`, `two-column`, `cover`) | Enough variety to cover the dataset's visual range; user adds more in `templates/` | ✓ Good |
| Section order from `[toc].order` in `docbuilder.toml`, falls back to alphabetical | User has accented French folder names; explicit order avoids locale surprises | ✓ Good |
| `Recette Ancien Format/` included with warning | User has legacy recipes in this folder; default to `simple` template + log warning | ✓ Good |

## Current Milestone: v1.1 Template Configurability

**Goal:** Make recipe-to-PPTX template styling and layout externally editable so you can tweak fonts, colors, bold/italic, section spacing, and per-section layout and regenerate the document without touching Python code.

**Target features:**
- Extract template typography (font family, size, color, bold/italic) into config
- Extract section spacing and layout geometry into config
- Per-section overrides (e.g., title section vs. body vs. ingredients)
- One-command regeneration after config edits
- Validate config and report bad keys before rendering

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Business Context check (if present) — customer, revenue model, success metric still accurate?
4. Audit Out of Scope — reasons still valid?
5. Update Context with current state

---
*Last updated: 2026-07-18 after re-initialization (architecture pivoted from Google-Slides-target to local-only)*
