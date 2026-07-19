---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 1
current_phase_name: Build (Local)
status: planning
stopped_at: Phase 1 plan drafted (local architecture pivot) — pending review
last_updated: "2026-07-18T17:00:00.000Z"
last_activity: 2026-07-18
last_activity_desc: Architecture pivoted from 5-phase Google-Slides-target to 1-phase local-build. New PLAN.md drafted at .planning/phases/01-foundation/01-PLAN.md. Awaiting user review.
pivot:
  pending: true
  reason: "Tool is now 100% local: reads data/Recettes/.docx, outputs .pptx + HTML via 3-5 templates. No Google API, no OAuth. The previous 5-phase Slides-target architecture is superseded."
  new_plan: .planning/phases/01-foundation/01-PLAN.md
  old_artifacts_pending_update:
    - .planning/PROJECT.md
    - .planning/REQUIREMENTS.md
    - .planning/ROADMAP.md
    - .planning/phases/01-foundation/01-CONTEXT.md
    - .planning/research/STACK.md
    - .planning/research/ARCHITECTURE.md
progress:
  total_phases: 1
  completed_phases: 0
  total_plans: 3
  completed_plans: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-07-18; **pivot pending** — see below)

**Core value (proposed revision):** A user with N recipe `.docx` files in a local folder can run DocBuilder and get back a book-shaped `.pptx` (and an HTML preview) using one of 3-5 templates, with TOC inferred from the folder hierarchy, that they can open in PowerPoint/Keynote or import to Google Slides manually for final polish.
**Current focus:** Phase 1 — Build (Local) — plan drafted, awaiting review at `.planning/phases/01-foundation/01-PLAN.md`

## Current Position

Phase: 1 of 1 (Build — Local)
Plan: 0 of 3 in current phase
Status: Plan drafted, pending user review before execution
Last activity: 2026-07-18 — Architecture pivoted; 1-phase local plan drafted; old 5-phase structure pending rewrite

Progress: [░░░░░░░░░░] 0%

> **PIVOT PENDING:** The plan in `.planning/phases/01-foundation/01-PLAN.md` supersedes the previous 5-phase Google-Slides-target architecture described in PROJECT.md, REQUIREMENTS.md, ROADMAP.md, and 01-CONTEXT.md. Those files have NOT been updated yet — they still describe the old design. Do not execute against them. Review the new PLAN.md and either approve (which will trigger a full rewrite of the high-level files) or send back changes.

## Performance Metrics

**Velocity:**

- Total plans completed: 0
- Average duration: 0 min
- Total execution time: 0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- **Phase 1**: OAuth user (Desktop) flow with `drive.file` scope — not service account. Locked in research SUMMARY.
- **Phase 1**: Token persisted at `~/.config/docbuilder/token.json` with `0600` perms; `CLIENT_ID`/`CLIENT_SECRET` from `.env` (python-dotenv), never committed.
- **Phase 1**: Exponential-backoff middleware (`min(2^n + jitter, 64s)`, jitter up to 1000ms) lives in `util/retry.py` and is inherited by every subsequent call.
- **Phase 2**: IR is section-agnostic — captures generic heading/section/image structure, not "Ingredients" vs "Steps" detection. PARSE-02 locks this.
- **Phase 2**: IR is "designed for v10" — fields for tables/footnotes/alt-text present from day one even if unused (Pitfall #7 in research).
- **Phase 3**: Two-stage image pipeline — download `contentUri` → downscale if >25MP → upload to per-deck Drive folder → reference `webContentLink` in `CreateImageRequest`.
- **Phase 3**: Batches ≤50 requests with 250-500ms pacing between Docs reads; `WriteControl.requiredRevisionId` after first run.
- **Phase 3**: Real placeholders (`TITLE_AND_BODY` predefinedLayout), not free-floating text boxes — protects user's "edit master font" workflow.
- **Phase 3**: Master template v1 is hardcoded single theme; YAML-configurable master is a v1.x seam.
- **Phase 4**: Edit Engine reconciles `(docId, revisionId)` against manifest; only changed recipes re-render; TOC regenerated every run.
- **Phase 4**: Semantic `objectId` convention: `title_<recipeId>` / `body_<recipeId>_<idx>` / `img_<recipeId>_<idx>` — Edit Engine targets by ID, never by position.
- **Phase 5**: Print export uses `Drive.Files.export`; no PDF/X conversion in v1 (documented as post-processing step).

### Pending Todos

None yet.

### Blockers/Concerns

- **Phase 3 (Image pipeline)**: Exact `permissions.create` payload to make uploaded images "anyone with link can view" for Slides to fetch them — needs verification with real Credentials. Flag for Phase 3 planning.
- **Phase 3 (Image copy-vs-reference)**: Need a real-Credentials test to confirm Drive-hosted images are *copied* (not referenced) into the Slides presentation, so deleting the source Drive file later doesn't break the deck.
- **Phase 5 (Refresh token)**: Need to verify refresh token survives 8+ days — i.e. that OAuth consent screen is published (not in test mode, which expires test refresh tokens in 7 days).
- **Phase 4 (TOC page numbers)**: `slide_number` placeholders reflect slide index, not PDF page number. Documented limitation; post-process exported PDF with `pypdf`/`qpdf` if real page numbers required.

## Deferred Items

Items acknowledged and carried forward from previous milestone close:

| Category | Item | Status | Deferred At |
|----------|------|--------|------------|
| (none) | | | |

## Session Continuity

Last session: 2026-07-18T14:08:19.483Z
Stopped at: Phase 1 context gathered
Resume file: .planning/phases/01-foundation/01-CONTEXT.md
