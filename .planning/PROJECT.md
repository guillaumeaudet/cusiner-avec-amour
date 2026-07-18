# DocBuilder

## What This Is

DocBuilder is a tool that converts a collection of recipe Google Docs into a single, print-ready Google Slides deck designed to be exported as a book. It ingests many individual Docs (each containing a recipe with text, images, and formatting), then transforms them into a unified Slides presentation with an automatically generated table of contents, consistent layout, and global-edit-friendly structure. The output is intended to be exported from Slides to a printable book format (PDF/print).

## Core Value

A user with N recipe Google Docs can run DocBuilder and get back a book-shaped Google Slides deck — with TOC, consistent layout, and clean source separation — that they can finalize, print, or further edit as a single artifact.

## Business Context

- **Customer**: Self (recipe book author/editor) — internal creator tool
- **Revenue model**: Not monetized — personal/passion project
- **Success metric**: One-command end-to-end conversion of a folder of recipe Docs into a print-ready Slides deck with correct TOC and no manual cleanup of structure
- **Strategy notes**: Tooling-first — the design and layout workflow is the actual product; the generated deck is the artifact

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] **INGEST-01**: User can authenticate to Google and list/select recipe Google Docs from a source folder
- [ ] **INGEST-02**: User can parse a single recipe Google Doc into a structured intermediate representation (title, body sections, images, formatting hints, metadata)
- [ ] **INGEST-03**: Parser preserves recipe images (download/re-embed) and basic formatting (headings, lists, bold/italic)
- [ ] **INGEST-04**: User can run a batch conversion over many recipe Docs at once
- [ ] **OUT-01**: Tool produces a single Google Slides deck containing all parsed recipes as one slide (or consistent slide group) per recipe
- [ ] **OUT-02**: Generated deck includes an automatically generated Table of Contents slide with page references
- [ ] **OUT-03**: Layout is consistent across all recipe slides (typography, image placement, page header/footer)
- [ ] **OUT-04**: Tool applies a configurable master template (colors/fonts/cover) to the output deck
- [ ] **EDIT-01**: User can trigger a global edit (e.g., "add a footer with book title to every slide", "swap a font", "add a category tag") without re-running ingestion
- [ ] **EDIT-02**: Editing layer targets the generated deck via Slides API (so the user's manual final-layout work in Slides is preserved between runs when possible)
- [ ] **PRINT-01**: Output deck is sized and styled for book export (Slides → PDF → print-ready)
- [ ] **PRINT-02**: User can export the final deck from the tool (or via documented Slides steps)
- [ ] **OPS-01**: Tool runs as a local CLI / script with clear setup instructions
- [ ] **OPS-02**: Credentials (Google OAuth/service account) handled securely (env vars or local config, never committed)

### Out of Scope

- **Fully automatic print layout / typesetting** (InDesign-grade) — final layout polish happens manually in Slides; tool just gets the structure ready. *Why: Goal is reducing manual structural work, not replacing visual design judgment.*
- **Recipe-specific smart parsing** (e.g., auto-detect "Ingredients" vs "Steps" sections, auto-categorize) — v1 treats the Doc body as a generic rich-text flow. *Why: Adds significant NLP/heuristic complexity; defer until structural conversion is proven.*
- **Multi-user / SaaS version** — single-user local tool. *Why: Personal project, no auth/UX infra needed.*
- **Recipe import from other sources** (web URLs, PDFs, Notion, Evernote) — Google Docs only. *Why: Source-of-truth is Docs; other sources are easy follow-on.*
- **Versioning / rollback of generated decks** — user manages via Google Drive revision history. *Why: Built-in at the storage layer.*

## Context

- **Input format**: Google Docs (one per recipe). Each Doc contains the recipe's text, headings, lists, inline images, and basic rich-text formatting.
- **Output format**: Google Slides deck, one (or one group of) slide(s) per recipe, plus a TOC slide and cover. Optimized for book export (PDF/print).
- **Why Slides, not direct PDF**: User wants the final visual layout step to happen in a familiar, visual editor. Slides is the lowest-friction target the user already knows.
- **Key friction points the tool removes**:
  - Copy-paste from many Docs into one Slides file (with images)
  - Manually building a Table of Contents
  - Applying the same font/color/layout to every slide by hand
  - Re-doing all of the above when one recipe changes
- **User is technical** (chooses to build a tool, asks about best language) — CLI/dev ergonomics matter more than a no-code UI.
- **Language/framework choice is open** — the user explicitly asked for a recommendation. Likely candidates: Python (mature Google API SDKs, scripting ergonomics), Node.js/TypeScript (good if web UI ever wanted), Go (if performance/CLI distribution matters). Decision deferred to research phase.

## Constraints

- **Tech stack**: Python 3.11+ with `google-api-python-client` 2.198.0, Typer 0.27.0 (vendored Click), Pydantic v2.13.x, `uv` 0.11.x for project/dependency management. Picked because Google publishes Python-first Workspace SDK samples and the discovery-based client has first-class Docs + Slides + Drive support. (Locked in research phase — see `.planning/research/STACK.md`.)
- **Runtime**: Local CLI / script. No server to host, no cloud deployment.
- **Auth**: Google account with access to the source Docs folder and permission to create Slides in the target Drive.
- **Data**: User's recipe content stays in their own Google account. No third-party storage of recipe text/images.
- **Cost**: Free or near-free. No paid SaaS dependencies beyond Google API quotas (which are generous for personal use).

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Target Google Slides (not direct PDF) for output | User wants manual final layout in a familiar visual editor; Slides is the lowest-friction target | — Pending |
| Parse to intermediate representation, not direct Doc→Slide streaming | Decouples ingestion from layout; enables global edits and re-runs without re-parsing | — Pending |
| v1 is single-user local CLI, not SaaS | Personal project; no multi-user needs; reduces scope dramatically | — Pending |
| Language/framework chosen in research phase | User explicitly asked for recommendation; will evaluate against Google API ecosystem maturity | ✓ Good — Python 3.11+ locked in `.planning/research/STACK.md` |
| Auth: OAuth user-installed-app (not service account) | Personal Drive has no domain delegation; service account would force per-Doc sharing. OAuth Desktop flow uses `InstalledAppFlow.run_local_server(port=0)` and stores refresh token locally. | ✓ Good |
| Auto-approve roadmap and requirements (--auto mode) | User invoked `--auto`; trust smart defaults for a personal project | — Pending |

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
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-07-18 after initialization*
