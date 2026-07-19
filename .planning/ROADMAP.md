# Roadmap: DocBuilder

## Overview

DocBuilder v1 is a single vertical slice: a local Typer CLI that walks `data/Recettes/`, parses each recipe `.docx` into a typed IR, and renders a book-shaped HTML preview plus print-ready `.pptx` — with folder-hierarchy TOC, section dividers, and template-driven layout. No network, no OAuth, no Google API. One MVP phase with three sequential plans delivers the full one-command loop.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Foundation MVP** - One-command local build: scaffold → parse/IR → HTML + PPTX with TOC

## Phase Details

### Phase 1: Foundation MVP

**Goal:** User can run `docbuilder build` on a local folder of recipe `.docx` files and get a book-shaped `.pptx` plus HTML preview — with TOC from folder hierarchy, section dividers, and consistent template-driven layout — with zero network and zero auth.
**Mode:** mvp
**Depends on:** Nothing (first and only v1 phase)
**Requirements:** OPS-01, OPS-02, OPS-03, INGEST-01, INGEST-02, INGEST-03, PARSE-01, PARSE-02, PARSE-03, PARSE-04, PARSE-05, PARSE-06, PARSE-07, OUT-01, OUT-02, OUT-03, OUT-04, OUT-05, OUT-06, OUT-07, OUT-08, TOC-01, TOC-02, TOC-03, VAL-01, VAL-02
**Success Criteria** (what must be TRUE):

  1. User can run `docbuilder build` against `data/Recettes/` and get both `.build/book/index.html` and `.build/book/book.pptx` written to disk
  2. HTML preview and PPTX show a folder-hierarchy TOC (sections + recipes), section dividers, and one consistent page/slide group per recipe; TOC entries link to their targets
  3. Edits under `templates/` are visible in both HTML and PPTX after the next `docbuilder build`
  4. Build works with zero Google API dependencies (`grep` finds no `googleapiclient` / `google.auth` in `src/`) and requires no OAuth, token file, or `.env`
  5. User can run `docbuilder validate <path.docx>` to inspect parsed IR and `docbuilder clean` to remove build output

**Plans:** 3/3 plans executed

Plans:

- [x] 01-01-PLAN.md
- [x] 01-02-PLAN.md
- [x] 01-03-PLAN.md
- [x] 01-01: Scaffold + config + folder walker — Typer CLI stubs, `docbuilder.toml`, BookTree from `data/Recettes/`, BuildPaths, README handoff
- [x] 01-02: Parse + IR + images — `parse_recipe` → Recipe IR, image extract/dedup, `validate` live, golden fixtures
- [x] 01-03: Templates + dual render — 5 templates, assign resolver, HTML + PPTX + TOC links, atomic write, `clean`, build report

**Canonical refs:**

- `oldplan/.planning/phases/01-foundation/01-PLAN.md` — idea plan with 01-01 / 01-02 / 01-03 task breakdown and locked MVP scope
- `.planning/research/SUMMARY.md` — validated single-phase structure, stack, pitfalls, and plan tighteners

## Progress

**Execution Order:**
Phases execute in numeric order: 1

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation MVP | 3/3 | Complete | 2026-07-19 |

---
*Roadmap created: 2026-07-19*
*Granularity: coarse | Mode: mvp | Coverage: 26/26 v1 requirements*
